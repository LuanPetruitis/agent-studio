"""Slow on purpose: a leaked table must not be worth guessing billions of passwords."""

import unicodedata
from functools import lru_cache

from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Argon2id with the parameters the library recommends. They are saved inside each hash.
_hasher = PasswordHasher()

# Each hash uses 64 MB: without a limit, many logins at once would exhaust the memory
_limiter = CapacityLimiter(4)


def _normalize(password: str) -> str:
    """The same "ç" can arrive as one or two characters, depending on the keyboard."""
    return unicodedata.normalize("NFKC", password)


@lru_cache(maxsize=1)
def _unknown_user_hash() -> str:
    return _hasher.hash("nobody has this password")


def _verify(password_hash: str | None, password: str) -> bool:
    try:
        # An unknown email costs the same time, so it cannot be told apart from a known one
        _hasher.verify(password_hash or _unknown_user_hash(), _normalize(password))
    except (VerificationError, InvalidHashError):
        return False
    return password_hash is not None


async def hash_password(password: str) -> str:
    # In a thread: it takes tens of milliseconds, and would stop every other request
    return await to_thread.run_sync(_hasher.hash, _normalize(password), limiter=_limiter)


async def verify_password(password_hash: str | None, password: str) -> bool:
    """Check a password. Pass None when the user does not exist."""
    return await to_thread.run_sync(_verify, password_hash, password, limiter=_limiter)


def needs_new_hash(password_hash: str) -> bool:
    """True when it was made with parameters that are no longer the recommended ones."""
    return _hasher.check_needs_rehash(password_hash)
