"""
SVF DdsSyncProtocol
Tick acknowledgements over Cyclone DDS topics.
DDS entities are not deleted while a session runs (SVF-DEV-236). With
CycloneDDS 11.0.1, deleting participants or their entities mid-session,
explicitly or by CycloneDDS's finalizers once nothing references them,
corrupts the heap: the test suite then aborts at exit with "free():
corrupted unsorted chunks" (4 of 6 runs with the session registry removed,
0 of 12 with it, opensvf#243). The pytest plugin therefore holds every
participant until the session ends.

Implements: SVF-DEV-012, SVF-DEV-020, SVF-DEV-021, SVF-DEV-022, SVF-DEV-023,
SVF-DEV-236
"""

import logging
import time
from dataclasses import dataclass
from typing import List

from cyclonedds.domain import DomainParticipant
from cyclonedds.topic import Topic
from cyclonedds.pub import Publisher, DataWriter
from cyclonedds.sub import Subscriber, DataReader
from cyclonedds.core import Qos, Policy
from cyclonedds.idl import IdlStruct
from cyclonedds.idl.types import bounded_str

from svf.core.abstractions import SyncProtocol

logger = logging.getLogger(__name__)


@dataclass
class SimReady(IdlStruct, typename="SimReady"):
    """Acknowledgement published by a model when it finishes processing a tick."""
    model_id: bounded_str(256)  # type: ignore[valid-type]
    t: float


class DdsSyncProtocol(SyncProtocol):
    """
    Exchanges tick acknowledgements over DDS.

    Uses KEEP_ALL QoS to ensure no acknowledgement is lost when multiple
    models publish to the same topic in quick succession.
    """

    TOPIC_NAME = "SVF/Sim/Ready"

    def __init__(self, participant: DomainParticipant) -> None:
        self._participant = participant
        self._closed = False
        # Keep the participant alive until the pytest session ends, so it is
        # not deleted mid-session (see the module docstring). Outside pytest
        # the registry is never imported and the caller keeps it alive.
        try:
            from svf.plugin import _register_participant
            _register_participant(participant)
        except ImportError:
            pass

        # KEEP_ALL ensures no ack is dropped when multiple models
        # publish to the same topic before wait_for_ready reads them
        qos = Qos(Policy.History.KeepAll)

        publisher = Publisher(participant)
        subscriber = Subscriber(participant)
        topic = Topic(participant, self.TOPIC_NAME, SimReady)

        self._writer = DataWriter(publisher, topic, qos=qos)
        self._reader = DataReader(subscriber, topic, qos=qos)

        # Allow DDS discovery to settle
        time.sleep(0.05)
        logger.info("DdsSyncProtocol initialised")

    def reset(self) -> None:
        """Drain any leftover acknowledgements from the previous tick."""
        self._reader.take()

    def publish_ready(self, model_id: str, t: float) -> None:
        """Publish a readiness acknowledgement for this model and time."""
        self._writer.write(SimReady(model_id=model_id, t=t))
        logger.debug(f"Ready published: model={model_id} t={t:.3f}")

    def wait_for_ready(self, expected: List[str], timeout: float) -> bool:
        """
        Block until all expected models have published SimReady for this tick.
        Returns True if all acknowledged within timeout, False otherwise.
        """
        remaining = set(expected)
        deadline = time.monotonic() + timeout

        while remaining and time.monotonic() < deadline:
            samples = self._reader.take()
            for sample in samples:
                if sample.model_id in remaining:
                    remaining.discard(sample.model_id)
                    logger.debug(f"Ack received: model={sample.model_id} t={sample.t:.3f}")
            if remaining:
                time.sleep(0.001)

        if remaining:
            logger.warning(f"Timeout waiting for models: {remaining}")
            return False

        return True

    def close(self) -> None:
        """
        Mark the protocol closed. It deletes no DDS entity: deleting them
        while the session runs corrupts the heap with CycloneDDS 11.0.1
        (module docstring). The participant and its entities are released
        when the pytest session ends, or when the process exits.

        Until SVF-DEV-236 this called ``_participant._delete()`` without the
        handle CycloneDDS requires; the TypeError was swallowed, so it never
        deleted anything either, which is what kept the suite stable.
        """
        if self._closed:
            return
        self._closed = True
        logger.info("DdsSyncProtocol closed")

