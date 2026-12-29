"""Which addresses an integration may have.

This looks only at the text. What a name points to can change at any moment, so the check
against internal networks happens again in each call.
"""

from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, TypeAdapter, ValidationError

from app.core.config import Settings

_url = TypeAdapter(AnyHttpUrl)


class InvalidAddressError(Exception):
    """Not the address of an API. The message never includes what was typed."""


class InsecureAddressError(Exception):
    """Without https, anyone on the way could read the token."""


def origin_of(url: str) -> str:
    """The part that says who receives the request: https://api.example.com:8443"""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def clean_address(address: str, settings: Settings) -> str:
    """Return the address in its normal form, which is the one to save and to call.

    Two programs can disagree about a strange address. Saving what we understood, and not what
    was typed, leaves nothing to disagree about.
    """
    try:
        url = _url.validate_python(address.strip())
    except ValidationError:
        raise InvalidAddressError from None  # the original error shows the address
    # A password in the address would be saved without encryption
    if url.username or url.password or url.query is not None or url.fragment is not None:
        raise InvalidAddressError
    clean = str(url).rstrip("/")
    if url.scheme != "https" and origin_of(clean) != settings.demo_api_origin:
        raise InsecureAddressError
    return clean
