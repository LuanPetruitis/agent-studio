"""Reads files in another process, with limits of time and memory.

A thread would not be enough: Python cannot stop one, and a file that takes all the memory
would take the whole API with it.
"""

import resource
import sys

import anyio
from anyio import BrokenWorkerProcess, CapacityLimiter, to_process

from app.models.document import DocumentKind
from app.services.extraction import Extraction, TooComplexError, extract

TIME_LIMIT_SECONDS = 30.0
MEMORY_LIMIT_BYTES = 1024 * 1024 * 1024
MAX_AT_ONCE = 2

_turn = CapacityLimiter(MAX_AT_ONCE)


def _extract_with_limits(kind: DocumentKind, content: bytes) -> Extraction:
    # macOS does not support this limit. The containers, where the system runs, are Linux
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    return extract(kind, content)


async def read_file(kind: DocumentKind, content: bytes) -> Extraction:
    # The clock starts only after our turn: waiting in line is not the fault of the file
    async with _turn:
        try:
            with anyio.fail_after(TIME_LIMIT_SECONDS):
                # cancellable: when the time is over, the process is killed
                return await to_process.run_sync(
                    _extract_with_limits, kind, content, cancellable=True
                )
        except (TimeoutError, BrokenWorkerProcess):
            raise TooComplexError from None
