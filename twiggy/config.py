"""Settings, read from environment variables (or .env on a laptop).

Every other file asks for settings here, so there is one place that knows where they come from.
"""

from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SecretStr prints as "**********", so a key can't leak through a log line.
    database_url: SecretStr  # no default: the app won't start without it
    sarvam_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    genie_rupees_per_day: float = 50  # for all users together: see twiggy/genie_agent/budget.py

    @field_validator("database_url")
    @classmethod
    def _for_our_driver(cls, value: SecretStr) -> SecretStr:
        """Lets Neon's address be pasted as it is: our driver, asyncpg, spells some parts differently."""
        url = make_url(value.get_secret_value())
        options = dict(url.query)
        options.pop("channel_binding", None)  # asyncpg has no such option
        if mode := options.pop("sslmode", None):
            options["ssl"] = mode
        url = url.set(drivername="postgresql+asyncpg", query=options)
        return SecretStr(url.render_as_string(hide_password=False))


@lru_cache(maxsize=1)  # read once per process
def get_settings() -> Settings:
    return Settings()
