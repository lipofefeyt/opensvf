"""
L1 test of OBCEmulatorAdapter's socket transport against a local TCP server
that accepts the connection and sends nothing, as Renode does between frames.

Implements: SVF-DEV-235
"""
from __future__ import annotations

import socket
import time
from unittest.mock import MagicMock

import pytest

from svf.models.dhs.obc_emulator import OBCEmulatorAdapter
from svf.stores.parameter_store import ParameterStore


@pytest.mark.requirement("SVF-DEV-235")
def test_teardown_stops_a_socket_reader_waiting_for_data() -> None:
    """close() alone does not wake a thread blocked in recv()."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        adapter = OBCEmulatorAdapter(
            sim_path=None, sync_protocol=MagicMock(), store=ParameterStore(),
            socket_addr=server.getsockname())
        adapter.initialise()
        connection, _ = server.accept()
        with connection:
            reader = adapter._reader
            assert reader is not None
            time.sleep(0.1)                       # let the reader block in recv()
            assert reader.is_alive()
            start = time.monotonic()
            adapter.teardown()
            assert not reader.is_alive(), "socket reader still running"
            assert time.monotonic() - start < 1.0
            connection.settimeout(1.0)
            assert connection.recv(1) == b"", "connection left open"
