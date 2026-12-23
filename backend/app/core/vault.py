"""Encrypts secrets that we need to read back, such as the users' API keys.

A password can be a one-way hash because we only compare it. An API key has to be sent to the
provider, so it needs encryption, with a master key that never goes to the database.
"""

import secrets
from typing import Annotated

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends

from app.core.config import Settings, get_settings

NONCE_BYTES = 12


class VaultNotConfiguredError(Exception):
    """There is no master key (VAULT_KEYS), so nothing can be saved or read."""


class UnreadableSecretError(Exception):
    """Changed, copied from another place, or encrypted with a master key we no longer have."""


class Vault:
    """AES-256-GCM: hides the content and also refuses it if a single bit was changed."""

    def __init__(self, master_keys: list[bytes]) -> None:
        if not master_keys:
            raise VaultNotConfiguredError
        self._ciphers = [AESGCM(key) for key in master_keys]

    def encrypt(self, secret: str, place: str) -> bytes:
        """`place` says where the secret belongs. It is not stored, but reading requires it."""
        # Repeating a nonce with the same key breaks AES-GCM, so each call has a new one
        nonce = secrets.token_bytes(NONCE_BYTES)
        return nonce + self._ciphers[0].encrypt(nonce, secret.encode(), place.encode())

    def decrypt(self, encrypted: bytes, place: str) -> str:
        nonce, content = encrypted[:NONCE_BYTES], encrypted[NONCE_BYTES:]
        for cipher in self._ciphers:
            try:
                return cipher.decrypt(nonce, content, place.encode()).decode()
            except (InvalidTag, ValueError):
                continue  # maybe it was encrypted with an older master key
        raise UnreadableSecretError


def create_vault(settings: Annotated[Settings, Depends(get_settings)]) -> Vault:
    return Vault(settings.master_keys)


VaultDep = Annotated[Vault, Depends(create_vault)]
