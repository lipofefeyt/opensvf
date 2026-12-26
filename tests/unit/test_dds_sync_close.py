"""
DDS entities are not deleted while a session runs (#243).

With CycloneDDS 11.0.1, deleting participants or their entities mid-session
(explicitly, or by CycloneDDS's finalizers once nothing references them)
corrupts the heap, and the suite aborts at exit. Measured on the full suite:
untouched main 0 of 12 runs aborted; with the plugin's participant registry
removed, 4 of 6; with close() deleting what DdsSyncProtocol created, 1 of 6.
These tests pin the behaviour that keeps the suite stable.

Implements: SVF-DEV-236
"""
from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from cyclonedds.core import Entity
from cyclonedds.domain import DomainParticipant

import svf.plugin as plugin
from svf.ground.dds_sync import DdsSyncProtocol


def _alive(entity: Entity) -> bool:
    return Entity._entities.get(entity._ref) is entity


@pytest.mark.requirement("SVF-DEV-236")
def test_close_deletes_nothing_and_the_participant_stays_usable() -> None:
    participant = DomainParticipant()
    sync = DdsSyncProtocol(participant)
    sync.close()
    sync.close()                                    # a second close is harmless
    assert _alive(participant)
    assert _alive(sync._reader) and _alive(sync._writer)

    again = DdsSyncProtocol(participant)
    again.publish_ready("m", 0.1)
    assert again.wait_for_ready(["m"], timeout=2.0)


@pytest.mark.requirement("SVF-DEV-236")
def test_the_plugin_holds_each_participant_until_the_session_ends() -> None:
    participant = DomainParticipant()
    DdsSyncProtocol(participant)
    assert any(p is participant for p in plugin._dds_participants)


@pytest.mark.requirement("SVF-DEV-236")
def test_session_end_releases_the_participants(monkeypatch: pytest.MonkeyPatch) -> None:
    """Uses its own list: clearing the real one would release this session's
    participants mid-run, which is what must not happen."""
    held: list[Any] = [object(), object()]
    monkeypatch.setattr(plugin, "_dds_participants", held)
    plugin.pytest_sessionfinish(MagicMock(), 0)
    assert held == []
