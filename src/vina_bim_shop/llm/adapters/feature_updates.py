"""Save customer feature updates in PostgreSQL or the Feast online store."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from ..streaming.offline_writer import OFFLINE_CONSUMER_GROUP, ONLINE_CONSUMER_GROUP, UPDATE_TOPIC

UPDATE_VIEW = "customer_feature_updates"
UPDATE_SERVICE = "customer_feature_update_lookup"
UPDATE_TABLE = "edai2_customer_feature_update"
_COLUMNS = ("event_id", "manifest_sha256", "id", "feature_name", "event_timestamp", "feature_value", "source_version")
_GROUPS = {"offline": OFFLINE_CONSUMER_GROUP, "online": ONLINE_CONSUMER_GROUP}


def feature_update_objects() -> list[Any]:
    """Describe one value for each customer and feature name. Both stores use this view."""

    from feast import Entity, FeatureService, FeatureView, Field, ValueType
    from feast.infra.offline_stores.contrib.postgres_offline_store.postgres_source import PostgreSQLSource
    from feast.types import Float64, String

    customer = Entity(name="customer", join_keys=["id"], value_type=ValueType.STRING)
    feature = Entity(name="customer_feature", join_keys=["feature_name"], value_type=ValueType.STRING)
    view = FeatureView(
        name=UPDATE_VIEW, entities=[customer, feature],
        source=PostgreSQLSource(table=UPDATE_TABLE, timestamp_field="event_timestamp", created_timestamp_column="created_at"),
        schema=[
            Field(name="id", dtype=String), Field(name="feature_name", dtype=String),
            Field(name="feature_value", dtype=Float64), Field(name="event_id", dtype=String),
            Field(name="manifest_sha256", dtype=String), Field(name="source_version", dtype=String),
        ],
    )
    return [customer, feature, view, FeatureService(name=UPDATE_SERVICE, features=[view])]


class OnlineUpdates:
    """Write through Feast. Its Redis store ignores an event older than the value it holds."""

    def __init__(self, store: Any) -> None:
        self._store = store
        store.apply(feature_update_objects())

    def write(self, event: dict[str, object]) -> None:
        """Write one update to the online store. Its event time is also used as its creation time."""

        import pandas as pd

        row = {**event, "event_timestamp": datetime.fromisoformat(str(event["event_timestamp"])),
               "feature_value": float(event["feature_value"])}
        row["created_at"] = row["event_timestamp"]
        self._store.write_to_online_store(UPDATE_VIEW, pd.DataFrame.from_records([row]), transform_on_write=False)


class KafkaDeadLetters:
    """Publish a rejected message's envelope and wait until the broker confirms it."""

    def __init__(self, producer: Any) -> None:
        self._producer = producer

    def __call__(self, envelope: dict[str, object]) -> None:
        errors: list[object] = []
        self._producer.produce(
            f"{UPDATE_TOPIC}.dlq", key=str(envelope["dlq_id"]), value=json.dumps(envelope),
            on_delivery=lambda error, _message: errors.append(error) if error else None,
        )
        if self._producer.flush(10) or errors:
            raise RuntimeError("the broker did not confirm the dead letter")


class FeatureUpdateStore:
    """Record each step so a restart repeats only the work that was not confirmed."""

    def __init__(
        self, connection: Any, *, dead_letters: Callable[[dict[str, object]], None], online: OnlineUpdates | None = None,
    ) -> None:
        self._connection = connection
        self._dead_letters = dead_letters
        self._online = online

    async def persist_outbox(self, consumer_group: str, event_id: str, event: dict[str, object]) -> bool:
        """Keep the event. Return False only when its destination already confirmed it."""

        payload = json.dumps(event, sort_keys=True)
        self._connection.execute(
            "INSERT INTO edai2_feature_outbox (consumer_group, event_id, payload_sha256, payload) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
            (consumer_group, event_id, hashlib.sha256(payload.encode()).hexdigest(), payload),
        )
        confirmed = self._connection.execute(
            "SELECT 1 FROM edai2_feature_dedup WHERE consumer_group = %s AND event_id = %s", (consumer_group, event_id),
        ).fetchone()
        return confirmed is None

    async def acknowledge_destination(self, destination: str, event: dict[str, object]) -> None:
        """Save the event in its destination, then record it as confirmed so a replay can skip it."""

        if destination == "online":
            if self._online is None:
                raise RuntimeError("the online writer needs a Feast store")
            self._online.write(event)
        with self._connection.transaction():
            if destination == "offline":
                self._connection.execute(
                    f"INSERT INTO {UPDATE_TABLE} ({', '.join(_COLUMNS)}) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT DO NOTHING",
                    tuple(event[name] for name in _COLUMNS),
                )
            self._connection.execute(
                "INSERT INTO edai2_feature_dedup (consumer_group, event_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (_GROUPS[destination], event["event_id"]),
            )

    async def advance_checkpoint(self, consumer_group: str, topic: str, partition: int, offset: int) -> None:
        """Save the last handled offset of a partition. An older offset never replaces a newer one."""

        self._connection.execute(
            "INSERT INTO edai2_consumer_checkpoints (consumer_group, source_topic, source_partition, source_offset) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (consumer_group, source_topic, source_partition) DO UPDATE "
            "SET source_offset = EXCLUDED.source_offset, acknowledged_at = CURRENT_TIMESTAMP "
            "WHERE edai2_consumer_checkpoints.source_offset < EXCLUDED.source_offset",
            (consumer_group, topic, partition, offset),
        )

    async def publish_dlq(self, envelope: dict[str, object]) -> None:
        """Send the envelope to the dead-letter publisher. An unconfirmed delivery raises an error."""

        self._dead_letters(envelope)


__all__ = ["FeatureUpdateStore", "KafkaDeadLetters", "OnlineUpdates", "UPDATE_SERVICE", "UPDATE_VIEW", "feature_update_objects"]
