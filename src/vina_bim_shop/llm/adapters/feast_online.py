"""Publish and read the operational knowledge and customer feature views."""

from contextlib import contextmanager
from pathlib import Path

CHUNK_VIEW = "rag_chunk_features"
CUSTOMER_VIEW = "customer_snapshot_features"
CHUNK_SERVICE = "rag_chunk_lookup"
CUSTOMER_SERVICE = "customer_snapshot_lookup"
CHUNK_TEXT = (
    "document_id", "version", "category", "source_path", "content", "content_sha256",
)
CUSTOMER_COUNTS = (
    "f_customer_total_orders_90d", "f_customer_distinct_categories_90d",
    "f_stream_views_60m", "f_stream_add_to_cart_60m", "f_stream_checkout_started_60m",
    "f_stream_order_placed_60m",
)
CUSTOMER_AMOUNTS = (
    "f_customer_paid_revenue_90d", "f_customer_avg_order_value_90d",
    "f_stream_cart_to_purchase_ratio_60m",
)


def feature_objects(chunk_source=None, customer_source=None):
    """Create the two serving contracts with the installed Feast SDK."""
    from feast import Entity, FeatureService, FeatureView, Field, ValueType
    from feast.types import Array, Float32, Float64, Int64, String, UnixTimestamp

    index = Entity(name="rag_index", join_keys=["index_version"], value_type=ValueType.STRING)
    chunk = Entity(name="rag_chunk", join_keys=["chunk_id"], value_type=ValueType.STRING)
    customer = Entity(name="customer", join_keys=["id"], value_type=ValueType.STRING)
    if chunk_source is None or customer_source is None:
        from feast.infra.offline_stores.contrib.postgres_offline_store.postgres_source import PostgreSQLSource

        chunk_source = PostgreSQLSource(table="edai2_rag_candidate_feature", timestamp_field="observed_at")
        customer_source = PostgreSQLSource(table="edai2_rag_customer_snapshot", timestamp_field="observed_at")
    chunk_view = FeatureView(
        name=CHUNK_VIEW, entities=[index, chunk], source=chunk_source,
        schema=[
            *(Field(name=name, dtype=String) for name in ("index_version", "chunk_id", *CHUNK_TEXT)),
            Field(name="effective_from", dtype=String),
            Field(name="effective_to", dtype=String),
            Field(name="embedding", dtype=Array(Float32)),
        ],
    )
    customer_view = FeatureView(
        name=CUSTOMER_VIEW, entities=[customer], source=customer_source,
        schema=[
            Field(name="id", dtype=String),
            Field(name="event_timestamp", dtype=UnixTimestamp),
            Field(name="created", dtype=UnixTimestamp),
            Field(name="manifest_sha256", dtype=String),
            *(Field(name=name, dtype=Int64) for name in CUSTOMER_COUNTS),
            *(Field(name=name, dtype=Float64) for name in CUSTOMER_AMOUNTS),
        ],
    )
    return (index, chunk), customer, chunk_view, customer_view, (
        FeatureService(name=CHUNK_SERVICE, features=[chunk_view])
    ), FeatureService(name=CUSTOMER_SERVICE, features=[customer_view])


@contextmanager
def _online_dependency():
    from feast.errors import FeatureServiceNotFoundException
    from sqlalchemy.exc import OperationalError

    errors = (OSError, OperationalError, FeatureServiceNotFoundException)
    try:
        from redis.exceptions import ConnectionError as RedisConnectionError, TimeoutError as RedisTimeoutError
    except ImportError:
        pass
    else:
        errors += (RedisConnectionError, RedisTimeoutError)
    try:
        yield
    except errors as error:
        raise ConnectionError("Feast online store is unavailable") from error


class FeastOnline:
    """Use registered feature views and the configured Redis-compatible online store."""

    def __init__(self, repo: str | Path) -> None:
        from feast import FeatureStore

        with _online_dependency():
            self.store = FeatureStore(repo_path=str(repo))

    def publish(self, chunks: list[dict], customers: list[dict]) -> None:
        """Register both views and write their rows online. Raise ValueError when either list is empty."""

        import pandas as pd

        chunk_entities, customer, chunk_view, customer_view, chunk_service, customer_service = feature_objects()
        self.store.apply([*chunk_entities, customer, chunk_view, customer_view, chunk_service, customer_service])
        for view, source in ((CHUNK_VIEW, chunks), (CUSTOMER_VIEW, customers)):
            frame = pd.DataFrame.from_records(source)
            if frame.empty:
                raise ValueError(f"{view} has no offline rows")
            self.store.write_to_online_store(view, frame, transform_on_write=False)

    def chunks(self, index_version: str, chunk_ids: list[str]) -> dict[str, dict]:
        """Return the online rows by chunk ID. IDs that the online store does not hold are left out."""

        keys = [{"index_version": index_version, "chunk_id": chunk_id} for chunk_id in chunk_ids]
        return {row["chunk_id"]: row for row in self._lookup(CHUNK_SERVICE, keys, "content_sha256")}

    def customers(self, customer_ids: list[str]) -> list[dict]:
        """Return one online row per known customer. Unknown IDs are left out."""

        return self._lookup(CUSTOMER_SERVICE, [{"id": customer_id} for customer_id in customer_ids], "manifest_sha256")

    def customer(self, customer_id: str, manifest_sha256: str) -> dict | None:
        """Return one online row, or None if unknown. Raise ValueError when it belongs to another manifest."""

        rows = self._lookup(CUSTOMER_SERVICE, [{"id": customer_id}], "manifest_sha256")
        if not rows:
            return None
        if rows[0]["manifest_sha256"] != manifest_sha256:
            raise ValueError("customer snapshot belongs to another Section 03 manifest")
        return rows[0]

    def _lookup(self, service: str, keys: list[dict], presence_field: str) -> list[dict]:
        if not keys:
            return []
        with _online_dependency():
            values = self.store.get_online_features(
                features=self.store.get_feature_service(service), entity_rows=keys,
            ).to_dict()
        return [
            {**key, **{name: column[i] for name, column in values.items()}}
            for i, key in enumerate(keys) if values[presence_field][i] is not None
        ]
