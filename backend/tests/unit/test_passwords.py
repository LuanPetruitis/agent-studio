import asyncio
import time

import pytest
from argon2 import PasswordHasher

from app.core.passwords import hash_password, needs_new_hash, verify_password

PASSWORD = "correct horse battery"


async def test_the_hash_does_not_show_the_password_and_never_repeats() -> None:
    first, second = await hash_password(PASSWORD), await hash_password(PASSWORD)

    assert first.startswith("$argon2id$")
    assert PASSWORD not in first
    assert first != second  # each one has its own random salt
    assert await verify_password(first, PASSWORD)
    assert await verify_password(second, PASSWORD)


async def test_wrong_password_unknown_user_and_broken_hash_are_refused() -> None:
    assert not await verify_password(await hash_password(PASSWORD), PASSWORD + "!")
    assert not await verify_password(None, PASSWORD)
    assert not await verify_password(None, "nobody has this password")
    assert not await verify_password("not a hash", PASSWORD)


async def test_accents_typed_in_different_ways_are_the_same_password() -> None:
    one_character, two_characters = (
        "cora\u00e7\u00e3o de le\u00e3o",
        "corac\u0327a\u0303o de lea\u0303o",
    )
    assert one_character != two_characters

    assert await verify_password(await hash_password(one_character), two_characters)


async def test_hashing_does_not_stop_the_server() -> None:
    longest_pause = 0.0

    async def heartbeat() -> None:
        nonlocal longest_pause
        while True:
            before = time.perf_counter()
            await asyncio.sleep(0.001)
            longest_pause = max(longest_pause, time.perf_counter() - before)

    beating = asyncio.create_task(heartbeat())
    start = time.perf_counter()
    await asyncio.gather(*(hash_password(PASSWORD) for _ in range(8)))
    total = time.perf_counter() - start
    await asyncio.sleep(0.01)  # the last beat must have time to see a pause
    beating.cancel()

    assert longest_pause < total / 2


@pytest.mark.parametrize(
    ("hasher", "expected"), [(PasswordHasher(), False), (PasswordHasher(time_cost=1), True)]
)
def test_finds_hashes_made_with_old_parameters(hasher: PasswordHasher, expected: bool) -> None:
    assert needs_new_hash(hasher.hash(PASSWORD)) is expected
