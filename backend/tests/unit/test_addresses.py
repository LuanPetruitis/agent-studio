import pytest

from app.core.config import Settings
from app.services.addresses import (
    InsecureAddressError,
    InvalidAddressError,
    clean_address,
    origin_of,
)


def build_settings(
    environment: str = "development", demo: str = "http://demo-apis:8000/"
) -> Settings:
    return Settings.model_validate(
        {
            "environment": environment,
            "database_url": "postgresql+asyncpg://user:pass@localhost/db",
            "demo_api_url": demo,
        }
    )


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        ("https://api.example.com", "https://api.example.com"),
        (" https://api.example.com/v1/ \n", "https://api.example.com/v1"),
        ("HTTPS://API.Example.com:443/V1", "https://api.example.com/V1"),
        ("https://api.example.com:8443", "https://api.example.com:8443"),
        ("https://pousada-maré.example.com", "https://xn--pousada-mar-lbb.example.com"),
        # Some programs would read example.com here, and others evil.com
        ("https://evil.com\\@example.com", "https://evil.com/@example.com"),
        ("https://api.example.com/v1/../v2", "https://api.example.com/v2"),
    ],
)
def test_saves_what_was_understood(typed: str, saved: str) -> None:
    assert clean_address(typed, build_settings()) == saved


@pytest.mark.parametrize(
    "typed",
    [
        "",
        "api.example.com",
        "ftp://api.example.com",
        "file:///etc/passwd",
        "https://",
        "https://user:password@api.example.com",
        "https://user@api.example.com",
        "https://api.example.com?key=1",
        "https://api.example.com?",
        "https://api.example.com#top",
    ],
)
def test_refuses_what_is_not_the_address_of_an_api(typed: str) -> None:
    with pytest.raises(InvalidAddressError) as raised:
        clean_address(typed, build_settings())

    assert str(raised.value) == ""
    assert raised.value.__cause__ is None


@pytest.mark.parametrize(
    "typed",
    [
        "http://api.example.com",
        "http://localhost:8000",
        "http://demo-apis:5432",
        "http://demo-apis",
        "http://demo-apis:8000.evil.com",
        "http://demo-apis.evil.com:8000",
    ],
)
def test_requires_https(typed: str) -> None:
    with pytest.raises((InsecureAddressError, InvalidAddressError)):
        clean_address(typed, build_settings())


def test_only_the_demo_api_may_be_insecure_and_only_in_development() -> None:
    assert clean_address("http://demo-apis:8000", build_settings()) == "http://demo-apis:8000"
    for environment in ("production", "test"):
        with pytest.raises(InsecureAddressError):
            clean_address("http://demo-apis:8000", build_settings(environment))


def test_an_address_that_only_begins_like_the_demo_api_is_refused() -> None:
    with pytest.raises(InsecureAddressError):
        clean_address("http://inn.evil.com", build_settings(demo="http://inn"))


def test_the_origin_is_who_receives_the_request() -> None:
    assert origin_of("https://api.example.com:8443/v1/x") == "https://api.example.com:8443"
