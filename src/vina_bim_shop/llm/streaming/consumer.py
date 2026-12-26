"""Read customer feature updates from Kafka. Save each one before moving the checkpoint."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import signal
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import Any

from confluent_kafka import Consumer, KafkaException, Producer, TopicPartition
from prometheus_client import Gauge, start_http_server

from .offline_writer import UPDATE_TOPIC, OfflineWriterContract, _FeatureWriter
from .online_writer import OnlineWriterContract

LAG_SECONDS = 5.0
METRICS_PORT = 8080


@dataclass(frozen=True)
class WriterSpec:
    """The writer class and the lag metric for one destination."""

    contract: type[_FeatureWriter]
    lag: Gauge


WRITERS = {
    name: WriterSpec(contract, Gauge(
        f"edai2_feature_updates_{name}_lag", f"Updates that the {name} writer has not saved yet.", ("partition",),
    ))
    for name, contract in (("offline", OfflineWriterContract), ("online", OnlineWriterContract))
}


def record_lag(consumer: Any, gauge: Gauge) -> None:
    """Publish the lag of each assigned partition. An unknown lag has no sample, never a zero."""

    samples = {}
    try:
        for partition in consumer.assignment():
            low, high = consumer.get_watermark_offsets(partition, timeout=5)
            saved = consumer.committed([partition], timeout=5)[0].offset
            # A negative offset means nothing is committed, so the writer starts at the oldest message.
            samples[partition.partition] = high - max(saved, low)
    except KafkaException:
        samples = {}
    gauge.clear()
    for partition, value in samples.items():
        gauge.labels(partition=str(partition)).set(value)


async def consume(consumer: Any, writer: _FeatureWriter, *, lag: Callable[[], None], stop: Callable[[], bool]) -> None:
    """Handle one message at a time. Any failure ends the process, and Kafka sends the message again."""

    consumer.subscribe([UPDATE_TOPIC])
    measured = None
    while not stop():
        message = consumer.poll(1.0)
        if message is not None:
            if message.error():
                raise KafkaException(message.error())
            source = {"source_topic": message.topic(), "source_partition": message.partition(), "source_offset": message.offset()}
            raw = message.value() or b""
            try:
                event = json.loads(raw)
            except ValueError:
                event = None
            if isinstance(event, dict):
                await writer.write(event, **source)
            else:
                await writer.reject(raw, **source)
            consumer.commit(
                offsets=[TopicPartition(message.topic(), message.partition(), message.offset() + 1)], asynchronous=False,
            )
        if measured is None or monotonic() - measured >= LAG_SECONDS:
            lag()
            measured = monotonic()


def _serve(destination: str) -> None:
    import psycopg

    from ..adapters.feature_updates import FeatureUpdateStore, KafkaDeadLetters, OnlineUpdates

    servers, dsn = os.environ["EDAI2_KAFKA_BOOTSTRAP_SERVERS"], os.environ["EDAI2_POSTGRES_DSN"]
    online = None
    if destination == "online":
        from feast import FeatureStore

        online = OnlineUpdates(FeatureStore(repo_path=os.environ["EDAI2_FEAST_REPO"]))
    spec = WRITERS[destination]
    stopping: list[int] = []
    signal.signal(signal.SIGTERM, lambda number, _frame: stopping.append(number))
    start_http_server(METRICS_PORT)
    with psycopg.connect(dsn, autocommit=True) as connection:
        store = FeatureUpdateStore(
            connection, dead_letters=KafkaDeadLetters(Producer({"bootstrap.servers": servers, "enable.idempotence": True})),
            online=online,
        )
        writer = spec.contract(store)
        consumer = Consumer({
            "bootstrap.servers": servers, "group.id": writer.consumer_group,
            "auto.offset.reset": "earliest", "enable.auto.commit": False,
        })
        try:
            asyncio.run(consume(consumer, writer, lag=lambda: record_lag(consumer, spec.lag), stop=lambda: bool(stopping)))
        finally:
            consumer.close()


def main(destination: str) -> int:
    """Print the writer settings. With --serve, then consume updates until the process is stopped."""

    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Print the writer's settings without connecting.")
    mode.add_argument("--serve", action="store_true", help="Consume updates until the process is stopped.")
    args = parser.parse_args()
    group = WRITERS[destination].contract(None).consumer_group
    print(json.dumps({"consumer_group": group, "destination": destination, "topic": UPDATE_TOPIC}, sort_keys=True), flush=True)
    if args.serve:
        _serve(destination)
    return 0


__all__ = ["WRITERS", "consume", "main", "record_lag"]
