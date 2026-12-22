import pytest


@pytest.fixture(autouse=True)
def unit_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fixed settings, so unit tests need neither a .env file nor a database."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost/unused")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")
