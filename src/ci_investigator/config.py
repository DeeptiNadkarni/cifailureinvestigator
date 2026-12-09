import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    port: int = 8000
    azure_openai_endpoint: str = ""
    azure_openai_deployment: str = ""
    azure_openai_api_version: str = "2024-10-21"
    azure_auth_mode: str = "cli"
    azure_client_id: str = ""
    azure_config_dir: str = ""
    github_token: SecretStr = SecretStr("")
    tavily_api_key: SecretStr = SecretStr("")
    dev_origin: str = "http://localhost:5173"
    demo_limit_backend: str = "sqlite"
    demo_sqlite_path: str = str(Path(".local") / "limits.sqlite3")
    demo_storage_account_url: str = ""
    demo_table_name: str = "investigatorlimits"
    demo_daily_limit: int = Field(default=60, ge=1, le=60)
    demo_min_interval_seconds: int = Field(default=60, ge=1)
    demo_daily_input_tokens: int = Field(default=1_200_000, ge=1)
    demo_daily_output_tokens: int = Field(default=360_000, ge=1)
    model_max_input_tokens: int = Field(default=20_000, ge=1, le=100_000)
    model_max_output_tokens: int = Field(default=6000, ge=1, le=10_000)
    model_max_round_output_tokens: int = Field(default=1500, ge=1, le=2500)

    @field_validator("demo_limit_backend")
    @classmethod
    def limit_backend(cls, value: str) -> str:
        if value not in {"sqlite", "azure"}:
            raise ValueError("DEMO_LIMIT_BACKEND must be sqlite or azure")
        return value

    @field_validator("demo_storage_account_url")
    @classmethod
    def storage_endpoint(cls, value: str) -> str:
        if value and not re.fullmatch(r"https://[a-z0-9]{3,24}\.table\.core\.windows\.net/?", value):
            raise ValueError("Use an HTTPS Azure Table Storage account endpoint")
        return value.rstrip("/")

    @field_validator("demo_table_name")
    @classmethod
    def table_name(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{2,62}", value):
            raise ValueError("DEMO_TABLE_NAME must be a valid Azure Table name")
        return value

    @model_validator(mode="after")
    def hosted_limits(self):
        if self.azure_auth_mode == "managed" and self.demo_limit_backend != "azure":
            raise ValueError("Managed hosting requires DEMO_LIMIT_BACKEND=azure")
        if self.demo_limit_backend == "azure" and not self.demo_storage_account_url:
            raise ValueError("Azure limits require DEMO_STORAGE_ACCOUNT_URL")
        return self

    @field_validator("azure_auth_mode")
    @classmethod
    def auth_mode(cls, value: str) -> str:
        if value not in {"cli", "managed"}:
            raise ValueError("AZURE_AUTH_MODE must be cli or managed")
        return value

    @field_validator("azure_openai_endpoint")
    @classmethod
    def endpoint(cls, value: str) -> str:
        if value:
            parsed = urlsplit(value)
            host = parsed.hostname or ""
            if (
                parsed.scheme != "https"
                or not host.endswith(".openai.azure.com")
                or parsed.username or parsed.password
                or parsed.port not in (None, 443)
                or parsed.query or parsed.fragment
                or parsed.path not in ("", "/")
            ):
                raise ValueError("Use an HTTPS Azure OpenAI resource endpoint")
        return value.rstrip("/")

    @property
    def model_ready(self) -> bool:
        return bool(self.azure_openai_endpoint and self.azure_openai_deployment)

    def configure_cli_environment(self) -> None:
        if self.azure_config_dir:
            os.environ["AZURE_CONFIG_DIR"] = self.azure_config_dir
