import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings

DATABASE_URL = "postgresql+asyncpg://user:topsecret@localhost:5433/db"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ignore the developer's .env file and shell variables."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in ("ENVIRONMENT", "BACKEND_HOST", "BACKEND_PORT", "CORS_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)


def test_uses_defaults() -> None:
    settings = Settings()

    assert settings.environment == "development"
    assert settings.backend_host == "127.0.0.1"
    assert settings.backend_port == 8000


def test_reads_and_converts_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BACKEND_PORT", "9001")

    assert Settings().backend_port == 9001


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("BACKEND_PORT", "abc"),
        ("BACKEND_PORT", "0"),
        ("BACKEND_PORT", "65536"),
        ("ENVIRONMENT", "prod"),
        ("DATABASE_URL", "mysql://user:topsecret@localhost/db"),
    ],
)
def test_rejects_invalid_values(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError) as error:
        Settings()

    assert error.value.errors()[0]["loc"] == (name.lower(),)


def test_splits_cors_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://app.example.com/,")

    assert Settings().cors_origins == ["http://localhost:3000", "https://app.example.com"]


def test_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(ValidationError, match="database_url"):
        Settings()


def test_never_shows_the_database_password(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "topsecret" not in repr(Settings())

    monkeypatch.setenv("DATABASE_URL", "mysql://user:topsecret@localhost/db")
    with pytest.raises(ValidationError) as error:
        Settings()
    assert "topsecret" not in str(error.value)


@pytest.mark.parametrize("value", ["", "  "])
def test_empty_api_key_means_not_configured(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", value)

    assert get_settings().anthropic_api_key is None


def test_api_key_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "top-secret")

    assert "top-secret" not in repr(get_settings())
