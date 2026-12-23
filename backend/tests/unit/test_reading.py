import sys
import time

import pytest
from anyio import to_process

from app.services import reading
from app.services.extraction import NoTextError, Section, TooComplexError
from app.services.reading import MEMORY_LIMIT_BYTES, read_file
from tests.helpers import build_pdf, crash, memory_limit_after_reading, never_ends


async def test_results_and_errors_come_back_from_the_other_process() -> None:
    assert (await read_file("txt", b"Hello")).sections == [Section("Hello")]
    with pytest.raises(NoTextError):
        await read_file("pdf", build_pdf(""))


async def test_a_file_that_never_ends_is_interrupted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reading, "TIME_LIMIT_SECONDS", 0.5)
    monkeypatch.setattr(reading, "_extract_with_limits", never_ends)
    start = time.monotonic()

    with pytest.raises(TooComplexError):
        await read_file("txt", b"Hello")

    assert time.monotonic() - start < 5


async def test_a_crash_does_not_affect_the_next_file(monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(reading, "_extract_with_limits", crash)
        with pytest.raises(TooComplexError):
            await read_file("txt", b"Hello")

    assert (await read_file("txt", b"Hello")).sections == [Section("Hello")]


@pytest.mark.skipif(sys.platform != "linux", reason="macOS does not support this limit")
async def test_the_process_has_a_memory_limit() -> None:
    assert await to_process.run_sync(memory_limit_after_reading) == MEMORY_LIMIT_BYTES
