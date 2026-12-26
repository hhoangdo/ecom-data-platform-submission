"""The stream writers save first, then advance. SQL runs in SQLite and Kafka is a fake."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from confluent_kafka import KafkaException, TopicPartition
from prometheus_client import REGISTRY

from vina_bim_shop.llm.adapters.feature_updates import FeatureUpdateStore, KafkaDeadLetters, OnlineUpdates
from vina_bim_shop.llm.streaming.consumer import WRITERS, consume, record_lag
from vina_bim_shop.llm.streaming.offline_writer import UPDATE_TOPIC, OfflineWriterContract
from vina_bim_shop.llm.streaming.online_writer import OnlineWriterContract

ROOT = Path(__file__).resolve().parents[3]


class Database:
    """Run the real migration and the real writer SQL on SQLite."""

    def __init__(self) -> None:
        self.raw = sqlite3.connect(":memory:", isolation_level=None)
        migration = (ROOT / "infra/postgres/edai2/004_streaming_features.sql").read_text(encoding="utf-8")
        self.raw.executescript(migration.replace("now()", "CURRENT_TIMESTAMP"))
        self.fail_on: str | None = None

    def execute(self, sql, parameters=()):
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("database went away")
        return self.raw.execute(sql.replace("%s", "?"), parameters)

    @contextmanager
    def transaction(self):
        self.raw.execute("BEGIN")
        try:
            yield
        except BaseException:
            self.raw.execute("ROLLBACK")
            raise
        self.raw.execute("COMMIT")

    def rows(self, sql):
        return self.raw.execute(sql).fetchall()


class Message:
    def __init__(self, value: bytes | None, offset: int) -> None:
        self._value, self._offset = value, offset

    def error(self):
        return None

    def value(self):
        return self._value

    def topic(self):
        return UPDATE_TOPIC

    def partition(self):
        return 0

    def offset(self):
        return self._offset


class Broker:
    """One partition with a committed offset that survives a consumer restart."""

    def __init__(self, *values: bytes | None) -> None:
        self.values = list(values)
        self.saved = -1001
        self.position = 0
        self.assigned = True
        self.down = False

    def subscribe(self, topics):
        assert topics == [UPDATE_TOPIC]
        self.position = max(self.saved, 0)

    def poll(self, timeout):
        if self.position >= len(self.values):
            return None
        self.position += 1
        return Message(self.values[self.position - 1], self.position - 1)

    def commit(self, *, offsets, asynchronous):
        assert asynchronous is False
        self.saved = offsets[0].offset

    def assignment(self):
        return [TopicPartition(UPDATE_TOPIC, 0)] if self.assigned else []

    def get_watermark_offsets(self, partition, timeout):
        if self.down:
            raise KafkaException("broker unavailable")
        return 0, len(self.values)

    def committed(self, partitions, timeout):
        return [TopicPartition(UPDATE_TOPIC, 0, self.saved)]


def event(name: str = "e", value: float = 1, at: str = "2026-04-30T00:00:00Z", **changes) -> bytes:
    return json.dumps({
        "event_id": hashlib.sha256(name.encode()).hexdigest(), "manifest_sha256": "a" * 64, "id": "CUS-TEST",
        "event_timestamp": at, "feature_name": "f_customer_order_frequency_7d", "feature_value": value,
        "source_version": "release-check", **changes,
    }).encode()


def drain(broker: Broker, writer) -> None:
    asyncio.run(consume(broker, writer, lag=lambda: None, stop=lambda: broker.position >= len(broker.values)))


def offline(database: Database, dead: list | None = None) -> OfflineWriterContract:
    return OfflineWriterContract(FeatureUpdateStore(database, dead_letters=(dead if dead is not None else []).append))


def lag_samples(destination: str) -> dict[str, float]:
    name = f"edai2_feature_updates_{destination}_lag"
    return {s.labels["partition"]: s.value for m in REGISTRY.collect() for s in m.samples if s.name == name}


@pytest.mark.parametrize("step", ["edai2_feature_outbox", "edai2_customer_feature_update", "INTO edai2_feature_dedup"])
def test_crash_before_the_save_leaves_the_checkpoint_and_the_event_is_applied_after_restart(step) -> None:
    database, broker = Database(), Broker(event())
    database.fail_on = step
    with pytest.raises(RuntimeError):
        drain(broker, offline(database))
    assert broker.saved == -1001
    assert database.rows("SELECT * FROM edai2_consumer_checkpoints") == []
    assert database.rows("SELECT * FROM edai2_customer_feature_update") == []

    database.fail_on = None
    drain(broker, offline(database))
    assert database.rows("SELECT id, feature_value FROM edai2_customer_feature_update") == [("CUS-TEST", 1.0)]
    assert database.rows("SELECT source_offset FROM edai2_consumer_checkpoints") == [(0,)]
    assert broker.saved == 1


def test_a_duplicate_event_is_saved_once_and_still_moves_the_checkpoint() -> None:
    database, broker = Database(), Broker(event(), event())
    drain(broker, offline(database))
    assert database.rows("SELECT count(*) FROM edai2_customer_feature_update") == [(1,)]
    assert database.rows("SELECT source_offset FROM edai2_consumer_checkpoints") == [(1,)]
    assert broker.saved == 2


def test_a_redelivered_older_message_never_moves_the_checkpoint_back() -> None:
    database = Database()
    store = FeatureUpdateStore(database, dead_letters=[].append)
    for offset in (7, 3):
        asyncio.run(store.advance_checkpoint("group", UPDATE_TOPIC, 0, offset))
    assert database.rows("SELECT source_offset FROM edai2_consumer_checkpoints") == [(7,)]


def test_offline_history_keeps_a_late_event_at_its_own_time() -> None:
    database = Database()
    drain(Broker(
        event("first", 1, "2026-04-01T00:00:00Z"), event("second", 2, "2026-04-03T00:00:00Z"),
        event("late", 1, "2026-04-02T00:00:00Z"),
    ), offline(database))
    history = "SELECT feature_value FROM edai2_customer_feature_update WHERE event_timestamp <= '{}' ORDER BY event_timestamp DESC"
    assert database.rows(history.format("2026-04-02T12"))[0] == (1.0,)
    assert database.rows(history.format("2026-04-04"))[0] == (2.0,)


@pytest.mark.parametrize("value", [
    b"not json", b"[1]", None, b"\xff",
    event(event_timestamp="yesterday"), event(event_timestamp="2026-04-30T00:00:00"),
    event(event_id="short"), event(manifest_sha256="A" * 64), event(value=float("nan")), event(id="CUS\x00"),
    event(extra="field"), event(value=True),
])
def test_a_bad_message_goes_to_the_dead_letter_topic_and_does_not_block_the_next_one(value) -> None:
    database, dead = Database(), []
    broker = Broker(value, event())
    drain(broker, offline(database, dead))
    assert [(item["source_offset"], item["error_code"]) for item in dead] == [(0, "invalid_customer_feature_update")]
    assert database.rows("SELECT count(*) FROM edai2_customer_feature_update") == [(1,)]
    assert broker.saved == 2


def test_an_unreadable_message_is_identified_by_the_hash_of_its_bytes() -> None:
    dead = []
    drain(Broker(b"not json"), offline(Database(), dead))
    assert dead[0]["payload_sha256"] == hashlib.sha256(b"not json").hexdigest()


def test_field_order_does_not_matter() -> None:
    database, dead = Database(), []
    shuffled = json.dumps(dict(reversed(json.loads(event()).items()))).encode()
    drain(Broker(shuffled), offline(database, dead))
    assert dead == []
    assert database.rows("SELECT count(*) FROM edai2_customer_feature_update") == [(1,)]


class Feast:
    def __init__(self) -> None:
        self.applied, self.frames, self.fail = [], [], False

    def apply(self, objects):
        self.applied.extend(item.name for item in objects)

    def write_to_online_store(self, view, frame, *, transform_on_write):
        if self.fail:
            raise ConnectionError("Valkey is down")
        self.frames.append((view, frame.to_dict("records")[0]))


def test_online_writer_writes_through_feast_and_retries_after_a_store_failure(monkeypatch) -> None:
    # Feast imports its connection pool with the view. The writer images have it, this environment does not.
    monkeypatch.setitem(sys.modules, "psycopg_pool", SimpleNamespace(AsyncConnectionPool=object, ConnectionPool=object))
    database, feast, broker = Database(), Feast(), Broker(event(value=2))
    writer = OnlineWriterContract(FeatureUpdateStore(database, dead_letters=[].append, online=OnlineUpdates(feast)))
    feast.fail = True
    with pytest.raises(ConnectionError):
        drain(broker, writer)
    assert broker.saved == -1001 and database.rows("SELECT * FROM edai2_feature_dedup") == []
    feast.fail = False
    drain(broker, writer)
    (view, row), = feast.frames
    assert view in feast.applied
    assert (row["id"], row["feature_name"], row["feature_value"]) == ("CUS-TEST", "f_customer_order_frequency_7d", 2.0)
    assert row["event_timestamp"].isoformat() == "2026-04-30T00:00:00+00:00"
    assert database.rows("SELECT * FROM edai2_customer_feature_update") == []
    assert broker.saved == 1


def test_lag_is_missing_until_measured_and_zero_only_when_caught_up() -> None:
    gauge, broker = WRITERS["offline"].lag, Broker(event(), event("two"))
    gauge.clear()
    broker.assigned = False
    record_lag(broker, gauge)
    assert lag_samples("offline") == {}
    broker.assigned = True
    record_lag(broker, gauge)
    assert lag_samples("offline") == {"0": 2.0}
    broker.saved = 2
    record_lag(broker, gauge)
    assert lag_samples("offline") == {"0": 0.0}
    broker.down = True
    record_lag(broker, gauge)
    assert lag_samples("offline") == {}


class Producer:
    def __init__(self, error=None, remaining=0) -> None:
        self.error, self.remaining, self.sent = error, remaining, []

    def produce(self, topic, *, key, value, on_delivery):
        self.sent.append((topic, key, json.loads(value)))
        on_delivery(self.error, None)

    def flush(self, timeout):
        return self.remaining


def test_dead_letters_must_be_confirmed_by_the_broker() -> None:
    producer = Producer()
    KafkaDeadLetters(producer)({"dlq_id": "d", "error_code": "x"})
    assert producer.sent == [("customer_feature_updates.v1.dlq", "d", {"dlq_id": "d", "error_code": "x"})]
    for broken in (Producer(error="refused"), Producer(remaining=1)):
        database, broker = Database(), Broker(b"bad")
        writer = OfflineWriterContract(FeatureUpdateStore(database, dead_letters=KafkaDeadLetters(broken)))
        with pytest.raises(RuntimeError, match="dead letter"):
            drain(broker, writer)
        assert broker.saved == -1001


def test_writer_images_start_the_real_consumer() -> None:
    for destination, spec in WRITERS.items():
        script = (ROOT / f"scripts/feast/run_{destination}_writer.py").read_text(encoding="utf-8")
        assert f'main("{destination}")' in script and "sleep" not in script
        assert spec.contract(object()).destination == destination
