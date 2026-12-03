"""
Suite-wide guard: a test must not leave a thread running.

A thread a test starts and does not stop runs for the rest of the session.
Before #215, test_initialise_opens_serial_port left the OBC adapter's serial
reader spinning on a MagicMock: it held the GIL, grew the mock's call list
without bound, starved later simulation threads (test_fixtures failed at
random) and was still running when the interpreter shut down, which aborted
with "corrupted double-linked list" or "free(): corrupted unsorted chunks",
hung, or ran out of memory.

Implements: SVF-DEV-235
"""
from __future__ import annotations

import threading
import time
from typing import Iterator

import pytest

# How long a thread started by a test may take to finish after it.
_GRACE_S = 1.0


@pytest.fixture(autouse=True)
def _no_leaked_threads(request: pytest.FixtureRequest) -> Iterator[None]:
    before = set(threading.enumerate())
    yield
    started = [t for t in threading.enumerate() if t not in before]
    deadline = time.monotonic() + _GRACE_S
    for t in started:
        t.join(timeout=max(0.0, deadline - time.monotonic()))
    leaked = sorted(t.name for t in started if t.is_alive())
    if leaked:
        pytest.fail(
            f"{request.node.nodeid} left thread(s) running: {', '.join(leaked)}. "
            f"Stop them (teardown(), stop()) before the test ends.",
            pytrace=False,
        )
