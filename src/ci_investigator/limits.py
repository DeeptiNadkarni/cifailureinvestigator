import json
import logging
import sqlite3
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

from azure.core import MatchConditions
from azure.core.exceptions import AzureError, ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
from azure.data.tables import TableClient, UpdateMode
from azure.identity import AzureCliCredential, ManagedIdentityCredential
from pydantic import BaseModel, ValidationError

from .config import Settings
from .schemas import InvestigationError

logger = logging.getLogger("ci_investigator")
LEASE_SECONDS = 600


class State(BaseModel):
    day: str = ""
    used: int = 0
    input_reserved: int = 0
    output_reserved: int = 0
    last_started: float = 0
    active_id: str = ""
    active_until: float = 0


class Backend(Protocol):
    def read(self) -> State: ...
    def mutate(self, change: Callable[[State], None]) -> None: ...
    def close(self) -> None: ...


class SQLiteBackend:
    def __init__(self, path: str):
        self.path = Path(path)

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=2, isolation_level=None)
        try:
            connection.execute("CREATE TABLE IF NOT EXISTS limits (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL)")
            return connection
        except sqlite3.Error:
            connection.close()
            raise

    def read(self) -> State:
        connection = self._connect()
        try:
            row = connection.execute("SELECT state FROM limits WHERE id=1").fetchone()
            return State.model_validate_json(row[0]) if row else State()
        finally:
            connection.close()

    def mutate(self, change: Callable[[State], None]) -> None:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT state FROM limits WHERE id=1").fetchone()
            state = State.model_validate_json(row[0]) if row else State()
            change(state)
            connection.execute("INSERT OR REPLACE INTO limits(id,state) VALUES(1,?)", (state.model_dump_json(),))
            connection.commit()
        finally:
            if connection.in_transaction:
                connection.rollback()
            connection.close()

    def close(self) -> None:
        return None


class AzureBackend:
    def __init__(self, settings: Settings):
        settings.configure_cli_environment()
        self.credential = (
            ManagedIdentityCredential(client_id=settings.azure_client_id or None)
            if settings.azure_auth_mode == "managed"
            else AzureCliCredential(process_timeout=10)
        )
        self.client = TableClient(
            settings.demo_storage_account_url, settings.demo_table_name, credential=self.credential,
            retry_total=0, connection_timeout=3, read_timeout=5,
        )

    def _entity(self):
        try:
            return self.client.get_entity("demo", "global", timeout=5)
        except ResourceNotFoundError as exc:
            if exc.error_code != "ResourceNotFound":
                raise
            return None

    def read(self) -> State:
        entity = self._entity()
        return State.model_validate(dict(entity)) if entity is not None else State()

    def mutate(self, change: Callable[[State], None]) -> None:
        for _ in range(5):
            entity = self._entity()
            state = State.model_validate(dict(entity)) if entity is not None else State()
            change(state)
            updated = {"PartitionKey": "demo", "RowKey": "global", **state.model_dump()}
            try:
                if entity is None:
                    self.client.create_entity(updated, timeout=5)
                else:
                    self.client.update_entity(
                        updated, mode=UpdateMode.REPLACE, etag=entity.metadata["etag"],
                        match_condition=MatchConditions.IfNotModified, timeout=5,
                    )
                return
            except (ResourceExistsError, ResourceModifiedError):
                continue
        raise InvestigationError("limits_unavailable", "Demo allowance is busy. No investigation was started; retry shortly.", 503)

    def close(self) -> None:
        self.client.close()
        self.credential.close()


class DemoLimits:
    def __init__(self, settings: Settings, backend: Backend | None = None, clock: Callable[[], float] = time.time):
        self.settings = settings
        self.clock = clock
        self.backend: Backend = backend or (
            AzureBackend(settings) if settings.demo_limit_backend == "azure"
            else SQLiteBackend(settings.demo_sqlite_path)
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.backend.close()

    def _call(self, operation):
        try:
            return operation()
        except (AzureError, sqlite3.Error, OSError, ValidationError, json.JSONDecodeError):
            logger.error("demo_limits_unavailable")
            raise InvestigationError("limits_unavailable", "Demo allowance storage is unavailable. Investigations are paused.", 503) from None

    def _day(self, now: float) -> str:
        return datetime.fromtimestamp(now, timezone.utc).date().isoformat()

    def status(self) -> dict:
        state = self._call(self.backend.read)
        now = self.clock()
        used = state.used if state.day == self._day(now) else 0
        reset = datetime.fromtimestamp(now, timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        token_budget_available = (
            state.day != self._day(now)
            or (
                state.input_reserved + self.settings.model_max_input_tokens <= self.settings.demo_daily_input_tokens
                and state.output_reserved + self.settings.model_max_output_tokens <= self.settings.demo_daily_output_tokens
            )
        )
        return {
            "limit": self.settings.demo_daily_limit, "used": used,
            "remaining": max(0, self.settings.demo_daily_limit - used),
            "resets_at": reset.isoformat(), "busy": state.active_until > now,
            "retry_after_seconds": max(0, int(state.last_started + self.settings.demo_min_interval_seconds - now + 0.999)),
            "token_budget_available": token_budget_available,
        }

    def admit(self) -> str:
        ticket = uuid.uuid4().hex

        def reserve(state: State):
            now = self.clock()
            day = self._day(now)
            if state.day != day:
                state.day, state.used, state.input_reserved, state.output_reserved = day, 0, 0, 0
            if state.used >= self.settings.demo_daily_limit:
                raise InvestigationError("daily_limit", f"All {self.settings.demo_daily_limit} shared daily investigations have been used. The allowance resets at 00:00 UTC.", 429)
            if state.active_until > now:
                raise InvestigationError("busy", "Another investigation is active. Only one can run at a time.", 429)
            if state.last_started and now - state.last_started < self.settings.demo_min_interval_seconds:
                raise InvestigationError("throttled", "Please wait one minute between investigation starts.", 429)
            if (
                state.input_reserved + self.settings.model_max_input_tokens > self.settings.demo_daily_input_tokens
                or state.output_reserved + self.settings.model_max_output_tokens > self.settings.demo_daily_output_tokens
            ):
                raise InvestigationError("daily_token_limit", "The shared daily model-token allowance is exhausted. It resets at 00:00 UTC.", 429)
            state.used += 1
            state.input_reserved += self.settings.model_max_input_tokens
            state.output_reserved += self.settings.model_max_output_tokens
            state.last_started = now
            state.active_id, state.active_until = ticket, now + LEASE_SECONDS

        self._call(lambda: self.backend.mutate(reserve))
        return ticket

    def release(self, ticket: str) -> None:
        def clear(state: State):
            if state.active_id == ticket:
                state.active_id, state.active_until = "", 0

        self._call(lambda: self.backend.mutate(clear))
