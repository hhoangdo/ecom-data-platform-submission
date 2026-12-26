"""Offline tests with fakes for the E29 coordinator, Feast adapters, and environment factories."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime
from types import ModuleType, SimpleNamespace
from uuid import UUID

import httpx
import pytest

_REAL_ASYNC_CLIENT = httpx.AsyncClient

from e29_fakes import import_real
from vina_bim_shop.llm.contracts import (
    ChatRequest,
    ChatResponse,
    CustomerSnapshot,
    DriftDetectResponse,
    DriftEvidenceCitation,
    GroundedClaim,
    KnowledgeCitation,
    SearchMatch,
    SearchResponse,
    TimeWindow,
    ToolCallRecord,
)
from vina_bim_shop.llm.drift import DriftPublication
from vina_bim_shop.llm.inference import IdempotentConnectionError
from vina_bim_shop.llm.telemetry import InMemoryTelemetrySink, TelemetryRecorder

feast_online = import_real("vina_bim_shop.llm.adapters.feast_online")
kagent = import_real("vina_bim_shop.llm.adapters.kagent")
coordinator_module = import_real("vina_bim_shop.llm.coordinator")
chat_api = import_real("vina_bim_shop.llm.api.chat")
drift_api = import_real("vina_bim_shop.llm.api.drift")
retrieval_api = import_real("vina_bim_shop.llm.api.retrieval")
operations_rag = import_real("vina_bim_shop.llm.adapters.operations_rag")


def _install_fake_feast(monkeypatch):
    records = {"postgres": []}

    class Entity:
        def __init__(self, *, name, join_keys, value_type):
            self.name = name
            self.join_keys = join_keys
            self.value_type = value_type

    class Field:
        def __init__(self, *, name, dtype):
            self.name = name
            self.dtype = dtype

    class FeatureView:
        def __init__(self, *, name, entities, source, schema):
            self.name = name
            self.entities = entities
            self.source = source
            self.schema = schema

    class FeatureService:
        def __init__(self, *, name, features):
            self.name = name
            self.features = features

    class ValueType:
        STRING = "STRING"

    class PostgreSQLSource:
        def __init__(self, *, table, timestamp_field):
            self.table = table
            self.timestamp_field = timestamp_field
            records["postgres"].append((table, timestamp_field))

    class FeatureServiceNotFoundException(Exception):
        pass

    def Array(inner):
        return f"Array[{inner}]"

    types_mod = ModuleType("feast.types")
    types_mod.Array = Array
    types_mod.Float32 = "Float32"
    types_mod.Float64 = "Float64"
    types_mod.Int64 = "Int64"
    types_mod.String = "String"
    types_mod.UnixTimestamp = "UnixTimestamp"

    errors_mod = ModuleType("feast.errors")
    errors_mod.FeatureServiceNotFoundException = FeatureServiceNotFoundException

    feast_mod = ModuleType("feast")
    feast_mod.Entity = Entity
    feast_mod.FeatureService = FeatureService
    feast_mod.FeatureView = FeatureView
    feast_mod.Field = Field
    feast_mod.ValueType = ValueType
    feast_mod.types = types_mod
    feast_mod.errors = errors_mod
    feast_mod.__path__ = []

    postgres_mod = ModuleType(
        "feast.infra.offline_stores.contrib.postgres_offline_store.postgres_source"
    )
    postgres_mod.PostgreSQLSource = PostgreSQLSource

    monkeypatch.setitem(sys.modules, "feast", feast_mod)
    monkeypatch.setitem(sys.modules, "feast.types", types_mod)
    monkeypatch.setitem(sys.modules, "feast.errors", errors_mod)
    for parent in (
        "feast.infra",
        "feast.infra.offline_stores",
        "feast.infra.offline_stores.contrib",
        "feast.infra.offline_stores.postgres_offline_store",
        "feast.infra.offline_stores.contrib.postgres_offline_store",
    ):
        parent_mod = ModuleType(parent)
        parent_mod.__path__ = []
        monkeypatch.setitem(sys.modules, parent, parent_mod)
    monkeypatch.setitem(sys.modules, postgres_mod.__name__, postgres_mod)
    return SimpleNamespace(records=records, module=feast_mod, errors=errors_mod)


def _field_pairs(view):
    return [(field.name, field.dtype) for field in view.schema]


def test_feature_objects_builds_the_exact_chunk_and_customer_contracts(monkeypatch):
    fake = _install_fake_feast(monkeypatch)

    chunk_entities, customer, chunk_view, customer_view, chunk_service, customer_service = (
        feast_online.feature_objects()
    )

    index, chunk = chunk_entities
    assert (index.name, index.join_keys, index.value_type) == (
        "rag_index",
        ["index_version"],
        "STRING",
    )
    assert (chunk.name, chunk.join_keys, chunk.value_type) == (
        "rag_chunk",
        ["chunk_id"],
        "STRING",
    )
    assert (customer.name, customer.join_keys, customer.value_type) == (
        "customer",
        ["id"],
        "STRING",
    )
    assert fake.records["postgres"] == [
        ("edai2_rag_candidate_feature", "observed_at"),
        ("edai2_rag_customer_snapshot", "observed_at"),
    ]
    assert (chunk_view.source.table, chunk_view.source.timestamp_field) == (
        "edai2_rag_candidate_feature",
        "observed_at",
    )
    assert (customer_view.source.table, customer_view.source.timestamp_field) == (
        "edai2_rag_customer_snapshot",
        "observed_at",
    )
    assert chunk_view.name == "rag_chunk_features"
    assert chunk_view.entities == [index, chunk]
    assert customer_view.name == "customer_snapshot_features"
    assert customer_view.entities == [customer]
    assert _field_pairs(chunk_view) == [
        ("index_version", "String"),
        ("chunk_id", "String"),
        ("document_id", "String"),
        ("version", "String"),
        ("category", "String"),
        ("source_path", "String"),
        ("content", "String"),
        ("content_sha256", "String"),
        ("effective_from", "String"),
        ("effective_to", "String"),
        ("embedding", "Array[Float32]"),
    ]
    assert _field_pairs(customer_view) == [
        ("id", "String"),
        ("event_timestamp", "UnixTimestamp"),
        ("created", "UnixTimestamp"),
        ("manifest_sha256", "String"),
        ("f_customer_total_orders_90d", "Int64"),
        ("f_customer_distinct_categories_90d", "Int64"),
        ("f_stream_views_60m", "Int64"),
        ("f_stream_add_to_cart_60m", "Int64"),
        ("f_stream_checkout_started_60m", "Int64"),
        ("f_stream_order_placed_60m", "Int64"),
        ("f_customer_paid_revenue_90d", "Float64"),
        ("f_customer_avg_order_value_90d", "Float64"),
        ("f_stream_cart_to_purchase_ratio_60m", "Float64"),
    ]
    assert chunk_service.name == "rag_chunk_lookup"
    assert chunk_service.features == [chunk_view]
    assert customer_service.name == "customer_snapshot_lookup"
    assert customer_service.features == [customer_view]


def test_feature_objects_replaces_both_sources_when_either_is_missing(monkeypatch):
    fake = _install_fake_feast(monkeypatch)
    explicit_chunk = object()
    explicit_customer = object()

    _, _, chunk_view_a, customer_view_a, _, _ = feast_online.feature_objects(
        explicit_chunk, None
    )
    assert (chunk_view_a.source.table, chunk_view_a.source.timestamp_field) == (
        "edai2_rag_candidate_feature",
        "observed_at",
    )
    assert (customer_view_a.source.table, customer_view_a.source.timestamp_field) == (
        "edai2_rag_customer_snapshot",
        "observed_at",
    )
    assert fake.records["postgres"] == [
        ("edai2_rag_candidate_feature", "observed_at"),
        ("edai2_rag_customer_snapshot", "observed_at"),
    ]

    fake.records["postgres"].clear()
    _, _, chunk_view_b, customer_view_b, _, _ = feast_online.feature_objects(
        None, explicit_customer
    )
    assert (chunk_view_b.source.table, chunk_view_b.source.timestamp_field) == (
        "edai2_rag_candidate_feature",
        "observed_at",
    )
    assert (customer_view_b.source.table, customer_view_b.source.timestamp_field) == (
        "edai2_rag_customer_snapshot",
        "observed_at",
    )
    assert fake.records["postgres"] == [
        ("edai2_rag_candidate_feature", "observed_at"),
        ("edai2_rag_customer_snapshot", "observed_at"),
    ]


def test_feast_online_init_builds_feature_store_from_repo(monkeypatch):
    fake = _install_fake_feast(monkeypatch)
    calls = []

    class FakeFeatureStore:
        def __init__(self, *, repo_path):
            calls.append(repo_path)

    fake.module.FeatureStore = FakeFeatureStore
    online = feast_online.FeastOnline("feast-repo")

    assert calls == ["feast-repo"]
    assert isinstance(online.store, FakeFeatureStore)


def test_feast_online_publish_applies_objects_and_writes_both_views(monkeypatch):
    index, chunk, customer = object(), object(), object()
    chunk_view, customer_view = object(), object()
    chunk_service, customer_service = object(), object()
    objects = (
        (index, chunk),
        customer,
        chunk_view,
        customer_view,
        chunk_service,
        customer_service,
    )
    monkeypatch.setattr(feast_online, "feature_objects", lambda: objects)
    events = []

    class FakeStore:
        def apply(self, applied):
            events.append(("apply", applied))

        def write_to_online_store(self, view, frame, *, transform_on_write):
            events.append(
                (
                    "write",
                    view,
                    frame.to_dict("records"),
                    list(frame.columns),
                    transform_on_write,
                )
            )

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online.store = FakeStore()
    chunk_rows = [
        {"chunk_id": "c1", "content": "first"},
        {"chunk_id": "c2", "content": "second"},
    ]
    customer_rows = [{"id": "CUS-1", "f_customer_total_orders_90d": 2}]

    online.publish(chunk_rows, customer_rows)

    assert events == [
        ("apply", [index, chunk, customer, chunk_view, customer_view, chunk_service, customer_service]),
        (
            "write",
            "rag_chunk_features",
            chunk_rows,
            ["chunk_id", "content"],
            False,
        ),
        (
            "write",
            "customer_snapshot_features",
            customer_rows,
            ["id", "f_customer_total_orders_90d"],
            False,
        ),
    ]


def test_feast_online_publish_rejects_empty_chunk_rows_after_applying(monkeypatch):
    objects = ((object(), object()), object(), object(), object(), object(), object())
    monkeypatch.setattr(feast_online, "feature_objects", lambda: objects)
    events = []

    class FakeStore:
        def apply(self, applied):
            events.append(("apply", applied))

        def write_to_online_store(self, view, frame, *, transform_on_write):
            events.append(("write", view, transform_on_write))

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online.store = FakeStore()

    with pytest.raises(ValueError) as caught:
        online.publish([], [{"id": "CUS-1"}])

    assert str(caught.value) == "rag_chunk_features has no offline rows"
    assert events == [("apply", [objects[0][0], objects[0][1], objects[1], objects[2], objects[3], objects[4], objects[5]])]


def test_feast_online_publish_rejects_empty_customer_rows_after_chunk_write(monkeypatch):
    objects = ((object(), object()), object(), object(), object(), object(), object())
    monkeypatch.setattr(feast_online, "feature_objects", lambda: objects)
    events = []

    class FakeStore:
        def apply(self, applied):
            events.append(("apply", applied))

        def write_to_online_store(self, view, frame, *, transform_on_write):
            events.append(("write", view, frame.to_dict("records"), transform_on_write))

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online.store = FakeStore()

    with pytest.raises(ValueError) as caught:
        online.publish([{"chunk_id": "c1"}], [])

    assert str(caught.value) == "customer_snapshot_features has no offline rows"
    assert events == [
        ("apply", [objects[0][0], objects[0][1], objects[1], objects[2], objects[3], objects[4], objects[5]]),
        ("write", "rag_chunk_features", [{"chunk_id": "c1"}], False),
    ]


def test_feast_online_chunks_maps_rows_by_chunk_id_and_queries_exact_keys():
    calls = []
    rows = [
        {"chunk_id": "c1", "content_sha256": "h1", "content": "one"},
        {"chunk_id": "c2", "content_sha256": "h2", "content": "two"},
    ]

    def lookup(service, keys, presence_field):
        calls.append((service, keys, presence_field))
        return rows

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online._lookup = lookup

    result = online.chunks("rag-v1", ["c1", "c2"])

    assert result == {"c1": rows[0], "c2": rows[1]}
    assert calls == [
        (
            "rag_chunk_lookup",
            [
                {"index_version": "rag-v1", "chunk_id": "c1"},
                {"index_version": "rag-v1", "chunk_id": "c2"},
            ],
            "content_sha256",
        )
    ]


def test_feast_online_chunks_empty_ids_returns_empty_mapping():
    calls = []

    def lookup(service, keys, presence_field):
        calls.append((service, keys, presence_field))
        return []

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online._lookup = lookup

    assert online.chunks("rag-v1", []) == {}
    assert calls == [("rag_chunk_lookup", [], "content_sha256")]


def test_feast_online_customer_returns_first_row_for_matching_manifest():
    calls = []
    first = {"id": "CUS-BDG-00000004", "manifest_sha256": "b" * 64, "f": 2}
    second = {"id": "other", "manifest_sha256": "c" * 64, "f": 3}

    def lookup(service, keys, presence_field):
        calls.append((service, keys, presence_field))
        return [first, second]

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online._lookup = lookup

    result = online.customer("CUS-BDG-00000004", "b" * 64)

    assert result == first
    assert calls == [
        ("customer_snapshot_lookup", [{"id": "CUS-BDG-00000004"}], "manifest_sha256")
    ]


def test_feast_online_customer_returns_none_when_no_row_exists():
    calls = []

    def lookup(service, keys, presence_field):
        calls.append((service, keys, presence_field))
        return []

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online._lookup = lookup

    assert online.customer("CUS-MISSING", "b" * 64) is None
    assert calls == [
        ("customer_snapshot_lookup", [{"id": "CUS-MISSING"}], "manifest_sha256")
    ]


def test_feast_online_customer_rejects_a_different_manifest():
    row = {"id": "CUS-BDG-00000004", "manifest_sha256": "c" * 64}

    def lookup(service, keys, presence_field):
        assert (service, keys, presence_field) == (
            "customer_snapshot_lookup",
            [{"id": "CUS-BDG-00000004"}],
            "manifest_sha256",
        )
        return [row]

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online._lookup = lookup

    with pytest.raises(ValueError) as caught:
        online.customer("CUS-BDG-00000004", "b" * 64)
    assert str(caught.value) == "customer snapshot belongs to another Section 03 manifest"


def test_feast_online_lookup_builds_rows_for_present_presence_field_only(monkeypatch):
    _install_fake_feast(monkeypatch)
    calls = []
    keys = [
        {"index_version": "rag-v1", "chunk_id": "c1"},
        {"index_version": "rag-v1", "chunk_id": "c2"},
    ]
    values = {
        "index_version": ["rag-v1", "rag-v1"],
        "chunk_id": ["c1", "c2"],
        "content_sha256": ["hash-1", None],
        "content": ["one", "two"],
    }

    class Features:
        def to_dict(self):
            return values

    class FakeStore:
        def get_feature_service(self, name):
            calls.append(("service", name))
            return SimpleNamespace(name=name)

        def get_online_features(self, *, features, entity_rows):
            calls.append(("features", features, entity_rows))
            return Features()

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online.store = FakeStore()

    result = online._lookup("rag_chunk_lookup", keys, "content_sha256")

    assert result == [
        {
            "index_version": "rag-v1",
            "chunk_id": "c1",
            "content_sha256": "hash-1",
            "content": "one",
        }
    ]
    assert calls == [
        ("service", "rag_chunk_lookup"),
        ("features", SimpleNamespace(name="rag_chunk_lookup"), keys),
    ]


def test_feast_online_lookup_empty_keys_skips_the_store(monkeypatch):
    _install_fake_feast(monkeypatch)

    class FakeStore:
        def get_feature_service(self, name):
            raise AssertionError(f"unexpected service lookup: {name}")

        def get_online_features(self, *, features, entity_rows):
            raise AssertionError("unexpected feature lookup")

    online = feast_online.FeastOnline.__new__(feast_online.FeastOnline)
    online.store = FakeStore()

    assert online._lookup("rag_chunk_lookup", [], "content_sha256") == []


def test_utc_window_returns_inclusive_dates_as_utc_iso_timestamps():
    assert kagent._utc_window(date(2026, 4, 11), date(2026, 4, 30)) == {
        "start": "2026-04-11T00:00:00+00:00",
        "end": "2026-05-01T00:00:00+00:00",
    }


def test_kagent_http_transport_rejects_every_invalid_url_part():
    invalid_urls = [
        "ftp://gateway.example/a2a",
        "http:///a2a",
        "http://user:pass@gateway.example/a2a",
        "http://gateway.example/a2a?token=1",
        "http://gateway.example/a2a#fragment",
    ]
    for url in invalid_urls:
        with pytest.raises(ValueError) as caught:
            kagent.KagentHttpTransport(url, "api-key")
        assert str(caught.value) == (
            "EDAI2_COORDINATOR_A2A_URL must be an HTTP endpoint without credentials"
        )


def test_kagent_http_transport_accepts_http_and_https_and_normalizes_headers(monkeypatch):
    http_transport = object()
    publication = DriftPublication(
        manifest_sha256="a" * 64,
        health_sha256="b" * 64,
        baseline_date=date(2026, 4, 10),
        monitoring_start=date(2026, 4, 10),
        monitoring_end=date(2026, 5, 1),
        window_days=7,
        cohort_size=11966,
        warning=0.10,
        alert=0.15,
    )

    transport = kagent.KagentHttpTransport(
        "https://gateway.example/a2a/X/",
        "api-key",
        publication=publication,
        http_transport=http_transport,
    )

    assert transport._url == "https://gateway.example/a2a/X"
    assert transport._history_url == "https://gateway.example/a2a/history"
    assert transport._headers == {
        "Authorization": "Bearer api-key",
        "X-User-Id": "edai2-chat",
    }
    assert transport._publication is publication
    assert transport._http_transport is http_transport

    for key, expected in [
        ("Bearer token-1", "Bearer token-1"),
        ("bearer token-2", "bearer token-2"),
        ("BEARER token-3", "BEARER token-3"),
        ("plain-key", "Bearer plain-key"),
    ]:
        signed = kagent.KagentHttpTransport("http://gateway.example/a2a", key)
        assert signed._headers == {
            "Authorization": expected,
            "X-User-Id": "edai2-chat",
        }
        assert signed._publication is None

    assert kagent.KagentHttpTransport("http://gateway.example/a2a", "key")._url == (
        "http://gateway.example/a2a"
    )


def _guarded_async_client(monkeypatch, expected_transport, expected_timeout):
    real_client = _REAL_ASYNC_CLIENT

    class GuardedAsyncClient:
        def __init__(self, *, transport, timeout):
            assert transport is expected_transport
            assert timeout == expected_timeout
            self._client = real_client(transport=transport, timeout=timeout)

        async def __aenter__(self):
            return await self._client.__aenter__()

        async def __aexit__(self, exc_type, exc, tb):
            return await self._client.__aexit__(exc_type, exc, tb)

    monkeypatch.setattr(kagent.httpx, "AsyncClient", GuardedAsyncClient)


@pytest.mark.asyncio
async def test_kagent_http_transport_is_ready_checks_the_agent_card_with_exact_timeout(monkeypatch):
    seen = []

    async def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"name": "commerce-coordinator"})

    http_transport = httpx.MockTransport(handler)
    _guarded_async_client(monkeypatch, http_transport, 3.0)
    transport = kagent.KagentHttpTransport(
        "http://gateway/a2a/",
        "api-key",
        http_transport=http_transport,
    )

    assert await transport.is_ready() is True
    request = seen[0]
    assert request.method == "GET"
    assert str(request.url) == (
        "http://gateway/a2a/coordinator-v1-primary/.well-known/agent-card.json"
    )
    assert request.headers["authorization"] == "Bearer api-key"
    assert request.extensions["timeout"] == {
        "connect": 3.0,
        "read": 3.0,
        "write": 3.0,
        "pool": 3.0,
    }


@pytest.mark.asyncio
async def test_kagent_http_transport_is_ready_requires_success_and_a_name(monkeypatch):
    outcomes = [
        (200, {"name": "commerce-coordinator"}, True),
        (200, {"name": ""}, False),
        (200, {"name": None}, False),
        (200, {}, False),
        (503, {"name": "commerce-coordinator"}, False),
    ]
    for status_code, body, expected in outcomes:
        seen = []

        async def handler(request, status_code=status_code, body=body):
            seen.append(request)
            return httpx.Response(status_code, json=body)

        http_transport = httpx.MockTransport(handler)
        _guarded_async_client(monkeypatch, http_transport, 3.0)
        transport = kagent.KagentHttpTransport(
            "http://gateway/a2a",
            "api-key",
            http_transport=http_transport,
        )
        assert await transport.is_ready() is expected
        assert len(seen) == 1


def _mock_transport(monkeypatch, handler, *, key="api-key", url="http://gateway/a2a/", publication=None, timeout=22.0):
    http_transport = httpx.MockTransport(handler)
    _guarded_async_client(monkeypatch, http_transport, timeout)
    transport = kagent.KagentHttpTransport(
        url,
        key,
        publication=publication,
        http_transport=http_transport,
    )
    return transport


def _standard_drift_result(*, snapshot=None, context_status=None, evidence_overrides=None, result_sha256=None):
    response = DriftDetectResponse(
        request_id=UUID("00000000-0000-4000-8000-000000000101"),
        scope="population",
        feature_name="f_customer_order_frequency_7d",
        window_days=7,
        baseline_window=TimeWindow(
            start=datetime(2026, 4, 4, tzinfo=UTC),
            end=datetime(2026, 4, 11, tzinfo=UTC),
        ),
        candidate_window=TimeWindow(
            start=datetime(2026, 4, 11, tzinfo=UTC),
            end=datetime(2026, 5, 1, tzinfo=UTC),
        ),
        population_size=11966,
        candidate_day_count=20,
        baseline_mean=0.381915,
        candidate_mean=0.572037,
        psi=0.120527,
        status="warning",
        drift_detected=True,
        feature_service_version="verified",
        customer_context=snapshot,
        observed_at=datetime(2026, 5, 2, tzinfo=UTC),
        peak_monitoring_date=date(2026, 4, 30),
        customer_context_status=context_status,
    )
    evidence_fields = {
        "section03_manifest_sha256": "a" * 64,
        "feature_health_sha256": "b" * 64,
        "feature_name": "f_customer_order_frequency_7d",
        "window_days": 7,
        "baseline_date": date(2026, 4, 10),
        "monitoring_date": date(2026, 4, 30),
        "result_sha256": result_sha256 or "7718d17f66ebed6b8e63d776a680379b32e14fccc220594d72c9276f8b0d8c81",
    }
    if evidence_overrides:
        evidence_fields.update(evidence_overrides)
    response.evidence = DriftEvidenceCitation(**evidence_fields)
    return response


def _standard_snapshot(**overrides):
    fields = {
        "id": "CUS-BDG-00000004",
        "event_timestamp": datetime(2026, 4, 24, 23, 59, tzinfo=UTC),
        "created": datetime(2026, 4, 24, 23, 59, tzinfo=UTC),
        "manifest_sha256": "a" * 64,
        "f_customer_total_orders_90d": 2,
        "f_customer_paid_revenue_90d": 3.0,
        "f_customer_avg_order_value_90d": 1.5,
        "f_customer_distinct_categories_90d": 2,
        "f_stream_views_60m": 4,
        "f_stream_add_to_cart_60m": 3,
        "f_stream_checkout_started_60m": 2,
        "f_stream_order_placed_60m": 1,
        "f_stream_cart_to_purchase_ratio_60m": 0.25,
    }
    fields.update(overrides)
    return CustomerSnapshot(**fields)


def _standard_publication(**overrides):
    fields = {
        "manifest_sha256": "a" * 64,
        "health_sha256": "b" * 64,
        "baseline_date": date(2026, 4, 10),
        "monitoring_start": date(2026, 4, 10),
        "monitoring_end": date(2026, 5, 1),
        "window_days": 7,
        "cohort_size": 11966,
        "warning": 0.10,
        "alert": 0.15,
    }
    fields.update(overrides)
    return DriftPublication(**fields)


def _envelope_for(message_id, *, data=None, text=None, task_id="agent-task-42", artifacts=None, status=None, include_error=False, response_id=None):
    parts = []
    if data is not None:
        parts.append({"kind": "data", "data": data})
    if text is not None:
        parts.append({"kind": "text", "text": text})
    task = {
        "kind": "task",
        "id": task_id,
        "status": status if status is not None else {"state": "completed"},
    }
    if artifacts is not None:
        task["artifacts"] = artifacts
    elif parts:
        task["artifacts"] = [{"parts": parts}]
    envelope = {
        "jsonrpc": "2.0",
        "id": message_id if response_id is None else response_id,
        "result": task,
    }
    if include_error:
        envelope["error"] = {"code": -32000, "message": "failed"}
    return envelope


def _parse_request_body(request):
    return json.loads(request.content)


def _request_message_id(request):
    return _parse_request_body(request)["id"]


def _mock_echo_handler(seen, build_envelope, *, status_code=200):
    async def handler(request):
        seen.append(request)
        body = _parse_request_body(request)
        return httpx.Response(status_code, json=build_envelope(body["id"]))

    return handler


def _transport_request(message="How do returns work?", route="support", session_id=None):
    return ChatRequest(
        session_id=session_id or UUID("00000000-0000-4000-8000-000000000001"),
        message=message,
        route=route,
    )


def _knowledge_match(content, *, citation_overrides=None, chunk_id=None, score=0.75):
    citation_fields = {
        "chunk_id": chunk_id or hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "document_id": "customer-order-frequency",
        "category": "metric_definition",
        "version": "1.0.0",
        "effective_from": datetime(2026, 1, 1, tzinfo=UTC),
        "effective_to": None,
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "source_path": "data/knowledge/operations/customer-order-frequency.md",
        "index_version": "rag-index-1",
    }
    if citation_overrides:
        citation_fields.update(citation_overrides)
    return SearchMatch(
        content=content,
        score=score,
        citation=KnowledgeCitation(**citation_fields),
    )


def _knowledge_response(matches, *, index_version="rag-index-1", abstained=False, reason=None):
    return SearchResponse(
        request_id=UUID("00000000-0000-4000-8000-000000000201"),
        index_version=index_version,
        embedding_model="BAAI/bge-small-en-v1.5",
        matches=matches,
        retrieval_ms=12.5,
        abstained=abstained,
        reason=reason,
    )


def _drift_reply_payload(*, model_version="model-v9", tool_calls=None, knowledge=None, drift=None):
    return {
        "knowledge_evidence": None if knowledge is None else knowledge.model_dump(mode="json"),
        "drift_evidence": None if drift is None else drift.model_dump(mode="json"),
        "tool_calls": [] if tool_calls is None else tool_calls,
        "model_version": model_version,
    }


def _expected_chat_response(
    *,
    message_id,
    route,
    destination,
    model_version,
    task_id,
    tool_calls=None,
    knowledge_evidence=None,
    drift_evidence=None,
):
    return ChatResponse(
        request_id=message_id,
        route=route,
        answer="",
        claims=[],
        agent_name="commerce-coordinator",
        agent_version=destination,
        model_version=model_version,
        index_version=None,
        tool_calls=[] if tool_calls is None else tool_calls,
        safety_action="allow",
        agent_task_id=str(task_id),
        knowledge_evidence=knowledge_evidence,
        drift_evidence=drift_evidence,
    )


def _agent_call_part(agent, *, prefix="adk"):
    # kagent stamps the same frozen session on every question, so it must never be read.
    return {
        "kind": "data",
        "metadata": {f"{prefix}_type": "function_call", f"{prefix}_subagent_session_id": "shared-session"},
        "data": {"name": f"edai2__NS__{agent}", "args": {"request": "question"}},
    }


def _function_response_part(
    tool: str, *, call_id: str | None = "call-1", output: object = None,
    error: str | None = None, prefix: str = "adk",
):
    data: dict[str, object] = {"name": tool}
    if call_id is not None:
        data["id"] = call_id
    response: dict[str, object] = {}
    if output is not None:
        response["output"] = output
    if error is not None:
        response["error"] = error
    data["response"] = response
    return {
        "kind": "data",
        "metadata": {f"{prefix}_type": "function_response"},
        "data": data,
    }


def _history_task(*parts):
    return {
        "kind": "task",
        "id": "history-task",
        "status": {"state": "completed"},
        "history": [{"parts": list(parts)}],
    }


def _completed_envelope(
    message_id, *, task_id: object = "agent-task-42", history: list[dict] | None = None,
    status_parts: list[dict] | None = None,
):
    status: dict[str, object] = {"state": "completed"}
    if status_parts is not None:
        status["message"] = {"parts": status_parts}
    task: dict[str, object] = {"kind": "task", "id": task_id, "status": status}
    if history is not None:
        task["history"] = history
    return {"jsonrpc": "2.0", "id": message_id, "result": task}


def _session_handler(
    seen, *, coordinator_parts=None, histories=None, task_id="agent-task-42",
    history=None, status_parts=None,
):
    histories = histories or {}
    if history is None:
        history = [{"parts": coordinator_parts or []}]

    async def handler(request):
        seen.append(request)
        if request.method == "POST":
            body = _parse_request_body(request)
            return httpx.Response(200, json=_completed_envelope(
                body["id"], task_id=task_id, history=history, status_parts=status_parts,
            ))
        question = _parse_request_body(seen[0])["params"]["message"]["contextId"]
        session = request.url.path.rsplit("/", 2)[-2]
        assert session.startswith(f"{question}-")
        outcome = histories[session.removeprefix(f"{question}-")]
        if isinstance(outcome, int):
            return httpx.Response(outcome, json={"error": "session unavailable"})
        return httpx.Response(200, json={"data": outcome})

    return handler


def _request_id(body):
    """The session is the request ID plus eight characters that never repeat."""
    session = body["params"]["message"]["contextId"]
    assert re.fullmatch(r"[0-9a-f-]{36}-[0-9a-f]{8}", session)
    return UUID(session[:36])


def _assert_history_request(request, agent):
    assert request.method == "GET"
    assert re.fullmatch(rf"http://gateway/a2a/history/[0-9a-f-]{{36}}-[0-9a-f]{{8}}-{agent}/tasks", str(request.url))
    assert request.headers["authorization"] == "Bearer api-key"
    assert request.headers["x-user-id"] == "edai2-chat"
    assert request.extensions["timeout"] == {
        "connect": 22.0,
        "read": 22.0,
        "write": 22.0,
        "pool": 22.0,
    }


@pytest.mark.asyncio
async def test_transport_call_sends_exact_a2a_request_and_returns_full_chat_response(monkeypatch):
    seen = []
    knowledge = _knowledge_response([_knowledge_match("Returns are accepted within thirty days.")])
    drift = _standard_drift_result()
    handler = _session_handler(
        seen,
        coordinator_parts=[_agent_call_part("support", prefix="adk")],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id="call-1",
                        output=knowledge.model_dump(mode="json"),
                        prefix="adk",
                    ),
                    _function_response_part(
                        "detect_customer_order_drift",
                        call_id="call-2",
                        output=drift.model_dump(mode="json"),
                        prefix="adk",
                    ),
                )
            ]
        },
    )
    transport = _mock_transport(monkeypatch, handler)
    request = _transport_request(message="How do returns work?", route="support")

    response = await transport("coordinator-v1-primary", request, "support")

    sent = seen[0]
    body = _parse_request_body(sent)
    instruction = {"route": "support", "question": "How do returns work?"}
    expected_body = {
        "jsonrpc": "2.0",
        "id": body["id"],
        "method": "message/send",
        "params": {
            "message": {
                "kind": "message",
                "role": "user",
                "messageId": body["id"],
                "contextId": body["params"]["message"]["contextId"],
                "parts": [{"kind": "text", "text": json.dumps(instruction)}],
            },
            "configuration": {"blocking": True},
        },
    }
    assert str(UUID(body["id"])) == body["id"]
    assert body == expected_body
    assert str(sent.url) == "http://gateway/a2a/coordinator-v1-primary/"
    assert sent.method == "POST"
    assert sent.headers["authorization"] == "Bearer api-key"
    assert sent.headers["x-user-id"] == "edai2-chat"
    assert sent.headers["content-type"] == "application/json"
    assert "traceparent" not in sent.headers
    assert sent.extensions["timeout"] == {
        "connect": 22.0,
        "read": 22.0,
        "write": 22.0,
        "pool": 22.0,
    }
    assert len(seen) == 2
    _assert_history_request(seen[1], "support")
    expected_tool_calls = [
        ToolCallRecord(
            tool="search_ecommerce_knowledge",
            status="succeeded",
            duration_ms=None,
            error_code=None,
            call_id="call-1",
        ),
        ToolCallRecord(
            tool="detect_customer_order_drift",
            status="succeeded",
            duration_ms=None,
            error_code=None,
            call_id="call-2",
        ),
    ]
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=expected_tool_calls,
        knowledge_evidence=knowledge,
        drift_evidence=drift,
    )


@pytest.mark.asyncio
async def test_transport_drift_instruction_uses_publication_windows_and_candidate_ids(monkeypatch):
    seen = []
    publication = _standard_publication()
    handler = _mock_echo_handler(seen, _completed_envelope)
    transport = _mock_transport(monkeypatch, handler, publication=publication)
    messages = [
        (
            "Did customer CUS-BDG-00000004 order frequency change between 2026-04-11 and 2026-04-30?",
            "CUS-BDG-00000004",
        ),
        (
            "Did customer CUS-Abc123-xyz order frequency change between 2026-04-11 and 2026-04-30?",
            "CUS-Abc123-xyz",
        ),
        (
            "Did order frequency change between 2026-04-11 and 2026-04-30?",
            None,
        ),
    ]
    for message, expected_id in messages:
        request = _transport_request(message=message, route="drift")
        response = await transport("coordinator-v1-primary", request, "drift")
        assert response.route == "drift"
        assert response.model_version == "unreported"
        sent = seen[-1]
        body = _parse_request_body(sent)
        instruction = json.loads(body["params"]["message"]["parts"][0]["text"])
        assert instruction == {
            "route": "drift",
            "question": message,
            "drift_arguments": {
                "id": expected_id,
                "baseline_window": {
                    "start": "2026-04-04T00:00:00+00:00",
                    "end": "2026-04-11T00:00:00+00:00",
                },
                "candidate_window": {
                    "start": "2026-04-11T00:00:00+00:00",
                    "end": "2026-05-01T00:00:00+00:00",
                },
                "feature_name": "f_customer_order_frequency_7d",
            },
        }


@pytest.mark.asyncio
async def test_transport_combined_route_with_publication_sends_drift_arguments(monkeypatch):
    seen = []
    publication = _standard_publication()
    handler = _mock_echo_handler(
        seen,
        lambda message_id: _envelope_for(
            message_id, data=_drift_reply_payload(model_version="model-combined")
        ),
    )
    transport = _mock_transport(monkeypatch, handler, publication=publication)
    message = "Explain what counts and check 2026-04-11 through 2026-04-30."

    response = await transport("coordinator-v1-primary", _transport_request(message=message, route="combined"), "combined")

    assert response.route == "combined"
    instruction = json.loads(
        _parse_request_body(seen[0])["params"]["message"]["parts"][0]["text"]
    )
    assert instruction == {
        "route": "combined",
        "question": message,
        "drift_arguments": {
            "id": None,
            "baseline_window": {
                "start": "2026-04-04T00:00:00+00:00",
                "end": "2026-04-11T00:00:00+00:00",
            },
            "candidate_window": {
                "start": "2026-04-11T00:00:00+00:00",
                "end": "2026-05-01T00:00:00+00:00",
            },
            "feature_name": "f_customer_order_frequency_7d",
        },
    }


@pytest.mark.asyncio
async def test_transport_support_route_ignores_publication_drift_arguments(monkeypatch):
    seen = []
    publication = _standard_publication()
    handler = _mock_echo_handler(
        seen,
        lambda message_id: _envelope_for(
            message_id, data=_drift_reply_payload(model_version="model-support")
        ),
    )
    transport = _mock_transport(monkeypatch, handler, publication=publication)
    message = "Returns for 2026-04-11 through 2026-04-30?"

    response = await transport("coordinator-v1-primary", _transport_request(message=message, route="support"), "support")

    assert response.route == "support"
    instruction = json.loads(
        _parse_request_body(seen[0])["params"]["message"]["parts"][0]["text"]
    )
    assert instruction == {"route": "support", "question": message}


@pytest.mark.asyncio
async def test_transport_drift_route_without_publication_omits_drift_arguments(monkeypatch):
    seen = []
    handler = _mock_echo_handler(
        seen,
        lambda message_id: _envelope_for(
            message_id, data=_drift_reply_payload(model_version="model-drift")
        ),
    )
    transport = _mock_transport(monkeypatch, handler)
    message = "Did order frequency change between 2026-04-11 and 2026-04-30?"

    response = await transport("coordinator-v1-primary", _transport_request(message=message, route="drift"), "drift")

    assert response.route == "drift"
    instruction = json.loads(
        _parse_request_body(seen[0])["params"]["message"]["parts"][0]["text"]
    )
    assert instruction == {"route": "drift", "question": message}


@pytest.mark.asyncio
async def test_transport_drift_route_without_comparison_dates_is_rejected(monkeypatch):
    seen = []
    publication = _standard_publication()
    handler = _mock_echo_handler(
        seen,
        lambda message_id: _envelope_for(
            message_id, data=_drift_reply_payload(model_version="unused")
        ),
    )
    transport = _mock_transport(monkeypatch, handler, publication=publication)

    with pytest.raises(ValueError) as caught:
        await transport(
            "coordinator-v1-primary",
            _transport_request(message="Did order frequency change recently?", route="drift"),
            "drift",
        )
    assert str(caught.value) == "comparison_dates_required"
    assert seen == []


@pytest.mark.asyncio
async def test_transport_reads_both_tools_from_separate_sessions(monkeypatch):
    seen = []
    knowledge = _knowledge_response([_knowledge_match("Returns are accepted within thirty days.")])
    drift = _standard_drift_result()
    handler = _session_handler(
        seen,
        coordinator_parts=[
            _agent_call_part("support", prefix="adk"),
            _agent_call_part("drift", prefix="kagent"),
        ],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id="call-knowledge",
                        output=knowledge.model_dump(mode="json"),
                        prefix="adk",
                    )
                )
            ],
            "drift": [
                _history_task(
                    _function_response_part(
                        "detect_customer_order_drift",
                        call_id="call-drift",
                        output=drift.model_dump(mode="json"),
                        prefix="kagent",
                    )
                )
            ],
        },
    )
    transport = _mock_transport(monkeypatch, handler)
    message = "Explain what counts and check 2026-04-11 through 2026-04-30."

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message=message, route="combined"),
        "combined",
    )

    body = _parse_request_body(seen[0])
    assert len(seen) == 3
    _assert_history_request(seen[1], "support")
    _assert_history_request(seen[2], "drift")
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="combined",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="search_ecommerce_knowledge",
                status="succeeded",
                duration_ms=None,
                error_code=None,
                call_id="call-knowledge",
            ),
            ToolCallRecord(
                tool="detect_customer_order_drift",
                status="succeeded",
                duration_ms=None,
                error_code=None,
                call_id="call-drift",
            ),
        ],
        knowledge_evidence=knowledge,
        drift_evidence=drift,
    )


@pytest.mark.asyncio
async def test_transport_accepts_tool_output_as_object_and_json_string(monkeypatch):
    seen = []
    knowledge = _knowledge_response([_knowledge_match("Returns are accepted within thirty days.")])
    drift = _standard_drift_result()
    handler = _session_handler(
        seen,
        coordinator_parts=[_agent_call_part("support", prefix="adk")],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id="call-object",
                        output=knowledge.model_dump(mode="json"),
                        prefix="adk",
                    ),
                    _function_response_part(
                        "detect_customer_order_drift",
                        call_id="call-string",
                        output=json.dumps(drift.model_dump(mode="json")),
                        prefix="adk",
                    ),
                )
            ]
        },
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work and is drift changing?", route="combined"),
        "combined",
    )

    body = _parse_request_body(seen[0])
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="combined",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="search_ecommerce_knowledge",
                status="succeeded",
                duration_ms=None,
                error_code=None,
                call_id="call-object",
            ),
            ToolCallRecord(
                tool="detect_customer_order_drift",
                status="succeeded",
                duration_ms=None,
                error_code=None,
                call_id="call-string",
            ),
        ],
        knowledge_evidence=knowledge,
        drift_evidence=drift,
    )


@pytest.mark.asyncio
async def test_transport_ignores_model_text_claiming_evidence(monkeypatch):
    seen = []
    knowledge = _knowledge_response([_knowledge_match("Returns are accepted within thirty days.")])
    drift = _standard_drift_result()
    claimed = _drift_reply_payload(
        model_version="model-claim",
        tool_calls=[
            {
                "tool": "search_ecommerce_knowledge",
                "status": "succeeded",
                "duration_ms": 5.0,
                "error_code": None,
                "call_id": "call-claim",
            }
        ],
        knowledge=knowledge,
        drift=drift,
    )
    text = "  ```json\n" + json.dumps(claimed) + "\n```  "
    handler = _session_handler(
        seen,
        coordinator_parts=[{"kind": "text", "text": text}],
        histories={},
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work?", route="support"),
        "support",
    )

    body = _parse_request_body(seen[0])
    assert [request.method for request in seen] == ["POST"]
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
    )


@pytest.mark.asyncio
async def test_transport_reads_each_session_once_when_listed_twice(monkeypatch):
    seen = []
    knowledge = _knowledge_response([_knowledge_match("Returns are accepted within thirty days.")])
    handler = _session_handler(
        seen,
        history=[
            {
                "parts": [
                    _agent_call_part("support", prefix="adk"),
                    {"kind": "text", "text": "ignored"},
                ]
            },
            {"parts": [_agent_call_part("support", prefix="kagent")]},
        ],
        status_parts=[_agent_call_part("support", prefix="kagent")],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id="call-once",
                        output=knowledge.model_dump(mode="json"),
                        prefix="adk",
                    )
                )
            ]
        },
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work?", route="support"),
        "support",
    )

    body = _parse_request_body(seen[0])
    assert len(seen) == 2
    _assert_history_request(seen[1], "support")
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="search_ecommerce_knowledge",
                status="succeeded",
                duration_ms=None,
                error_code=None,
                call_id="call-once",
            )
        ],
        knowledge_evidence=knowledge,
    )


@pytest.mark.asyncio
async def test_transport_keeps_other_tool_evidence_when_one_session_returns_http_500(monkeypatch):
    seen = []
    knowledge = _knowledge_response([_knowledge_match("Returns are accepted within thirty days.")])
    handler = _session_handler(
        seen,
        coordinator_parts=[
            _agent_call_part("support", prefix="adk"),
            _agent_call_part("drift", prefix="kagent"),
        ],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id="call-knowledge",
                        output=knowledge.model_dump(mode="json"),
                        prefix="adk",
                    )
                )
            ],
            "drift": 500,
        },
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work and is drift changing?", route="combined"),
        "combined",
    )

    body = _parse_request_body(seen[0])
    assert len(seen) == 3
    assert sorted(str(request.url) for request in seen[1:]) == [
        f"http://gateway/a2a/history/{body['params']['message']['contextId']}-drift/tasks",
        f"http://gateway/a2a/history/{body['params']['message']['contextId']}-support/tasks",
    ]
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="combined",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="search_ecommerce_knowledge",
                status="succeeded",
                duration_ms=None,
                error_code=None,
                call_id="call-knowledge",
            )
        ],
        knowledge_evidence=knowledge,
        drift_evidence=None,
    )
    assert response.drift_evidence is None


@pytest.mark.asyncio
async def test_transport_stringifies_a_non_string_task_id(monkeypatch):
    seen = []
    handler = _mock_echo_handler(
        seen,
        lambda message_id: _completed_envelope(message_id, task_id=42),
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work?", route="support"),
        "support",
    )

    body = _parse_request_body(seen[0])
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="42",
    )


@pytest.mark.asyncio
async def test_transport_rejects_mismatched_envelope_id(monkeypatch):
    seen = []
    handler = _mock_echo_handler(
        seen,
        lambda message_id: _envelope_for(
            message_id,
            data=_drift_reply_payload(),
            response_id="00000000-0000-4000-8000-000000009999",
        ),
    )
    transport = _mock_transport(monkeypatch, handler)

    with pytest.raises(ValueError) as caught:
        await transport(
            "coordinator-v1-primary",
            _transport_request(message="How do returns work?", route="support"),
            "support",
        )
    assert str(caught.value) == "invalid_coordinator_reply"


@pytest.mark.asyncio
async def test_transport_rejects_envelope_error_with_matching_id(monkeypatch):
    seen = []
    handler = _mock_echo_handler(
        seen,
        lambda message_id: _envelope_for(
            message_id,
            data=_drift_reply_payload(),
            include_error=True,
        ),
    )
    transport = _mock_transport(monkeypatch, handler)

    with pytest.raises(ValueError) as caught:
        await transport(
            "coordinator-v1-primary",
            _transport_request(message="How do returns work?", route="support"),
            "support",
        )
    assert str(caught.value) == "invalid_coordinator_reply"


@pytest.mark.asyncio
async def test_transport_rejects_incomplete_tasks(monkeypatch):
    seen = []
    tasks = [
        {"kind": "task", "id": "agent-task-42", "status": {"state": "working"}},
        {"kind": "task", "id": "", "status": {"state": "completed"}},
        {"kind": "task", "id": "agent-task-42", "status": {}},
        {"kind": "task", "id": "agent-task-42"},
    ]

    def build(message_id):
        task = tasks.pop(0)
        return {"jsonrpc": "2.0", "id": message_id, "result": task}

    handler = _mock_echo_handler(seen, build)
    transport = _mock_transport(monkeypatch, handler)

    for _ in range(4):
        with pytest.raises(ValueError) as caught:
            await transport(
                "coordinator-v1-primary",
                _transport_request(message="How do returns work?", route="support"),
                "support",
            )
        assert str(caught.value) == "coordinator_task_incomplete"
    assert tasks == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("error_code", "expected_status"),
    [
        ("feature_unavailable", "failed"),
        ("index_unavailable", "failed"),
        ("citation_integrity", "failed"),
        ("dependency_timeout", "timed_out"),
    ],
)
async def test_transport_maps_each_known_tool_error_code(monkeypatch, error_code, expected_status):
    seen = []
    handler = _session_handler(
        seen,
        coordinator_parts=[_agent_call_part("support", prefix="adk")],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id="call-error",
                        error=f"specialist failed: {error_code}",
                        prefix="adk",
                    )
                )
            ]
        },
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work?", route="support"),
        "support",
    )

    body = _parse_request_body(seen[0])
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="search_ecommerce_knowledge",
                status=expected_status,
                duration_ms=None,
                error_code=error_code,
                call_id="call-error",
            )
        ],
    )
    assert response.knowledge_evidence is None
    assert response.drift_evidence is None


@pytest.mark.asyncio
async def test_transport_maps_unknown_tool_error_to_dependency_failure(monkeypatch):
    seen = []
    handler = _session_handler(
        seen,
        coordinator_parts=[_agent_call_part("support", prefix="adk")],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "detect_customer_order_drift",
                        call_id="call-unknown",
                        error="unexpected_backend_failure",
                        prefix="adk",
                    )
                )
            ]
        },
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="Did order frequency change?", route="drift"),
        "drift",
    )

    body = _parse_request_body(seen[0])
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="drift",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="detect_customer_order_drift",
                status="failed",
                duration_ms=None,
                error_code="dependency_failure",
                call_id="call-unknown",
            )
        ],
    )
    assert response.drift_evidence is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "output",
    [{"matches": []}, "{not json"],
    ids=["invalid-object", "invalid-json"],
)
async def test_transport_rejects_invalid_tool_output_without_evidence(monkeypatch, output):
    seen = []
    handler = _session_handler(
        seen,
        coordinator_parts=[_agent_call_part("support", prefix="adk")],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id="call-invalid",
                        output=output,
                        prefix="adk",
                    )
                )
            ]
        },
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work?", route="support"),
        "support",
    )

    body = _parse_request_body(seen[0])
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="search_ecommerce_knowledge",
                status="failed",
                duration_ms=None,
                error_code="invalid_tool_result",
                call_id="call-invalid",
            )
        ],
    )
    assert response.knowledge_evidence is None
    assert response.drift_evidence is None


@pytest.mark.asyncio
async def test_transport_never_reads_history_for_an_unknown_agent(monkeypatch):
    seen = []
    handler = _session_handler(
        seen,
        coordinator_parts=[_agent_call_part("../x", prefix="adk")],
        histories={},
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work?", route="support"),
        "support",
    )

    body = _parse_request_body(seen[0])
    assert [request.method for request in seen] == ["POST"]
    assert [str(request.url) for request in seen] == [
        "http://gateway/a2a/coordinator-v1-primary/"
    ]
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
    )


@pytest.mark.asyncio
async def test_transport_falls_back_to_result_request_id_when_call_id_is_missing(monkeypatch):
    seen = []
    knowledge = _knowledge_response([_knowledge_match("Returns are accepted within thirty days.")])
    handler = _session_handler(
        seen,
        coordinator_parts=[_agent_call_part("support", prefix="adk")],
        histories={
            "support": [
                _history_task(
                    _function_response_part(
                        "search_ecommerce_knowledge",
                        call_id=None,
                        output=knowledge.model_dump(mode="json"),
                        prefix="adk",
                    )
                )
            ]
        },
    )
    transport = _mock_transport(monkeypatch, handler)

    response = await transport(
        "coordinator-v1-primary",
        _transport_request(message="How do returns work?", route="support"),
        "support",
    )

    body = _parse_request_body(seen[0])
    assert response == _expected_chat_response(
        message_id=_request_id(body),
        route="support",
        destination="coordinator-v1-primary",
        model_version="unreported",
        task_id="agent-task-42",
        tool_calls=[
            ToolCallRecord(
                tool="search_ecommerce_knowledge",
                status="succeeded",
                duration_ms=None,
                error_code=None,
                call_id="00000000-0000-4000-8000-000000000201",
            )
        ],
        knowledge_evidence=knowledge,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("error_type", [httpx.ConnectError, httpx.ConnectTimeout])
async def test_transport_maps_connect_failures_to_idempotent_connection_error(monkeypatch, error_type):
    seen = []

    async def handler(request):
        seen.append(request)
        raise error_type("connect failed")

    transport = _mock_transport(monkeypatch, handler)

    with pytest.raises(IdempotentConnectionError) as caught:
        await transport(
            "coordinator-v1-primary",
            _transport_request(message="How do returns work?", route="support"),
            "support",
        )
    assert str(caught.value) == "coordinator_connect_failed"
    assert isinstance(caught.value.__cause__, error_type)


@pytest.mark.asyncio
async def test_transport_maps_read_timeout_to_a2a_timeout_error(monkeypatch):
    seen = []

    async def handler(request):
        seen.append(request)
        raise httpx.ReadTimeout("slow")

    transport = _mock_transport(monkeypatch, handler)

    with pytest.raises(kagent.A2ATimeoutError) as caught:
        await transport(
            "coordinator-v1-primary",
            _transport_request(message="How do returns work?", route="support"),
            "support",
        )
    assert str(caught.value) == "dependency_timeout"
    assert caught.value.duration_ms == 22000.0
    assert isinstance(caught.value.__cause__, httpx.ReadTimeout)


class _RecordingCoordinatorPort:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def chat(self, *, request, runtime_variant, route_hint):
        self.calls.append((request, runtime_variant, route_hint))
        if isinstance(self.response, BaseException):
            raise self.response
        return self.response


def _grounded_reply(route="support", *, answer="Returns are accepted within thirty days.", citation_kind="knowledge", agent_task_id=None, tool_calls=None):
    if citation_kind == "drift":
        citation = DriftEvidenceCitation(
            section03_manifest_sha256="a" * 64,
            feature_health_sha256="b" * 64,
            feature_name="f_customer_order_frequency_7d",
            window_days=7,
            baseline_date=date(2026, 4, 10),
            monitoring_date=date(2026, 4, 30),
            result_sha256="c" * 64,
        )
    else:
        content = answer
        citation = KnowledgeCitation(
            chunk_id=hashlib.sha256(content.encode("utf-8")).hexdigest(),
            document_id="returns-policy",
            category="returns",
            version="1.0.0",
            effective_from=datetime(2026, 1, 1, tzinfo=UTC),
            effective_to=None,
            content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        )
    return ChatResponse(
        request_id=UUID("00000000-0000-4000-8000-000000000401"),
        route=route,
        answer=answer,
        claims=[GroundedClaim(text=answer, citations=[citation])],
        agent_name="commerce-coordinator",
        agent_version="v1",
        model_version="model-v1",
        index_version="index-v1",
        tool_calls=[] if tool_calls is None else tool_calls,
        safety_action="allow",
        agent_task_id=agent_task_id,
    )


@pytest.mark.asyncio
async def test_kagent_adapter_rejects_unallowlisted_runtime_with_exact_error():
    calls = []

    async def transport(destination, request, route):
        calls.append((destination, request, route))
        return _grounded_reply()

    adapter = kagent.KagentCoordinatorAdapter(transport=transport, jitter=lambda: 0.0)
    with pytest.raises(ValueError) as caught:
        await adapter.chat(
            request=_transport_request(),
            runtime_variant="v3-primary",
            route_hint="support",
        )
    assert str(caught.value) == "unallowlisted_coordinator_destination"
    assert calls == []


@pytest.mark.asyncio
async def test_kagent_adapter_without_transport_fails_with_exact_error():
    adapter = kagent.KagentCoordinatorAdapter()

    with pytest.raises(ConnectionError) as caught:
        await adapter.chat(
            request=_transport_request(),
            runtime_variant="v1-primary",
            route_hint="support",
        )
    assert str(caught.value) == "coordinator_dependency_unavailable"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("runtime_variant", "destination"),
    [
        ("v1-primary", "coordinator-v1-primary"),
        ("v2-primary", "coordinator-v2-primary"),
        ("v1-comparison", "coordinator-v1-comparison"),
    ],
)
async def test_kagent_adapter_maps_each_runtime_to_its_destination(runtime_variant, destination):
    calls = []

    async def transport(destination_arg, request_arg, route_arg):
        calls.append((destination_arg, request_arg, route_arg))
        return _grounded_reply()

    request = _transport_request(message="Distinct request")
    adapter = kagent.KagentCoordinatorAdapter(transport=transport)
    result = await adapter.chat(request=request, runtime_variant=runtime_variant, route_hint="support")

    assert result == _grounded_reply()
    assert calls == [(destination, request, "support")]


@pytest.mark.asyncio
async def test_kagent_adapter_retries_once_after_idempotent_connection_error():
    calls = []
    sleeps = []
    response = _grounded_reply()
    request = _transport_request(message="Retry this")

    async def transport(destination_arg, request_arg, route_arg):
        calls.append((destination_arg, request_arg, route_arg))
        if len(calls) == 1:
            raise IdempotentConnectionError("temporary")
        return response

    async def sleep(seconds):
        sleeps.append(seconds)

    adapter = kagent.KagentCoordinatorAdapter(
        transport=transport,
        sleep=sleep,
        jitter=lambda: 0.25,
    )
    result = await adapter.chat(
        request=request,
        runtime_variant="v1-comparison",
        route_hint="combined",
    )

    assert result == response
    assert calls == [
        ("coordinator-v1-comparison", request, "combined"),
        ("coordinator-v1-comparison", request, "combined"),
    ]
    assert sleeps == [0.25]


@pytest.mark.asyncio
async def test_kagent_adapter_timeout_wraps_in_a2a_timeout_error():
    calls = []

    async def transport(destination_arg, request_arg, route_arg):
        calls.append((destination_arg, request_arg, route_arg))
        raise asyncio.TimeoutError()

    adapter = kagent.KagentCoordinatorAdapter(transport=transport)
    with pytest.raises(kagent.A2ATimeoutError) as caught:
        await adapter.chat(
            request=_transport_request(),
            runtime_variant="v1-primary",
            route_hint="support",
        )
    assert str(caught.value) == "dependency_timeout"
    assert caught.value.duration_ms == 22000.0
    assert calls == [("coordinator-v1-primary", _transport_request(), "support")]


def _install_chat_factory(monkeypatch):
    unset = object()
    calls = {"adapter": [], "transport": [], "coordinator": [], "loader": [], "publication": []}
    verified = object()
    publication = object()

    class FakeAdapter:
        def __init__(self, *, transport=unset, readiness=unset, deadline_seconds=unset):
            calls["adapter"].append({"transport": transport, "readiness": readiness, "deadline": deadline_seconds})

    class FakeTransport:
        def __init__(self, url, key, *, publication=unset, timeout_seconds=unset):
            calls["transport"].append({"url": url, "key": key, "publication": publication, "timeout": timeout_seconds})

        async def is_ready(self):
            return True

    class FakeCoordinator:
        def __init__(self, *, agent, publication=unset, experiment=None):
            self.agent = agent
            self.publication = publication
            calls["coordinator"].append({"agent": agent, "publication": publication})

    class FakeLoader:
        def __init__(self, manifest):
            self.manifest = manifest
            calls["loader"].append(manifest)

        def verify_only(self):
            calls.setdefault("verify", []).append(self.manifest)
            return verified

    class FakeDriftPublication:
        @classmethod
        def from_verified(cls, bundle):
            calls["publication"].append(bundle)
            return publication

    monkeypatch.setattr(chat_api, "KagentCoordinatorAdapter", FakeAdapter)
    monkeypatch.setattr(chat_api, "KagentHttpTransport", FakeTransport)
    monkeypatch.setattr(chat_api, "CommerceAgentCoordinator", FakeCoordinator)
    monkeypatch.setattr(chat_api, "Section03Loader", FakeLoader)
    monkeypatch.setattr(chat_api, "DriftPublication", FakeDriftPublication)
    return SimpleNamespace(
        unset=unset,
        calls=calls,
        verified=verified,
        publication=publication,
        adapter_type=FakeAdapter,
        transport_type=FakeTransport,
        coordinator_type=FakeCoordinator,
    )


def test_chat_factory_returns_default_adapter_when_either_credential_is_missing(monkeypatch):
    environments = [
        {},
        {"EDAI2_COORDINATOR_A2A_URL": "http://gateway/a2a"},
        {"EDAI2_COORDINATOR_A2A_KEY": "api-key"},
    ]
    for environ in environments:
        fake = _install_chat_factory(monkeypatch)
        coordinator = chat_api.create_coordinator_from_environment(environ)

        assert isinstance(coordinator, fake.coordinator_type)
        assert fake.calls["transport"] == []
        assert fake.calls["loader"] == []
        assert fake.calls["publication"] == []
        assert fake.calls["adapter"] == [{"transport": fake.unset, "readiness": fake.unset, "deadline": fake.unset}]
        assert isinstance(coordinator.agent, fake.adapter_type)
        assert coordinator.publication is fake.unset


def test_chat_factory_wires_transport_adapter_and_coordinator_without_manifest(monkeypatch):
    fake = _install_chat_factory(monkeypatch)
    environ = {
        "EDAI2_COORDINATOR_A2A_URL": "http://gateway/a2a/coordinator",
        "EDAI2_COORDINATOR_A2A_KEY": "api-key",
    }

    coordinator = chat_api.create_coordinator_from_environment(environ)

    assert fake.calls["loader"] == []
    assert fake.calls["publication"] == []
    assert fake.calls["transport"] == [
        {"url": "http://gateway/a2a/coordinator", "key": "api-key", "publication": None, "timeout": 22.0}
    ]
    assert len(fake.calls["adapter"]) == 1
    adapter_call = fake.calls["adapter"][0]
    assert isinstance(coordinator.agent, fake.adapter_type)
    assert isinstance(adapter_call["transport"], fake.transport_type)
    assert adapter_call["readiness"].__self__ is adapter_call["transport"]
    assert adapter_call["readiness"].__func__ is fake.transport_type.is_ready
    assert coordinator.publication is None


def test_chat_factory_loads_manifest_publication_and_passes_it_everywhere(monkeypatch):
    fake = _install_chat_factory(monkeypatch)
    environ = {
        "EDAI2_COORDINATOR_A2A_URL": "https://gateway.example/a2a",
        "EDAI2_COORDINATOR_A2A_KEY": "api-key",
        "EDAI2_SECTION03_MANIFEST": "evidence/section03/section03_manifest.json",
    }

    coordinator = chat_api.create_coordinator_from_environment(environ)

    assert fake.calls["loader"] == ["evidence/section03/section03_manifest.json"]
    assert fake.calls.get("verify") == ["evidence/section03/section03_manifest.json"]
    assert fake.calls["publication"] == [fake.verified]
    assert fake.calls["transport"] == [
        {
            "url": "https://gateway.example/a2a",
            "key": "api-key",
            "publication": fake.publication,
            "timeout": 22.0,
        }
    ]
    adapter_call = fake.calls["adapter"][0]
    assert isinstance(coordinator.agent, fake.adapter_type)
    assert isinstance(adapter_call["transport"], fake.transport_type)
    assert adapter_call["readiness"].__self__ is adapter_call["transport"]
    assert adapter_call["readiness"].__func__ is fake.transport_type.is_ready
    assert coordinator.publication is fake.publication


def test_chat_factory_reads_environment_from_os_environ_when_not_passed(monkeypatch):
    fake = _install_chat_factory(monkeypatch)
    monkeypatch.setenv("EDAI2_COORDINATOR_A2A_URL", "http://gateway/a2a")
    monkeypatch.setenv("EDAI2_COORDINATOR_A2A_KEY", "api-key")
    monkeypatch.setenv("EDAI2_SECTION03_MANIFEST", "manifest.json")

    coordinator = chat_api.create_coordinator_from_environment()

    assert fake.calls["loader"] == ["manifest.json"]
    assert coordinator.publication is fake.publication
    assert fake.calls["transport"][0]["url"] == "http://gateway/a2a"
    assert fake.calls["transport"][0]["key"] == "api-key"
    assert fake.calls["transport"][0]["publication"] is fake.publication


def _install_drift_factory(monkeypatch):
    unset = object()
    calls = {"service": [], "loader": [], "publication": [], "store": [], "store_objects": [], "lookups": []}
    verified = object()
    publication = SimpleNamespace(manifest_sha256="e" * 64)
    snapshot_result = object()

    class FakeService:
        def __init__(
            self,
            feast=unset,
            *,
            publication=unset,
            snapshot_lookup=unset,
            feature_service_version=unset,
        ):
            self.feast = feast
            self.publication = publication
            self.snapshot_lookup = snapshot_lookup
            self.feature_service_version = feature_service_version
            calls["service"].append(
                {
                    "feast": feast,
                    "publication": publication,
                    "snapshot_lookup": snapshot_lookup,
                    "feature_service_version": feature_service_version,
                }
            )

    class FakeLoader:
        def __init__(self, manifest):
            self.manifest = manifest
            calls["loader"].append(manifest)

        def verify_only(self):
            calls.setdefault("verify", []).append(self.manifest)
            return verified

    class FakePublication:
        @classmethod
        def from_verified(cls, bundle):
            calls["publication"].append(bundle)
            return publication

    class FakeStore:
        def __init__(self, dsn, feast_repo):
            self.dsn = dsn
            self.feast_repo = feast_repo
            calls["store"].append((dsn, feast_repo))
            calls["store_objects"].append(self)

        async def lookup_customer(self, customer_id, manifest_sha256):
            calls["lookups"].append((customer_id, manifest_sha256))
            return snapshot_result

    monkeypatch.setattr(drift_api, "DriftDetectionService", FakeService)
    monkeypatch.setattr(drift_api, "Section03Loader", FakeLoader)
    monkeypatch.setattr(drift_api, "DriftPublication", FakePublication)
    monkeypatch.setattr(operations_rag, "OperationsStore", FakeStore)
    return SimpleNamespace(
        unset=unset,
        calls=calls,
        verified=verified,
        publication=publication,
        snapshot_result=snapshot_result,
        service_type=FakeService,
    )


def test_drift_factory_requires_dsn_manifest_and_feast_repo(monkeypatch):
    base = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_SECTION03_MANIFEST": "evidence/manifest.json",
        "EDAI2_FEAST_REPO": "infra/feast",
    }
    for missing in base:
        fake = _install_drift_factory(monkeypatch)
        settings = {key: value for key, value in base.items() if key != missing}

        service = drift_api.create_drift_service_from_environment(settings)

        assert isinstance(service, fake.service_type)
        assert fake.calls["service"] == [
            {
                "feast": fake.unset,
                "publication": fake.unset,
                "snapshot_lookup": fake.unset,
                "feature_service_version": fake.unset,
            }
        ]
        assert fake.calls["loader"] == []
        assert fake.calls["publication"] == []
        assert fake.calls["store"] == []


@pytest.mark.asyncio
async def test_drift_factory_wires_store_publication_and_snapshot_closure(monkeypatch):
    fake = _install_drift_factory(monkeypatch)
    settings = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_SECTION03_MANIFEST": "evidence/manifest.json",
        "EDAI2_FEAST_REPO": "infra/feast",
    }

    service = drift_api.create_drift_service_from_environment(settings)

    assert fake.calls["loader"] == ["evidence/manifest.json"]
    assert fake.calls.get("verify") == ["evidence/manifest.json"]
    assert fake.calls["publication"] == [fake.verified]
    assert fake.calls["store"] == [("postgresql://db/edai2", "infra/feast")]
    assert len(fake.calls["service"]) == 1
    call = fake.calls["service"][0]
    store = fake.calls["store_objects"][0]
    assert call["feast"] is store
    assert call["publication"] is fake.publication
    assert call["feature_service_version"] == "e" * 64
    assert callable(call["snapshot_lookup"])
    assert service.publication is fake.publication

    result = await service.snapshot_lookup("CUS-BDG-00000004")

    assert result is fake.snapshot_result
    assert fake.calls["lookups"] == [("CUS-BDG-00000004", "e" * 64)]


def test_drift_factory_returns_default_service_for_an_invalid_manifest(monkeypatch):
    fake = _install_drift_factory(monkeypatch)

    class InvalidLoader:
        def __init__(self, manifest):
            fake.calls["loader"].append(manifest)

        def verify_only(self):
            raise ValueError("invalid")

    monkeypatch.setattr(drift_api, "Section03Loader", InvalidLoader)
    settings = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_SECTION03_MANIFEST": "broken/manifest.json",
        "EDAI2_FEAST_REPO": "infra/feast",
    }

    service = drift_api.create_drift_service_from_environment(settings)

    assert isinstance(service, fake.service_type)
    assert fake.calls["loader"] == ["broken/manifest.json"]
    assert fake.calls["store"] == []
    assert fake.calls["service"] == [
        {
            "feast": fake.unset,
            "publication": fake.unset,
            "snapshot_lookup": fake.unset,
            "feature_service_version": fake.unset,
        }
    ]


def test_drift_factory_reads_os_environ_when_environ_is_omitted(monkeypatch):
    fake = _install_drift_factory(monkeypatch)
    monkeypatch.setenv("EDAI2_POSTGRES_DSN", "postgresql://env/edai2")
    monkeypatch.setenv("EDAI2_SECTION03_MANIFEST", "env/manifest.json")
    monkeypatch.setenv("EDAI2_FEAST_REPO", "env/feast")

    drift_api.create_drift_service_from_environment()

    assert fake.calls["loader"] == ["env/manifest.json"]
    assert fake.calls["store"] == [("postgresql://env/edai2", "env/feast")]
    assert fake.calls["service"][0]["publication"] is fake.publication


def _install_retrieval_factory(monkeypatch):
    unset = object()
    snapshot = "models/bge-snapshot"
    model_files = {"model.safetensors": "a" * 64}
    manifest_hash = "9" * 64
    embedding_hash = "f" * 64
    calls = {
        "service": [],
        "embedder": [],
        "postgres": [],
        "loader": [],
        "store": [],
        "store_objects": [],
        "verified_model": [],
        "embedding_config": [],
    }

    class FakeService:
        def __init__(self, feast=unset, *, embedder=unset, section03_manifest_sha256=unset):
            self.feast = feast
            self.embedder = embedder
            self.section03_manifest_sha256 = section03_manifest_sha256
            calls["service"].append(
                {
                    "feast": feast,
                    "embedder": embedder,
                    "section03_manifest_sha256": section03_manifest_sha256,
                }
            )

    class FakeEmbedder:
        def __init__(self, *, model_path):
            self.model_path = model_path
            self.warmup_calls = 0
            calls["embedder"].append(self)

        def warmup(self):
            self.warmup_calls += 1

    class FakePostgres:
        def __init__(self, *, dsn):
            self.dsn = dsn
            calls["postgres"].append(dsn)

    class FakeStore:
        def __init__(self, dsn, feast_repo, *, embedding_config):
            self.dsn = dsn
            self.feast_repo = feast_repo
            self.embedding_config = embedding_config
            calls["store"].append((dsn, feast_repo, embedding_config))
            calls["store_objects"].append(self)

    class FakeLoader:
        def __init__(self, manifest):
            self.manifest = manifest
            calls["loader"].append(manifest)

        def verify_only(self):
            calls.setdefault("verify", []).append(self.manifest)
            return SimpleNamespace(manifest_sha256=manifest_hash)

    def verified_model(settings):
        calls["verified_model"].append(settings)
        return snapshot, model_files

    def embedding_config_sha256(files):
        calls["embedding_config"].append(files)
        return embedding_hash

    monkeypatch.setattr(retrieval_api, "FeastRetrievalService", FakeService)
    monkeypatch.setattr(retrieval_api, "PinnedBgeEmbedder", FakeEmbedder)
    monkeypatch.setattr(retrieval_api, "FeastPostgresAdapter", FakePostgres)
    monkeypatch.setattr(retrieval_api, "Section03Loader", FakeLoader)
    monkeypatch.setattr(operations_rag, "OperationsStore", FakeStore)
    monkeypatch.setattr(operations_rag, "verified_model", verified_model)
    monkeypatch.setattr(operations_rag, "embedding_config_sha256", embedding_config_sha256)
    return SimpleNamespace(
        unset=unset,
        calls=calls,
        snapshot=snapshot,
        model_files=model_files,
        manifest_hash=manifest_hash,
        embedding_hash=embedding_hash,
        service_type=FakeService,
        embedder_type=FakeEmbedder,
        postgres_type=FakePostgres,
    )


def test_retrieval_factory_rejects_every_incomplete_kind_preflight_gate(monkeypatch):
    invalid_environments = [
        {"EDAI2_RUNTIME_MODE": "kind-preflight"},
        {"EDAI2_ALLOW_FAKE_RETRIEVAL": "1"},
        {
            "EDAI2_ENVIRONMENT": "prod",
            "EDAI2_RUNTIME_MODE": "kind-preflight",
            "EDAI2_ALLOW_FAKE_RETRIEVAL": "1",
        },
        {"EDAI2_ENVIRONMENT": "local", "EDAI2_RUNTIME_MODE": "kind-preflight"},
        {
            "EDAI2_ENVIRONMENT": "local",
            "EDAI2_RUNTIME_MODE": "preflight",
            "EDAI2_ALLOW_FAKE_RETRIEVAL": "1",
        },
        {
            "EDAI2_ENVIRONMENT": "local",
            "EDAI2_RUNTIME_MODE": "kind-preflight",
            "EDAI2_ALLOW_FAKE_RETRIEVAL": "0",
        },
    ]
    for environ in invalid_environments:
        fake = _install_retrieval_factory(monkeypatch)
        with pytest.raises(RuntimeError) as caught:
            retrieval_api.create_retrieval_service_from_environment(environ)
        assert str(caught.value) == (
            "kind-preflight retrieval requires the exact local environment gate"
        )
        assert fake.calls["service"] == []


def test_retrieval_factory_builds_the_exact_kind_preflight_fakes(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)
    environ = {
        "EDAI2_ENVIRONMENT": "local",
        "EDAI2_RUNTIME_MODE": "kind-preflight",
        "EDAI2_ALLOW_FAKE_RETRIEVAL": "1",
    }

    service = retrieval_api.create_retrieval_service_from_environment(environ)

    assert isinstance(service, fake.service_type)
    assert len(fake.calls["service"]) == 1
    call = fake.calls["service"][0]
    assert type(call["feast"]).__name__ == "_KindPreflightFakeRetrieval"
    assert type(call["embedder"]).__name__ == "_KindPreflightFakeEmbedder"
    assert call["section03_manifest_sha256"] is fake.unset
    assert fake.calls["embedder"] == []
    assert fake.calls["postgres"] == []
    assert fake.calls["store"] == []
    assert fake.calls["loader"] == []


def test_retrieval_factory_does_not_trigger_preflight_from_wrong_case_keys(monkeypatch):
    for environ in (
        {"edai2_allow_fake_retrieval": "1"},
        {"edai2_runtime_mode": "kind-preflight"},
    ):
        fake = _install_retrieval_factory(monkeypatch)
        service = retrieval_api.create_retrieval_service_from_environment(environ)
        assert isinstance(service, fake.service_type)
        call = fake.calls["service"][0]
        assert call["feast"] is fake.unset
        assert call["embedder"] is fake.unset
        assert call["section03_manifest_sha256"] is fake.unset


def test_retrieval_factory_with_feast_repo_builds_store_embedder_and_manifest(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)
    environ = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_EMBEDDING_MODEL_PATH": "/models/env-model",
        "EDAI2_FEAST_REPO": "infra/feast",
        "EDAI2_SECTION03_MANIFEST": "evidence/manifest.json",
    }

    service = retrieval_api.create_retrieval_service_from_environment(environ)

    assert fake.calls["verified_model"] == [environ]
    assert fake.calls["embedding_config"] == [fake.model_files]
    assert fake.calls["store"] == [
        ("postgresql://db/edai2", "infra/feast", fake.embedding_hash)
    ]
    assert len(fake.calls["embedder"]) == 1
    embedder = fake.calls["embedder"][0]
    assert embedder.model_path == fake.snapshot
    assert embedder.warmup_calls == 1
    assert fake.calls["loader"] == ["evidence/manifest.json"]
    assert fake.calls.get("verify") == ["evidence/manifest.json"]
    assert fake.calls["postgres"] == []
    assert len(fake.calls["service"]) == 1
    call = fake.calls["service"][0]
    assert call["feast"] is fake.calls["store_objects"][0]
    assert call["embedder"] is embedder
    assert call["section03_manifest_sha256"] == fake.manifest_hash
    assert isinstance(service, fake.service_type)


def test_retrieval_factory_with_feast_repo_skips_warmup_and_missing_manifest(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)
    environ = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_EMBEDDING_MODEL_PATH": "/models/env-model",
        "EDAI2_FEAST_REPO": "infra/feast",
        "EDAI2_EMBEDDING_WARMUP": "0",
    }

    retrieval_api.create_retrieval_service_from_environment(environ)

    embedder = fake.calls["embedder"][0]
    assert embedder.model_path == fake.snapshot
    assert embedder.warmup_calls == 0
    assert fake.calls["loader"] == []
    call = fake.calls["service"][0]
    assert call["feast"] is fake.calls["store_objects"][0]
    assert call["embedder"] is embedder
    assert call["section03_manifest_sha256"] is None


def test_retrieval_factory_with_feast_repo_returns_default_on_invalid_manifest(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)

    class InvalidLoader:
        def __init__(self, manifest):
            fake.calls["loader"].append(manifest)

        def verify_only(self):
            raise ValueError("invalid manifest")

    monkeypatch.setattr(retrieval_api, "Section03Loader", InvalidLoader)
    environ = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_EMBEDDING_MODEL_PATH": "/models/env-model",
        "EDAI2_FEAST_REPO": "infra/feast",
        "EDAI2_SECTION03_MANIFEST": "broken/manifest.json",
    }

    service = retrieval_api.create_retrieval_service_from_environment(environ)

    assert isinstance(service, fake.service_type)
    assert fake.calls["loader"] == ["broken/manifest.json"]
    assert fake.calls["service"] == [
        {
            "feast": fake.unset,
            "embedder": fake.unset,
            "section03_manifest_sha256": fake.unset,
        }
    ]


def test_retrieval_factory_without_feast_repo_uses_postgres_adapter_and_model_path(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)
    environ = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_EMBEDDING_MODEL_PATH": "/models/env-model",
    }

    service = retrieval_api.create_retrieval_service_from_environment(environ)

    assert fake.calls["verified_model"] == []
    assert fake.calls["embedding_config"] == []
    assert fake.calls["store"] == []
    assert fake.calls["loader"] == []
    assert fake.calls["postgres"] == ["postgresql://db/edai2"]
    assert len(fake.calls["embedder"]) == 1
    embedder = fake.calls["embedder"][0]
    assert embedder.model_path == "/models/env-model"
    assert embedder.warmup_calls == 1
    assert len(fake.calls["service"]) == 1
    call = fake.calls["service"][0]
    assert isinstance(call["feast"], fake.postgres_type)
    assert call["feast"].dsn == "postgresql://db/edai2"
    assert call["embedder"] is embedder
    assert call["section03_manifest_sha256"] is fake.unset
    assert isinstance(service, fake.service_type)


def test_retrieval_factory_without_feast_repo_respects_disabled_warmup(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)
    environ = {
        "EDAI2_POSTGRES_DSN": "postgresql://db/edai2",
        "EDAI2_EMBEDDING_MODEL_PATH": "/models/env-model",
        "EDAI2_EMBEDDING_WARMUP": "0",
    }

    retrieval_api.create_retrieval_service_from_environment(environ)

    embedder = fake.calls["embedder"][0]
    assert embedder.model_path == "/models/env-model"
    assert embedder.warmup_calls == 0
    call = fake.calls["service"][0]
    assert call["feast"].dsn == "postgresql://db/edai2"
    assert call["embedder"] is embedder
    assert call["section03_manifest_sha256"] is fake.unset


def test_retrieval_factory_requires_both_dsn_and_model_path(monkeypatch):
    for environ in (
        {"EDAI2_POSTGRES_DSN": "postgresql://db/edai2"},
        {"EDAI2_EMBEDDING_MODEL_PATH": "/models/env-model"},
    ):
        fake = _install_retrieval_factory(monkeypatch)
        with pytest.raises(RuntimeError) as caught:
            retrieval_api.create_retrieval_service_from_environment(environ)
        assert str(caught.value) == (
            "retrieval runtime requires both EDAI2_POSTGRES_DSN and EDAI2_EMBEDDING_MODEL_PATH"
        )
        assert fake.calls["service"] == []


def test_retrieval_factory_defaults_to_unconfigured_service(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)

    service = retrieval_api.create_retrieval_service_from_environment({})

    assert isinstance(service, fake.service_type)
    assert fake.calls["service"] == [
        {
            "feast": fake.unset,
            "embedder": fake.unset,
            "section03_manifest_sha256": fake.unset,
        }
    ]
    assert fake.calls["embedder"] == []
    assert fake.calls["postgres"] == []
    assert fake.calls["store"] == []
    assert fake.calls["loader"] == []


def test_retrieval_factory_reads_os_environ_when_environ_is_omitted(monkeypatch):
    fake = _install_retrieval_factory(monkeypatch)
    monkeypatch.setenv("EDAI2_ENVIRONMENT", "local")
    monkeypatch.setenv("EDAI2_RUNTIME_MODE", "kind-preflight")
    monkeypatch.setenv("EDAI2_ALLOW_FAKE_RETRIEVAL", "1")

    retrieval_api.create_retrieval_service_from_environment()

    call = fake.calls["service"][0]
    assert type(call["feast"]).__name__ == "_KindPreflightFakeRetrieval"
    assert type(call["embedder"]).__name__ == "_KindPreflightFakeEmbedder"


def test_missing_result_exact_messages_and_tool_selection():
    target = "detect_customer_order_drift"
    other = "search_ecommerce_knowledge"
    timed_out = ToolCallRecord(
        tool=target, status="timed_out", duration_ms=10.0, error_code="dependency_timeout"
    )
    assert coordinator_module._missing_result([timed_out], target, "Population drift") == (
        "Population drift could not be loaded because the tool timed out."
    )
    assert coordinator_module._missing_result([timed_out], other, "Operational knowledge") == (
        "Operational knowledge is unavailable."
    )
    unavailable = ToolCallRecord(
        tool=target, status="failed", duration_ms=5.0, error_code="feature_unavailable"
    )
    assert coordinator_module._missing_result([unavailable], target, "Population drift") == (
        "Population drift is unavailable for the requested dates."
    )
    citation = ToolCallRecord(
        tool=target, status="failed", duration_ms=5.0, error_code="citation_integrity"
    )
    assert coordinator_module._missing_result([citation], target, "Population drift") == (
        "Population drift could not be verified."
    )
    other_error = ToolCallRecord(
        tool=target, status="failed", duration_ms=5.0, error_code="dependency_timeout"
    )
    assert coordinator_module._missing_result([other_error], target, "Population drift") == (
        "Population drift is unavailable."
    )
    assert coordinator_module._missing_result([], target, "Population drift") == (
        "Population drift is unavailable."
    )
    succeeded_with_error = ToolCallRecord(
        tool=target, status="succeeded", duration_ms=1.0, error_code="feature_unavailable"
    )
    assert coordinator_module._missing_result([succeeded_with_error], target, "Population drift") == (
        "Population drift is unavailable."
    )


def _chat_request(message, route="auto", session_id=None):
    return ChatRequest(
        session_id=session_id or UUID("00000000-0000-4000-8000-000000000701"),
        message=message,
        route=route,
    )


def _abstained_response(request_id, answer, *, reason=None, tool_calls=None):
    return ChatResponse(
        request_id=request_id,
        route="abstain",
        answer=answer,
        claims=[],
        agent_name="commerce-coordinator",
        agent_version="local-facade",
        model_version="unavailable",
        index_version=None,
        tool_calls=[] if tool_calls is None else tool_calls,
        safety_action="abstain",
        reason=reason,
    )


def _chat_response_for_render(**overrides):
    fields = {
        "request_id": UUID("00000000-0000-4000-8000-000000000601"),
        "route": "support",
        "answer": "raw answer",
        "claims": [],
        "agent_name": "commerce-coordinator",
        "agent_version": "v1",
        "model_version": "model-v1",
        "index_version": "old-index",
        "tool_calls": [],
        "safety_action": "redact",
        "reason": None,
        "knowledge_evidence": None,
        "drift_evidence": None,
        "agent_task_id": None,
    }
    fields.update(overrides)
    return ChatResponse(**fields)


def _render_request(message="Did customer CUS-BDG-00000004 order frequency change between 2026-04-11 and 2026-04-30?"):
    return ChatRequest(
        session_id=UUID("00000000-0000-4000-8000-000000000801"),
        message=message,
        route="auto",
    )


def _drift_sentence():
    return (
        "For 2026-04-11 through 2026-04-30 UTC, compared with the 2026-04-10 baseline, "
        "PSI peaked at 0.120527 on 2026-04-30 (warning, 11,966 customers)."
    )


@pytest.mark.asyncio
async def test_coordinator_unsupported_request_records_exact_abstention_and_telemetry(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000501")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    sink = InMemoryTelemetrySink()
    port = _RecordingCoordinatorPort(_grounded_reply())
    coordinator = coordinator_module.CommerceAgentCoordinator(
        agent=port, telemetry=TelemetryRecorder(sink)
    )
    request = _chat_request(
        "What's the weather tomorrow?",
        route="auto",
        session_id=UUID("00000000-0000-4000-8000-000000000123"),
    )

    response = await coordinator.chat(request)

    assert response == _abstained_response(
        request_id,
        "I can help with operational definitions, runbooks, and measured customer order frequency drift.",
        reason="unsupported_request",
    )
    assert port.calls == []
    assert len(sink.events) == 1
    attributes = sink.events[0].attributes
    assert attributes["coordinator.route"] == "abstain"
    assert attributes["coordinator.runtime_variant"] == "v1-primary"
    assert attributes["coordinator.destination"] == "coordinator-v1-primary"
    assert attributes["coordinator.experiment"] == "promoted"
    assert attributes["coordinator.safety_action"] == "abstain"


@pytest.mark.asyncio
async def test_coordinator_without_agent_records_exact_abstention_and_telemetry(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000502")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    sink = InMemoryTelemetrySink()
    coordinator = coordinator_module.CommerceAgentCoordinator(
        agent=None, telemetry=TelemetryRecorder(sink)
    )
    request = _chat_request("What counts as an order?", route="auto")

    response = await coordinator.chat(request)

    assert response == _abstained_response(
        request_id, "I cannot provide a verified answer.", reason=None
    )
    attributes = sink.events[0].attributes
    assert attributes["coordinator.route"] == "support"
    assert attributes["coordinator.runtime_variant"] == "v1-primary"
    assert attributes["coordinator.destination"] == "coordinator-v1-primary"
    assert attributes["coordinator.safety_action"] == "abstain"


@pytest.mark.asyncio
async def test_coordinator_drift_without_dates_returns_clarification_with_published_range(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000503")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    sink = InMemoryTelemetrySink()
    publication = _standard_publication(
        baseline_date=date(2026, 4, 10),
        monitoring_start=date(2026, 4, 10),
        monitoring_end=date(2026, 5, 1),
    )
    port = _RecordingCoordinatorPort(_grounded_reply())
    coordinator = coordinator_module.CommerceAgentCoordinator(
        agent=port,
        telemetry=TelemetryRecorder(sink),
        publication=publication,
    )
    request = _chat_request("Did order frequency change recently?", route="auto")

    response = await coordinator.chat(request)

    assert response == _abstained_response(
        request_id,
        "Please give the comparison start and end dates in UTC. "
        "Published comparison dates are 2026-04-11 through 2026-05-01.",
        reason="comparison_dates_required",
    )
    assert port.calls == []
    attributes = sink.events[0].attributes
    assert attributes["coordinator.route"] == "drift"
    assert attributes["coordinator.runtime_variant"] == "v1-primary"
    assert attributes["coordinator.destination"] == "coordinator-v1-primary"


@pytest.mark.asyncio
async def test_coordinator_clarification_uses_later_monitoring_start(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000504")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    publication = _standard_publication(
        baseline_date=date(2026, 4, 10),
        monitoring_start=date(2026, 4, 15),
        monitoring_end=date(2026, 5, 1),
    )
    port = _RecordingCoordinatorPort(_grounded_reply())
    coordinator = coordinator_module.CommerceAgentCoordinator(
        agent=port, publication=publication
    )
    request = _chat_request("Did order frequency change recently?", route="auto")

    response = await coordinator.chat(request)

    assert response.answer == (
        "Please give the comparison start and end dates in UTC. "
        "Published comparison dates are 2026-04-15 through 2026-05-01."
    )
    assert response.reason == "comparison_dates_required"
    assert port.calls == []


@pytest.mark.asyncio
async def test_coordinator_reversed_dates_return_clarification_without_calling_agent(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000505")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    port = _RecordingCoordinatorPort(_grounded_reply())
    coordinator = coordinator_module.CommerceAgentCoordinator(agent=port)
    request = _chat_request(
        "Did order frequency change between 2026-04-30 and 2026-04-11?"
    )

    response = await coordinator.chat(request)

    assert response == _abstained_response(
        request_id,
        "Please give the comparison start and end dates in UTC.",
        reason="comparison_dates_required",
    )
    assert port.calls == []


@pytest.mark.asyncio
async def test_coordinator_invalid_iso_date_is_treated_as_missing_dates(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000506")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    port = _RecordingCoordinatorPort(_grounded_reply())
    coordinator = coordinator_module.CommerceAgentCoordinator(agent=port)
    request = _chat_request(
        "Did order frequency change between 2026-02-30 and 2026-03-02?"
    )

    response = await coordinator.chat(request)

    assert response == _abstained_response(
        request_id,
        "Please give the comparison start and end dates in UTC.",
        reason="comparison_dates_required",
    )
    assert port.calls == []


@pytest.mark.asyncio
async def test_coordinator_equal_comparison_dates_are_not_treated_as_missing():
    response = _grounded_reply(
        route="drift", answer="Order frequency is unchanged.", citation_kind="drift"
    )
    port = _RecordingCoordinatorPort(response)
    coordinator = coordinator_module.CommerceAgentCoordinator(agent=port)
    request = _chat_request(
        "Did order frequency change between 2026-04-11 and 2026-04-11?"
    )

    result = await coordinator.chat(request)

    assert result == response
    assert port.calls == [(request, "v1-primary", "drift")]


@pytest.mark.asyncio
async def test_coordinator_combined_clarification_appends_answer_and_keeps_claims(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000507")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    source = _grounded_reply(route="support", answer="Count each placed order once.")
    port = _RecordingCoordinatorPort(source)
    sink = InMemoryTelemetrySink()
    coordinator = coordinator_module.CommerceAgentCoordinator(
        agent=port, telemetry=TelemetryRecorder(sink)
    )
    request = _chat_request("Explain what counts, then check order frequency recently.")

    result = await coordinator.chat(request)

    expected = ChatResponse(
        request_id=source.request_id,
        route="combined",
        answer=(
            "Count each placed order once.\n\n"
            "Please give the comparison start and end dates in UTC."
        ),
        claims=source.claims,
        agent_name=source.agent_name,
        agent_version=source.agent_version,
        model_version=source.model_version,
        index_version=source.index_version,
        tool_calls=source.tool_calls,
        safety_action="allow",
        reason="comparison_dates_required",
        knowledge_evidence=source.knowledge_evidence,
        drift_evidence=source.drift_evidence,
        agent_task_id=source.agent_task_id,
    )
    assert result == expected
    assert port.calls == [(request, "v1-primary", "support")]
    attributes = sink.events[0].attributes
    assert attributes["coordinator.route"] == "combined"
    assert attributes["coordinator.runtime_variant"] == "v1-primary"
    assert attributes["coordinator.destination"] == "coordinator-v1-primary"
    assert attributes["coordinator.safety_action"] == "allow"


@pytest.mark.asyncio
async def test_coordinator_combined_clarification_abstains_when_response_has_no_claims(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000508")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    tool_call = ToolCallRecord(
        tool="search_ecommerce_knowledge",
        status="succeeded",
        duration_ms=2.0,
        error_code=None,
    )
    source = _chat_response_for_render(
        route="support", answer="Unverified answer.", claims=[], tool_calls=[tool_call]
    )
    port = _RecordingCoordinatorPort(source)
    coordinator = coordinator_module.CommerceAgentCoordinator(agent=port)
    request = _chat_request("Explain what counts, then check order frequency recently.")

    result = await coordinator.chat(request)

    assert result == _abstained_response(
        request_id,
        "I cannot provide a verified answer.\n\n"
        "Please give the comparison start and end dates in UTC.",
        reason="comparison_dates_required",
        tool_calls=[tool_call],
    )
    assert port.calls == [(request, "v1-primary", "support")]


@pytest.mark.asyncio
async def test_coordinator_timeout_records_exact_abstention_and_telemetry(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000509")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    sink = InMemoryTelemetrySink()
    port = _RecordingCoordinatorPort(TimeoutError("slow"))
    coordinator = coordinator_module.CommerceAgentCoordinator(
        agent=port, telemetry=TelemetryRecorder(sink)
    )
    request = _chat_request("What counts as an order?", route="auto")

    response = await coordinator.chat(request)

    assert response == _abstained_response(
        request_id, "The coordinator timed out.", reason="dependency_timeout"
    )
    assert port.calls == [(request, "v1-primary", "support")]
    attributes = sink.events[0].attributes
    assert attributes["coordinator.route"] == "support"
    assert attributes["coordinator.runtime_variant"] == "v1-primary"
    assert attributes["coordinator.destination"] == "coordinator-v1-primary"
    assert attributes["coordinator.safety_action"] == "abstain"


@pytest.mark.asyncio
async def test_coordinator_dependency_failure_records_exact_abstention_and_telemetry(monkeypatch):
    request_id = UUID("00000000-0000-4000-8000-000000000510")
    monkeypatch.setattr(coordinator_module, "uuid4", lambda: request_id)
    sink = InMemoryTelemetrySink()
    port = _RecordingCoordinatorPort(RuntimeError("offline"))
    coordinator = coordinator_module.CommerceAgentCoordinator(
        agent=port, telemetry=TelemetryRecorder(sink)
    )
    request = _chat_request("What counts as an order?", route="auto")

    response = await coordinator.chat(request)

    assert response == _abstained_response(
        request_id, "The coordinator is unavailable.", reason="dependency_failure"
    )
    assert port.calls == [(request, "v1-primary", "support")]
    attributes = sink.events[0].attributes
    assert attributes["coordinator.route"] == "support"
    assert attributes["coordinator.runtime_variant"] == "v1-primary"
    assert attributes["coordinator.destination"] == "coordinator-v1-primary"
    assert attributes["coordinator.safety_action"] == "abstain"


@pytest.mark.asyncio
async def test_coordinator_combined_route_without_clarification_renders_evidence(monkeypatch):
    tool_call = ToolCallRecord(
        tool="search_ecommerce_knowledge",
        status="timed_out",
        duration_ms=10.0,
        error_code=None,
    )
    source = _chat_response_for_render(
        route="combined", answer="raw", claims=[], tool_calls=[tool_call]
    )
    port = _RecordingCoordinatorPort(source)
    coordinator = coordinator_module.CommerceAgentCoordinator(agent=port)
    request = _chat_request(
        "Explain what counts, then check order frequency.",
        route="combined",
    )

    response = await coordinator.chat(request)

    expected = _chat_response_for_render(
        route="abstain",
        answer=(
            "Operational knowledge could not be loaded because the tool timed out.\n\n"
            "Population drift is unavailable."
        ),
        claims=[],
        tool_calls=[tool_call],
        safety_action="abstain",
        index_version=None,
    )
    assert response == expected
    assert port.calls == [(request, "v1-primary", "combined")]


def test_render_evidence_support_with_valid_knowledge_keeps_claims_and_answer():
    first = _knowledge_match("First passage.")
    second = _knowledge_match(
        "Second passage.",
        citation_overrides={
            "category": "runbook",
            "source_path": "data/knowledge/operations/customer-order-frequency-runbook.md",
        },
    )
    knowledge = _knowledge_response([first, second])
    tool_call = ToolCallRecord(
        tool="search_ecommerce_knowledge",
        status="succeeded",
        duration_ms=5.0,
        error_code=None,
    )
    response = _chat_response_for_render(
        route="drift",
        knowledge_evidence=knowledge,
        drift_evidence=_standard_drift_result(),
        tool_calls=[tool_call],
        safety_action="redact",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(
        response, "support", _render_request("What counts as order frequency?")
    )

    expected = _chat_response_for_render(
        route="support",
        answer="First passage.\n\nSecond passage.",
        claims=[
            GroundedClaim(text="First passage.", citations=[first.citation]),
            GroundedClaim(text="Second passage.", citations=[second.citation]),
        ],
        knowledge_evidence=knowledge,
        drift_evidence=None,
        tool_calls=[tool_call],
        safety_action="allow",
        index_version="rag-index-1",
    )
    assert result == expected


def test_render_evidence_rejects_untrusted_knowledge_citations():
    invalid_overrides = [
        {"source_path": None},
        {"index_version": "different-index"},
        {"category": "returns"},
        {"content_sha256": "0" * 64},
    ]
    coordinator = coordinator_module.CommerceAgentCoordinator()
    for overrides in invalid_overrides:
        match = _knowledge_match("Passage.", citation_overrides=overrides)
        knowledge = _knowledge_response([match])
        response = _chat_response_for_render(
            route="support",
            knowledge_evidence=knowledge,
            drift_evidence=_standard_drift_result(),
            claims=[GroundedClaim(text="stale", citations=[match.citation])],
            safety_action="allow",
            index_version="old-index",
        )

        result = coordinator._render_evidence(
            response, "support", _render_request("What counts as order frequency?")
        )

        expected = _chat_response_for_render(
            route="abstain",
            answer="Operational knowledge could not be verified.",
            claims=[],
            knowledge_evidence=None,
            drift_evidence=None,
            safety_action="abstain",
            index_version=None,
        )
        assert result == expected


def test_render_evidence_handles_no_matching_knowledge_abstention():
    knowledge = _knowledge_response([], abstained=True, reason="no_matching_knowledge")
    response = _chat_response_for_render(
        route="support",
        knowledge_evidence=knowledge,
        safety_action="allow",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(
        response, "support", _render_request("What counts as order frequency?")
    )

    expected = _chat_response_for_render(
        route="abstain",
        answer="No matching operational knowledge was found.",
        claims=[],
        knowledge_evidence=knowledge,
        drift_evidence=None,
        safety_action="abstain",
        index_version="rag-index-1",
    )
    assert result == expected


def test_render_evidence_uses_missing_result_for_other_knowledge_abstention():
    knowledge = _knowledge_response([], abstained=True, reason="stale_index")
    tool_call = ToolCallRecord(
        tool="search_ecommerce_knowledge",
        status="failed",
        duration_ms=7.0,
        error_code="feature_unavailable",
    )
    response = _chat_response_for_render(
        route="support",
        knowledge_evidence=knowledge,
        tool_calls=[tool_call],
        safety_action="allow",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(
        response, "support", _render_request("What counts as order frequency?")
    )

    expected = _chat_response_for_render(
        route="abstain",
        answer="Operational knowledge is unavailable for the requested dates.",
        claims=[],
        knowledge_evidence=knowledge,
        drift_evidence=None,
        tool_calls=[tool_call],
        safety_action="abstain",
        index_version="rag-index-1",
    )
    assert result == expected


def test_render_evidence_reports_missing_knowledge_without_evidence():
    response = _chat_response_for_render(
        route="support",
        knowledge_evidence=None,
        safety_action="allow",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(
        response, "support", _render_request("What counts as order frequency?")
    )

    expected = _chat_response_for_render(
        route="abstain",
        answer="Operational knowledge is unavailable.",
        claims=[],
        knowledge_evidence=None,
        drift_evidence=None,
        safety_action="abstain",
        index_version=None,
    )
    assert result == expected


def test_render_evidence_drift_with_snapshot_formats_claim_and_sections():
    drift = _standard_drift_result(snapshot=_standard_snapshot(), context_status="found")
    response = _chat_response_for_render(
        route="support",
        knowledge_evidence=_knowledge_response([_knowledge_match("Ignored passage.")]),
        drift_evidence=drift,
        safety_action="redact",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(response, "drift", _render_request())

    drift_text = _drift_sentence()
    snapshot_text = (
        "Customer CUS-BDG-00000004 had 2 orders in the 90-day snapshot at "
        "2026-04-24T23:59:00+00:00."
    )
    expected = _chat_response_for_render(
        route="drift",
        answer=drift_text + "\n\n" + snapshot_text,
        claims=[GroundedClaim(text=drift_text, citations=[drift.evidence])],
        knowledge_evidence=None,
        drift_evidence=drift,
        safety_action="allow",
        index_version=None,
    )
    assert result == expected


def test_render_evidence_drift_reports_customer_context_status_messages():
    coordinator = coordinator_module.CommerceAgentCoordinator()
    cases = [
        ("not_found", "No customer snapshot was found for that ID."),
        ("after_cutoff", "No customer snapshot was available at that cutoff."),
        ("dependency_timeout", "The customer snapshot could not be loaded."),
        ("dependency_failure", "The customer snapshot could not be loaded."),
        ("found", "The customer snapshot could not be loaded."),
        (None, "The customer snapshot for CUS-BDG-00000004 was not checked."),
    ]
    for status, suffix in cases:
        drift = _standard_drift_result(snapshot=None, context_status=status)
        response = _chat_response_for_render(
            route="support",
            drift_evidence=drift,
            safety_action="redact",
            index_version="old-index",
        )

        result = coordinator._render_evidence(response, "drift", _render_request())

        answer = _drift_sentence() + "\n\n" + suffix
        expected = _chat_response_for_render(
            route="drift",
            answer=answer,
            claims=[GroundedClaim(text=_drift_sentence(), citations=[drift.evidence])],
            knowledge_evidence=None,
            drift_evidence=drift,
            safety_action="allow",
            index_version=None,
        )
        assert result == expected


def test_render_evidence_drops_unverified_drift_result():
    drift = _standard_drift_result(result_sha256="0" * 64)
    response = _chat_response_for_render(
        route="support",
        drift_evidence=drift,
        safety_action="allow",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(response, "drift", _render_request())

    expected = _chat_response_for_render(
        route="abstain",
        answer="The population drift result could not be verified.",
        claims=[],
        knowledge_evidence=None,
        drift_evidence=None,
        safety_action="abstain",
        index_version=None,
    )
    assert result == expected


def test_render_evidence_reports_missing_drift_tool_result():
    tool_call = ToolCallRecord(
        tool="detect_customer_order_drift",
        status="timed_out",
        duration_ms=10.0,
        error_code="dependency_timeout",
    )
    response = _chat_response_for_render(
        route="support",
        drift_evidence=None,
        tool_calls=[tool_call],
        safety_action="allow",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(response, "drift", _render_request())

    expected = _chat_response_for_render(
        route="abstain",
        answer="Population drift could not be loaded because the tool timed out.",
        claims=[],
        knowledge_evidence=None,
        drift_evidence=None,
        tool_calls=[tool_call],
        safety_action="abstain",
        index_version=None,
    )
    assert result == expected


def test_render_evidence_combined_joins_knowledge_and_drift_claims():
    knowledge_match = _knowledge_match("Combined passage.")
    knowledge = _knowledge_response([knowledge_match])
    drift = _standard_drift_result(snapshot=None, context_status="not_found")
    response = _chat_response_for_render(
        route="support",
        knowledge_evidence=knowledge,
        drift_evidence=drift,
        safety_action="redact",
        index_version="old-index",
    )
    coordinator = coordinator_module.CommerceAgentCoordinator()

    result = coordinator._render_evidence(response, "combined", _render_request())

    drift_text = _drift_sentence()
    expected_answer = (
        "Combined passage.\n\n"
        + drift_text
        + "\n\nNo customer snapshot was found for that ID."
    )
    expected = _chat_response_for_render(
        route="combined",
        answer=expected_answer,
        claims=[
            GroundedClaim(text="Combined passage.", citations=[knowledge_match.citation]),
            GroundedClaim(text=drift_text, citations=[drift.evidence]),
        ],
        knowledge_evidence=knowledge,
        drift_evidence=drift,
        safety_action="allow",
        index_version="rag-index-1",
    )
    assert result == expected


def _verify_drift(drift, message="Did customer CUS-BDG-00000004 order frequency change between 2026-04-11 and 2026-04-30?", publication=None):
    coordinator = coordinator_module.CommerceAgentCoordinator(publication=publication)
    request = ChatRequest(
        session_id=UUID("00000000-0000-4000-8000-000000000802"),
        message=message,
        route="auto",
    )
    return coordinator._verified_drift(drift, request)


def test_verified_drift_accepts_valid_drift_snapshot_and_publication():
    standard_snapshot = _standard_snapshot()
    standard_drift = _standard_drift_result(
        snapshot=standard_snapshot, context_status="found"
    )
    assert _verify_drift(standard_drift) is True
    assert _verify_drift(standard_drift, publication=_standard_publication()) is True

    boundary_snapshot = _standard_snapshot(
        created=datetime(2026, 4, 30, tzinfo=UTC),
        event_timestamp=datetime(2026, 5, 1, tzinfo=UTC),
    )
    boundary_drift = _standard_drift_result(
        snapshot=boundary_snapshot, context_status="found"
    )
    assert _verify_drift(boundary_drift) is True


def test_verified_drift_rejects_missing_or_mismatched_result_hash():
    missing_evidence = _standard_drift_result()
    missing_evidence.evidence = None
    assert _verify_drift(missing_evidence) is False
    assert _verify_drift(_standard_drift_result(result_sha256="0" * 64)) is False


def test_verified_drift_rejects_mismatched_monitoring_date():
    drift = _standard_drift_result(
        evidence_overrides={"monitoring_date": date(2026, 4, 29)}
    )
    assert _verify_drift(drift) is False


def test_verified_drift_rejects_untrusted_snapshot_fields():
    message = "Did customer CUS-BDG-00000004 order frequency change between 2026-04-11 and 2026-04-30?"
    snapshots = [
        _standard_snapshot(manifest_sha256="c" * 64),
        _standard_snapshot(
            created=datetime(2026, 4, 25, tzinfo=UTC),
            event_timestamp=datetime(2026, 4, 24, 23, 59, tzinfo=UTC),
        ),
        _standard_snapshot(event_timestamp=datetime(2026, 5, 2, tzinfo=UTC)),
        _standard_snapshot(id="CUS-OTHER-00000001"),
    ]
    for snapshot in snapshots:
        drift = _standard_drift_result(snapshot=snapshot, context_status="found")
        assert _verify_drift(drift, message) is False


def test_verified_drift_rejects_mismatched_request_comparison_dates():
    drift = _standard_drift_result()
    assert _verify_drift(
        drift,
        "Did customer CUS-BDG-00000004 order frequency change between 2026-04-12 and 2026-04-30?",
    ) is False
    assert _verify_drift(
        drift,
        "Did customer CUS-BDG-00000004 order frequency change between 2026-04-11 and 2026-04-29?",
    ) is False


def test_verified_drift_requires_publication_hashes_and_baseline_to_match():
    drift = _standard_drift_result()
    assert _verify_drift(
        drift, publication=_standard_publication(manifest_sha256="x" * 64)
    ) is False
    assert _verify_drift(
        drift, publication=_standard_publication(health_sha256="y" * 64)
    ) is False
    assert _verify_drift(
        drift, publication=_standard_publication(baseline_date=date(2026, 4, 9))
    ) is False
    assert _verify_drift(drift, publication=_standard_publication()) is True

