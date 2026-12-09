from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from azure.core.exceptions import AzureError, ResourceModifiedError
from azure.data.tables import TableClient

from ci_investigator.config import Settings
from ci_investigator.limits import AzureBackend, DemoLimits, SQLiteBackend, State
from ci_investigator.schemas import InvestigationError


def settings_for(tmp_path, **overrides):
    return Settings(_env_file=None, demo_sqlite_path=str(tmp_path / "allowance.sqlite3"), **overrides)


def test_sixty_admissions_survive_restarts_and_the_next_is_rejected(tmp_path):
    settings = settings_for(tmp_path)
    now = [datetime(2026, 11, 18, 12, tzinfo=timezone.utc).timestamp()]
    for _ in range(60):
        with DemoLimits(settings, clock=lambda: now[0]) as limits:
            ticket = limits.admit()
            limits.release(ticket)
        now[0] += 61
    with DemoLimits(settings, clock=lambda: now[0]) as restarted:
        assert restarted.status()["remaining"] == 0
        with pytest.raises(InvestigationError, match="All 60"):
            restarted.admit()


def test_concurrent_last_slot_is_admitted_exactly_once(tmp_path):
    settings = settings_for(tmp_path)
    now = datetime(2026, 11, 18, 12, tzinfo=timezone.utc).timestamp()
    backend = SQLiteBackend(settings.demo_sqlite_path)
    def seed(state):
        state.day, state.used = "2026-11-18", 59
    backend.mutate(seed)

    def try_admit(_):
        with DemoLimits(settings, clock=lambda: now) as limits:
            try:
                limits.admit()
                return True
            except InvestigationError as exc:
                assert exc.code == "daily_limit"
                return False

    with ThreadPoolExecutor(max_workers=8) as executor:
        assert sum(executor.map(try_admit, range(16))) == 1
    assert backend.read().used == 60


def test_active_lease_survives_midnight_and_release_does_not_refund(tmp_path):
    settings = settings_for(tmp_path)
    now = [datetime(2026, 11, 18, 23, 59, 50, tzinfo=timezone.utc).timestamp()]
    with DemoLimits(settings, clock=lambda: now[0]) as limits:
        ticket = limits.admit()
        now[0] += 20
        assert limits.status()["remaining"] == 60
        assert limits.status()["busy"]
        with pytest.raises(InvestigationError, match="Another investigation"):
            limits.admit()
        limits.release(ticket)
        now[0] += 60
        limits.admit()
        assert limits.status()["used"] == 1


def test_throttle_and_crash_lease_recovery_do_not_erase_a_new_lease(tmp_path):
    settings = settings_for(tmp_path)
    now = [1000.0]
    with DemoLimits(settings, clock=lambda: now[0]) as limits:
        first = limits.admit()
        limits.release(first)
        with pytest.raises(InvestigationError, match="one minute"):
            limits.admit()
        now[0] += 61
        crashed = limits.admit()
        now[0] += 601
        replacement = limits.admit()
        limits.release(crashed)
        assert limits.status()["busy"]
        limits.release(replacement)
        assert limits.status()["used"] == 3


def test_token_reservations_fail_closed_before_another_admission(tmp_path):
    settings = settings_for(tmp_path, demo_daily_input_tokens=20_000)
    now = [1000.0]
    with DemoLimits(settings, clock=lambda: now[0]) as limits:
        limits.release(limits.admit())
        now[0] += 61
        assert not limits.status()["token_budget_available"]
        with pytest.raises(InvestigationError, match="model-token"):
            limits.admit()
        assert limits.status()["used"] == 1


def test_counter_store_errors_never_allow_an_investigation(tmp_path):
    backend = Mock()
    backend.read.side_effect = AzureError("secret-in-provider-error")
    backend.mutate.side_effect = AzureError("secret-in-provider-error")
    limits = DemoLimits(settings_for(tmp_path), backend=backend)
    for operation in (limits.status, limits.admit):
        with pytest.raises(InvestigationError) as caught:
            operation()
        assert caught.value.code == "limits_unavailable"
        assert "secret" not in caught.value.message


def test_azure_compare_and_swap_recomputes_after_a_conflict():
    class Entity(dict):
        def __init__(self, used, etag):
            super().__init__(State(used=used).model_dump())
            self.metadata = {"etag": etag}

    backend = object.__new__(AzureBackend)
    backend.client = Mock()
    backend.client.get_entity.side_effect = [Entity(2, "stale"), Entity(3, "current")]
    backend.client.update_entity.side_effect = [ResourceModifiedError("conflict"), None]
    backend.mutate(lambda state: setattr(state, "used", state.used + 1))
    assert backend.client.update_entity.call_args.args[0]["used"] == 4
    assert backend.client.update_entity.call_args.kwargs["etag"] == "current"


def test_hosted_allowance_initializes_real_table_sdk_client(monkeypatch):
    credential = Mock()
    monkeypatch.setattr("ci_investigator.limits.ManagedIdentityCredential", lambda **kwargs: credential)
    read_entity = Mock(return_value=State(day="2026-11-18", used=59).model_dump())
    monkeypatch.setattr(TableClient, "get_entity", read_entity)
    settings = Settings(
        _env_file=None, azure_auth_mode="managed", azure_client_id="test-identity",
        demo_limit_backend="azure", demo_storage_account_url="https://teststorage.table.core.windows.net",
    )
    now = datetime(2026, 11, 18, 12, tzinfo=timezone.utc).timestamp()
    with DemoLimits(settings, clock=lambda: now) as limits:
        assert limits.status()["remaining"] == 1
    read_entity.assert_called_once_with("demo", "global", timeout=5)
    credential.close.assert_called_once()
