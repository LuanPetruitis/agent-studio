import base64

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.vault import UnreadableSecretError, Vault, VaultNotConfiguredError, create_vault

OLD, NEW = b"a" * 32, b"b" * 32
SECRET = "sk-example-not-a-real-key-1234"


def encoded(*keys: bytes) -> str:
    return ",".join(base64.b64encode(key).decode() for key in keys)


def test_reads_back_what_it_encrypted_without_showing_it() -> None:
    encrypted = Vault([NEW]).encrypt(SECRET, "ana")

    assert SECRET.encode() not in encrypted
    assert Vault([NEW]).decrypt(encrypted, "ana") == SECRET


def test_the_same_secret_is_never_encrypted_the_same_way() -> None:
    vault = Vault([NEW])

    # The first 12 bytes are the nonce: repeating it would break the encryption
    assert len({vault.encrypt(SECRET, "ana")[:12] for _ in range(100)}) == 100


def test_refuses_a_change_in_any_byte() -> None:
    vault = Vault([NEW])
    encrypted = vault.encrypt(SECRET, "ana")

    for position in range(len(encrypted)):
        changed = bytearray(encrypted)
        changed[position] ^= 1
        with pytest.raises(UnreadableSecretError):
            vault.decrypt(bytes(changed), "ana")


@pytest.mark.parametrize("content", [b"", b"short", b"x" * 12, b"x" * 100])
def test_refuses_what_it_did_not_create(content: bytes) -> None:
    with pytest.raises(UnreadableSecretError):
        Vault([NEW]).decrypt(content, "ana")


def test_refuses_a_secret_copied_to_another_place() -> None:
    vault = Vault([NEW])

    with pytest.raises(UnreadableSecretError):
        vault.decrypt(vault.encrypt(SECRET, "ana"), "bob")


def test_replaces_the_master_key_without_losing_the_saved_secrets() -> None:
    saved_before = Vault([OLD]).encrypt(SECRET, "ana")
    both = Vault([NEW, OLD])

    assert both.decrypt(saved_before, "ana") == SECRET
    # New ones use only the new key, so the old one can be retired some day
    assert Vault([NEW]).decrypt(both.encrypt(SECRET, "ana"), "ana") == SECRET
    with pytest.raises(UnreadableSecretError):
        Vault([NEW]).decrypt(saved_before, "ana")


def test_uses_the_keys_of_the_settings_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_KEYS", f" {encoded(NEW)} , {encoded(OLD)} ")

    encrypted = create_vault(Settings()).encrypt(SECRET, "ana")

    assert Vault([NEW]).decrypt(encrypted, "ana") == SECRET
    assert Settings().master_keys == [NEW, OLD]


@pytest.mark.parametrize("value", ["", "  "])
def test_without_a_master_key_nothing_can_be_saved(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("VAULT_KEYS", value)

    with pytest.raises(VaultNotConfiguredError):
        create_vault(Settings())


@pytest.mark.parametrize(
    "value", ["my-master-password", encoded(b"too short"), f"{encoded(NEW)},", encoded(b"c" * 16)]
)
def test_a_weak_master_key_stops_the_app_without_showing_it(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("VAULT_KEYS", value)

    with pytest.raises(ValidationError, match="32 random bytes") as error:
        Settings()
    assert value not in str(error.value)


def test_the_master_key_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_KEYS", encoded(NEW))

    assert encoded(NEW) not in repr(Settings())
