"""The database address: Neon's and our local one must both work."""

import pytest

from twiggy.config import Settings


@pytest.mark.parametrize("given, used", [
    ("postgresql://me:p%40ss@ep-x.neon.tech/neondb?sslmode=require&channel_binding=require",
     "postgresql+asyncpg://me:p%40ss@ep-x.neon.tech/neondb?ssl=require"),
    ("postgresql+asyncpg://twiggy:pw@localhost:5433/twiggy", "postgresql+asyncpg://twiggy:pw@localhost:5433/twiggy"),
])
def test_database_address(given, used):
    settings = Settings(database_url=given)
    assert settings.database_url.get_secret_value() == used
    assert "pw" not in repr(settings) and "p%40ss" not in repr(settings)
