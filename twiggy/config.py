"""Settings, read from environment variables (or .env on a laptop).

Every other file asks for settings here, so there is one place that knows where they come from.
"""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SecretStr prints as "**********", so a key can't leak through a log line.
    database_url: SecretStr  # no default: the app won't start without it
    sarvam_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None


@lru_cache(maxsize=1)  # read once per process
def get_settings() -> Settings:
    return Settings()
