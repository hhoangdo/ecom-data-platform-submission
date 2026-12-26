"""Deterministic offline feature-update writer contracts."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol


UPDATE_TOPIC = "customer_feature_updates.v1"
OFFLINE_CONSUMER_GROUP = "edai2-feast-offline-writer-v1"
ONLINE_CONSUMER_GROUP = "edai2-feast-online-writer-v1"
_REQUIRED_EVENT_FIELDS = (
    "event_id",
    "manifest_sha256",
    "id",
    "event_timestamp",
    "feature_name",
    "feature_value",
    "source_version",
)


class WriterStore(Protocol):
    """Side-effect boundary implemented by the PostgreSQL and Feast adapter."""

    async def persist_outbox(self, consumer_group: str, event_id: str, event: dict[str, object]) -> bool:
        """Return False only when the destination already confirmed this event."""

    async def acknowledge_destination(self, destination: str, event: dict[str, object]) -> None:
        """Save the event in its destination and remember that it was confirmed."""

        ...

    async def advance_checkpoint(self, consumer_group: str, topic: str, partition: int, offset: int) -> None:
        """Record that this offset was handled."""

        ...

    async def publish_dlq(self, envelope: dict[str, object]) -> None:
        """Publish the description of a rejected message."""

        ...


@dataclass(frozen=True)
class WriterResult:
    """Outcome safe to record without retaining a feature payload."""

    status: str
    event_id: str | None


def _canonical_payload(payload: Mapping[str, object]) -> str:
    return json.dumps(dict(payload), sort_keys=True, separators=(",", ":"), default=str)


def _valid_event(payload: Mapping[str, object]) -> bool:
    """Accept only what both stores can save, so one bad message never blocks the topic."""

    if set(payload) != set(_REQUIRED_EVENT_FIELDS):
        return False
    texts = [payload[field] for field in _REQUIRED_EVENT_FIELDS if field != "feature_value"]
    if not all(isinstance(text, str) and text and "\x00" not in text for text in texts):
        return False
    if not all(re.fullmatch("[a-f0-9]{64}", str(payload[field])) for field in ("event_id", "manifest_sha256")):
        return False
    value = payload["feature_value"]
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value) and datetime.fromisoformat(str(payload["event_timestamp"])).tzinfo is not None
    except (OverflowError, ValueError):
        return False


class _FeatureWriter:
    def __init__(self, store: WriterStore, *, consumer_group: str, destination: str) -> None:
        self._store = store
        self.consumer_group = consumer_group
        self.destination = destination

    async def write(
        self,
        event: Mapping[str, object],
        *,
        source_topic: str = UPDATE_TOPIC,
        source_partition: int = 0,
        source_offset: int = 0,
        observed_at: str | None = None,
    ) -> WriterResult:
        """Save one event, then move the checkpoint. The status is applied, duplicate or dlq."""

        payload = dict(event)
        if not _valid_event(payload):
            return await self.reject(
                _canonical_payload(payload).encode("utf-8"),
                source_topic=source_topic,
                source_partition=source_partition,
                source_offset=source_offset,
                observed_at=observed_at,
            )

        event_id = str(payload["event_id"])
        if not await self._store.persist_outbox(self.consumer_group, event_id, payload):
            await self._store.advance_checkpoint(self.consumer_group, source_topic, source_partition, source_offset)
            return WriterResult("duplicate", event_id)
        await self._store.acknowledge_destination(self.destination, payload)
        await self._store.advance_checkpoint(self.consumer_group, source_topic, source_partition, source_offset)
        return WriterResult("applied", event_id)

    async def reject(
        self,
        raw: bytes,
        *,
        source_topic: str,
        source_partition: int,
        source_offset: int,
        observed_at: str | None = None,
    ) -> WriterResult:
        """Publish the hash of a bad message, never its content, then move past it."""

        payload_sha256 = hashlib.sha256(raw).hexdigest()
        error_code = "invalid_customer_feature_update"
        dlq_id = hashlib.sha256(
            f"{self.consumer_group}:{source_topic}:{source_partition}:{source_offset}:{payload_sha256}:{error_code}".encode("utf-8")
        ).hexdigest()
        await self._store.publish_dlq(
            {
                "dlq_id": dlq_id,
                "consumer_group": self.consumer_group,
                "source_topic": source_topic,
                "source_partition": source_partition,
                "source_offset": source_offset,
                "payload_sha256": payload_sha256,
                "error_code": error_code,
                "observed_at": observed_at or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            }
        )
        await self._store.advance_checkpoint(self.consumer_group, source_topic, source_partition, source_offset)
        return WriterResult("dlq", None)


class OfflineWriterContract(_FeatureWriter):
    """Persist one valid update to the offline destination before checkpointing."""

    def __init__(self, store: WriterStore) -> None:
        super().__init__(store, consumer_group=OFFLINE_CONSUMER_GROUP, destination="offline")


__all__ = [
    "OFFLINE_CONSUMER_GROUP",
    "ONLINE_CONSUMER_GROUP",
    "UPDATE_TOPIC",
    "OfflineWriterContract",
    "WriterResult",
    "WriterStore",
    "_FeatureWriter",
]
