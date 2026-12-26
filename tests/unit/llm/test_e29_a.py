"""Offline tests for the operations RAG store and verification helpers using fakes."""

from __future__ import annotations

import csv
import hashlib
import json
import struct
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from e29_fakes import RecordingConnection, flat, install_feast, operations_store
from vina_bim_shop.llm.adapters import operations_rag
from vina_bim_shop.llm.adapters.feast_postgres import CandidateIndexError, StaleActiveAliasError
from vina_bim_shop.llm.contracts import (
    CustomerSnapshot,
    IndexBuildReport,
    KnowledgeCitation,
    SearchMatch,
)
from vina_bim_shop.llm.safety import CitationIntegrityError
from vina_bim_shop.llm.section03_ingestion import VerifiedSection03

ACTIVE_VERSION_SQL = "SELECT index_version FROM edai2_rag_active_alias WHERE alias_name = 'active'"
BASE_VALIDATED_SQL = (
    "SELECT validation_sha256 IS NOT NULL AS validated FROM edai2_rag_candidate_version "
    "WHERE index_version = %s"
)
CANDIDATE_ROWS_SQL = (
    "SELECT * FROM edai2_rag_candidate_feature WHERE index_version = %s ORDER BY chunk_id"
)
SEARCH_SQL = (
    "SELECT *, embedding::vector <=> %s::vector AS distance FROM edai2_rag_candidate_feature "
    "WHERE index_version = %s AND (%s::text IS NULL OR category = %s) "
    "AND effective_from <= %s AND (effective_to IS NULL OR %s < effective_to) "
    "ORDER BY distance, chunk_id LIMIT %s"
)
GET_CHUNK_SQL = (
    "SELECT * FROM edai2_rag_candidate_feature "
    "WHERE index_version = %s AND chunk_id = %s AND content_sha256 = %s "
    "AND effective_from <= CURRENT_TIMESTAMP "
    "AND (effective_to IS NULL OR CURRENT_TIMESTAMP < effective_to)"
)
LOOKUP_CHUNK_SQL = (
    "SELECT chunk.* FROM edai2_rag_candidate_feature AS chunk "
    "JOIN edai2_rag_active_alias AS active ON active.index_version = chunk.index_version "
    "WHERE active.alias_name = 'active' AND chunk.index_version = %s AND chunk.chunk_id = %s "
    "AND effective_from <= CURRENT_TIMESTAMP "
    "AND (effective_to IS NULL OR CURRENT_TIMESTAMP < effective_to)"
)
GOVERNANCE_INSERT_SQL = (
    "INSERT INTO edai2_rag_governance VALUES (%s, %s, %s) "
    "ON CONFLICT (run_id) DO UPDATE SET run_id = EXCLUDED.run_id "
    "WHERE edai2_rag_governance.index_version = EXCLUDED.index_version "
    "AND edai2_rag_governance.validation_sha256 = EXCLUDED.validation_sha256 "
    "RETURNING run_id"
)
GOVERNANCE_UPDATE_SQL = (
    "UPDATE edai2_rag_candidate_version "
    "SET validation_sha256 = %s, validated_at = CURRENT_TIMESTAMP "
    "WHERE index_version = %s AND validation_sha256 IS NULL"
)
ACTIVE_IF_CURRENT_SQL = (
    "SELECT index_version, activation_run_id FROM edai2_rag_active_alias "
    "WHERE alias_name = 'active' FOR SHARE"
)
ACTIVE_FOR_UPDATE_SQL = (
    "SELECT index_version, activation_run_id FROM edai2_rag_active_alias "
    "WHERE alias_name = 'active' FOR UPDATE"
)
COMPLETED_SQL = (
    "SELECT index_version, previous_index_version FROM edai2_rag_activation WHERE run_id = %s"
)
ELIGIBLE_SQL = (
    "SELECT COUNT(DISTINCT document_id) = 3 AS complete FROM edai2_rag_candidate_feature "
    "WHERE index_version = %s AND effective_from <= CURRENT_TIMESTAMP "
    "AND (effective_to IS NULL OR CURRENT_TIMESTAMP < effective_to)"
)
GOVERNED_SQL = (
    "SELECT 1 FROM edai2_rag_governance g JOIN edai2_rag_candidate_version c USING (index_version) "
    "WHERE g.run_id = %s AND g.index_version = %s AND c.validation_sha256 IS NOT NULL"
)
ACTIVATION_INSERT_SQL = "INSERT INTO edai2_rag_activation VALUES (%s, %s, %s)"
ALIAS_UPDATE_SQL = (
    "UPDATE edai2_rag_active_alias SET index_version = %s, activation_run_id = %s, "
    "updated_at = CURRENT_TIMESTAMP WHERE alias_name = 'active'"
)


def _write_model_snapshot(tmp_path: Path):
    model = tmp_path / "snapshot"
    (model / "nested").mkdir(parents=True)
    contents = {
        "config.json": b'{"model": "bge-small"}\n',
        "nested/weights.bin": b"\x00\x01weight-bytes\n",
    }
    for relative, payload in contents.items():
        (model / relative).write_bytes(payload)
    expected = {relative: hashlib.sha256(payload).hexdigest() for relative, payload in contents.items()}
    manifest = tmp_path / "embedding_manifest.json"
    manifest.write_text(
        json.dumps(
            {"revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", "files": expected},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return model, manifest, expected


def _customer_row(customer_id: str, manifest_sha256: str) -> dict:
    return {
        "id": customer_id,
        "event_timestamp": "2025-02-01T10:00:00Z",
        "f_customer_total_orders_90d": 5,
        "f_customer_paid_revenue_90d": 120.5,
        "f_customer_avg_order_value_90d": 24.1,
        "f_customer_distinct_categories_90d": 3,
        "f_stream_views_60m": 12,
        "f_stream_add_to_cart_60m": 4,
        "f_stream_checkout_started_60m": 2,
        "f_stream_order_placed_60m": 1,
        "f_stream_cart_to_purchase_ratio_60m": 0.5,
        "created": "2025-02-01T10:00:00Z",
        "manifest_sha256": manifest_sha256,
    }


@pytest.fixture
def verified_row() -> dict:
    content = "Consult the runbook when customer order frequency changes."
    vector = [0.0, 1.0] + [0.0] * 382
    return {
        "chunk_id": "chunk-runbook-01",
        "index_version": "rag-index-1",
        "source_path": "data/knowledge/operations/customer-order-frequency-runbook.md",
        "document_id": "customer-order-frequency-runbook",
        "version": "2.0.0",
        "category": "runbook",
        "effective_from": datetime(2025, 1, 1, tzinfo=UTC),
        "effective_to": datetime(2025, 12, 31, tzinfo=UTC),
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "content": content,
        "embedding": vector,
        "embedding_sha256": hashlib.sha256(struct.pack("<384f", *vector)).hexdigest(),
        "observed_at": datetime(2025, 2, 1, tzinfo=UTC),
    }


def _expected_match(score: float) -> SearchMatch:
    return SearchMatch(
        content="Consult the runbook when customer order frequency changes.",
        score=score,
        citation=KnowledgeCitation(
            chunk_id="chunk-runbook-01",
            index_version="rag-index-1",
            source_path="data/knowledge/operations/customer-order-frequency-runbook.md",
            document_id="customer-order-frequency-runbook",
            version="2.0.0",
            category="runbook",
            effective_from=datetime(2025, 1, 1, tzinfo=UTC),
            effective_to=datetime(2025, 12, 31, tzinfo=UTC),
            content_sha256=hashlib.sha256(
                b"Consult the runbook when customer order frequency changes."
            ).hexdigest(),
        ),
    )


@pytest.fixture
def release_report() -> IndexBuildReport:
    content = b"Consult the runbook when customer order frequency changes."
    vector = [0.0, 1.0] + [0.0] * 382
    return IndexBuildReport(
        index_version="rag-index-1",
        candidate_label="operations",
        document_count=3,
        document_version_count=3,
        chunk_count=1,
        embedding_dimension=384,
        source_sha256={"customer-order-frequency-runbook.md": "1" * 64},
        version_content_sha256={"customer-order-frequency-runbook@2.0.0": "2" * 64},
        chunk_content_sha256={"chunk-runbook-01": hashlib.sha256(content).hexdigest()},
        embedding_sha256={
            "chunk-runbook-01": hashlib.sha256(struct.pack("<384f", *vector)).hexdigest()
        },
        embedding_model="BAAI/bge-small-en-v1.5",
        embedding_revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        tokenizer_model="BAAI/bge-small-en-v1.5",
        tokenizer_revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    )


@pytest.fixture
def publish_case(tmp_path: Path) -> SimpleNamespace:
    training_path = tmp_path / "section03_training.csv"
    fieldnames = [
        "id",
        "event_timestamp",
        "label",
        "f_customer_total_orders_90d",
        "f_customer_paid_revenue_90d",
        "f_customer_avg_order_value_90d",
        "f_customer_distinct_categories_90d",
        "f_stream_views_60m",
        "f_stream_add_to_cart_60m",
        "f_stream_checkout_started_60m",
        "f_stream_order_placed_60m",
        "f_stream_cart_to_purchase_ratio_60m",
        "created",
    ]
    with training_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            [
                {
                    "id": "CUS-003",
                    "event_timestamp": "2025-03-02T10:00:00Z",
                    "label": "1",
                    "f_customer_total_orders_90d": "6",
                    "f_customer_paid_revenue_90d": "199.95",
                    "f_customer_avg_order_value_90d": "33.325",
                    "f_customer_distinct_categories_90d": "4",
                    "f_stream_views_60m": "50",
                    "f_stream_add_to_cart_60m": "5",
                    "f_stream_checkout_started_60m": "3",
                    "f_stream_order_placed_60m": "2",
                    "f_stream_cart_to_purchase_ratio_60m": "0.4",
                    "created": "2025-03-01T09:00:00Z",
                },
                {
                    "id": "CUS-001",
                    "event_timestamp": "2025-03-02T08:00:00Z",
                    "label": "0",
                    "f_customer_total_orders_90d": "8",
                    "f_customer_paid_revenue_90d": "120.5",
                    "f_customer_avg_order_value_90d": "15.0625",
                    "f_customer_distinct_categories_90d": "3",
                    "f_stream_views_60m": "40",
                    "f_stream_add_to_cart_60m": "2",
                    "f_stream_checkout_started_60m": "1",
                    "f_stream_order_placed_60m": "1",
                    "f_stream_cart_to_purchase_ratio_60m": "0.5",
                    "created": "2025-03-01T07:00:00Z",
                },
            ]
        )
    bundle = VerifiedSection03(
        manifest={},
        manifest_sha256="bundle-hash-77",
        training_count=2,
        health_count=0,
        training_path=training_path,
        health_path=tmp_path / "section03_health.csv",
    )
    row_003 = {
        "id": "CUS-003",
        "manifest_sha256": "bundle-hash-77",
        "event_timestamp": datetime(2025, 3, 2, 10, 0, tzinfo=UTC),
        "created": datetime(2025, 3, 1, 9, 0, tzinfo=UTC),
        "observed_at": datetime(2025, 3, 2, 10, 0, tzinfo=UTC),
        "f_customer_total_orders_90d": 6,
        "f_customer_distinct_categories_90d": 4,
        "f_stream_views_60m": 50,
        "f_stream_add_to_cart_60m": 5,
        "f_stream_checkout_started_60m": 3,
        "f_stream_order_placed_60m": 2,
        "f_customer_paid_revenue_90d": 199.95,
        "f_customer_avg_order_value_90d": 33.325,
        "f_stream_cart_to_purchase_ratio_60m": 0.4,
    }
    row_001 = {
        "id": "CUS-001",
        "manifest_sha256": "bundle-hash-77",
        "event_timestamp": datetime(2025, 3, 2, 8, 0, tzinfo=UTC),
        "created": datetime(2025, 3, 1, 7, 0, tzinfo=UTC),
        "observed_at": datetime(2025, 3, 2, 8, 0, tzinfo=UTC),
        "f_customer_total_orders_90d": 8,
        "f_customer_distinct_categories_90d": 3,
        "f_stream_views_60m": 40,
        "f_stream_add_to_cart_60m": 2,
        "f_stream_checkout_started_60m": 1,
        "f_stream_order_placed_60m": 1,
        "f_customer_paid_revenue_90d": 120.5,
        "f_customer_avg_order_value_90d": 15.0625,
        "f_stream_cart_to_purchase_ratio_60m": 0.5,
    }
    insert_rows = [
        (
            "CUS-003",
            "bundle-hash-77",
            datetime(2025, 3, 2, 10, 0, tzinfo=UTC),
            datetime(2025, 3, 1, 9, 0, tzinfo=UTC),
            datetime(2025, 3, 2, 10, 0, tzinfo=UTC),
            6,
            4,
            50,
            5,
            3,
            2,
            199.95,
            33.325,
            0.4,
        ),
        (
            "CUS-001",
            "bundle-hash-77",
            datetime(2025, 3, 2, 8, 0, tzinfo=UTC),
            datetime(2025, 3, 1, 7, 0, tzinfo=UTC),
            datetime(2025, 3, 2, 8, 0, tzinfo=UTC),
            8,
            3,
            40,
            2,
            1,
            1,
            120.5,
            15.0625,
            0.5,
        ),
    ]
    vector1 = [1.0] + [0.0] * 383
    vector2 = [0.0, 1.0] + [0.0] * 382
    chunks = [
        {
            "index_version": "rag-publish-5",
            "chunk_id": "chunk-001",
            "document_id": "customer-order-frequency",
            "category": "metric_definition",
            "version": "1.0.0",
            "effective_from": datetime(2025, 1, 1, tzinfo=UTC),
            "effective_to": datetime(2025, 7, 1, tzinfo=UTC),
            "source_path": "data/knowledge/operations/customer-order-frequency.md",
            "content": "Placed orders count in the seven-day window.",
            "content_sha256": "a" * 64,
            "embedding": vector1,
            "observed_at": datetime(2025, 2, 1, tzinfo=UTC),
            "extra_column": "ignored",
        },
        {
            "index_version": "rag-publish-5",
            "chunk_id": "chunk-002",
            "document_id": "customer-order-frequency-runbook",
            "category": "runbook",
            "version": "2.1.0",
            "effective_from": datetime(2025, 2, 1, tzinfo=UTC),
            "effective_to": None,
            "source_path": "data/knowledge/operations/customer-order-frequency-runbook.md",
            "content": "Consult the runbook when the metric changes.",
            "content_sha256": "c" * 64,
            "embedding": vector2,
            "observed_at": datetime(2025, 2, 2, tzinfo=UTC),
        },
    ]
    expected_online = [
        {
            "index_version": "rag-publish-5",
            "chunk_id": "chunk-001",
            "document_id": "customer-order-frequency",
            "category": "metric_definition",
            "version": "1.0.0",
            "effective_from": "2025-01-01T00:00:00+00:00",
            "effective_to": "2025-07-01T00:00:00+00:00",
            "source_path": "data/knowledge/operations/customer-order-frequency.md",
            "content": "Placed orders count in the seven-day window.",
            "content_sha256": "a" * 64,
            "embedding": vector1,
            "observed_at": datetime(2025, 2, 1, tzinfo=UTC),
        },
        {
            "index_version": "rag-publish-5",
            "chunk_id": "chunk-002",
            "document_id": "customer-order-frequency-runbook",
            "category": "runbook",
            "version": "2.1.0",
            "effective_from": "2025-02-01T00:00:00+00:00",
            "effective_to": None,
            "source_path": "data/knowledge/operations/customer-order-frequency-runbook.md",
            "content": "Consult the runbook when the metric changes.",
            "content_sha256": "c" * 64,
            "embedding": vector2,
            "observed_at": datetime(2025, 2, 2, tzinfo=UTC),
        },
    ]
    return SimpleNamespace(
        bundle=bundle,
        chunks=chunks,
        stored_sorted=[row_001, row_003],
        insert_rows=insert_rows,
        expected_online=expected_online,
        candidate_sql=CANDIDATE_ROWS_SQL,
        lock_sql="SELECT pg_advisory_xact_lock(hashtextextended('edai2-rag-customer', 0))",
        existing_sql="SELECT DISTINCT manifest_sha256 FROM edai2_rag_customer_snapshot",
        insert_sql=(
            "INSERT INTO edai2_rag_customer_snapshot "
            "(id, manifest_sha256, event_timestamp, created, observed_at, "
            "f_customer_total_orders_90d, f_customer_distinct_categories_90d, "
            "f_stream_views_60m, f_stream_add_to_cart_60m, f_stream_checkout_started_60m, "
            "f_stream_order_placed_60m, f_customer_paid_revenue_90d, "
            "f_customer_avg_order_value_90d, f_stream_cart_to_purchase_ratio_60m) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        select_sql=(
            "SELECT id, manifest_sha256, event_timestamp, created, observed_at, "
            "f_customer_total_orders_90d, f_customer_distinct_categories_90d, "
            "f_stream_views_60m, f_stream_add_to_cart_60m, f_stream_checkout_started_60m, "
            "f_stream_order_placed_60m, f_customer_paid_revenue_90d, "
            "f_customer_avg_order_value_90d, f_stream_cart_to_purchase_ratio_60m "
            "FROM edai2_rag_customer_snapshot ORDER BY id"
        ),
    )


def test_verified_bundle_uses_loader_and_accepts_matching_or_absent_hash(monkeypatch):
    calls = []
    verified = SimpleNamespace(manifest_sha256="a" * 64)

    class Loader:
        def __init__(self, path):
            calls.append(("init", path))

        def verify_only(self):
            calls.append(("verify",))
            return verified

    monkeypatch.setattr(operations_rag, "Section03Loader", Loader)
    path = Path("section03") / "manifest.json"
    assert operations_rag.verified_bundle(path) is verified
    assert operations_rag.verified_bundle(path, "a" * 64) is verified
    assert calls == [("init", path), ("verify",), ("init", path), ("verify",)]


def test_verified_bundle_rejects_a_different_manifest_hash(monkeypatch):
    class Loader:
        def __init__(self, path):
            pass

        def verify_only(self):
            return SimpleNamespace(manifest_sha256="a" * 64)

    monkeypatch.setattr(operations_rag, "Section03Loader", Loader)
    with pytest.raises(ValueError) as caught:
        operations_rag.verified_bundle(Path("section03") / "manifest.json", "b" * 64)
    assert str(caught.value) == "Section 03 manifest hash mismatch"


def test_verified_model_hashes_snapshot_files_from_explicit_settings(tmp_path, monkeypatch):
    model, manifest, expected = _write_model_snapshot(tmp_path)
    monkeypatch.setenv("EDAI2_EMBEDDING_MODEL_PATH", str(tmp_path / "wrong-model"))
    monkeypatch.setenv("EDAI2_EMBEDDING_SHA256_MANIFEST", str(tmp_path / "wrong-manifest.json"))
    settings = {
        "EDAI2_EMBEDDING_MODEL_PATH": str(model),
        "EDAI2_EMBEDDING_SHA256_MANIFEST": str(manifest),
    }
    path, actual = operations_rag.verified_model(settings)
    assert path == model
    assert actual == expected


def test_verified_model_defaults_to_environment_settings(tmp_path, monkeypatch):
    model, manifest, expected = _write_model_snapshot(tmp_path)
    monkeypatch.setattr(
        operations_rag,
        "os",
        SimpleNamespace(
            environ={
                "EDAI2_EMBEDDING_MODEL_PATH": str(model),
                "EDAI2_EMBEDDING_SHA256_MANIFEST": str(manifest),
            }
        ),
    )
    assert operations_rag.verified_model() == (model, expected)


def test_verified_model_rejects_a_different_snapshot_revision(tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    (model / "weights.bin").write_bytes(b"weights")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "revision": "0" * 40,
                "files": {"weights.bin": hashlib.sha256(b"weights").hexdigest()},
            }
        ),
        encoding="utf-8",
    )
    settings = {
        "EDAI2_EMBEDDING_MODEL_PATH": str(model),
        "EDAI2_EMBEDDING_SHA256_MANIFEST": str(manifest),
    }
    with pytest.raises(ValueError) as caught:
        operations_rag.verified_model(settings)
    assert str(caught.value) == "Embedding snapshot revision mismatch"


def test_verified_model_rejects_recorded_file_hash_mismatch(tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    (model / "weights.bin").write_bytes(b"actual-bytes")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
                "files": {"weights.bin": "f" * 64},
            }
        ),
        encoding="utf-8",
    )
    settings = {
        "EDAI2_EMBEDDING_MODEL_PATH": str(model),
        "EDAI2_EMBEDDING_SHA256_MANIFEST": str(manifest),
    }
    with pytest.raises(ValueError) as caught:
        operations_rag.verified_model(settings)
    assert str(caught.value) == "Embedding snapshot does not match its recorded file hashes"


def test_verified_model_rejects_a_snapshot_with_no_files(tmp_path):
    model = tmp_path / "model"
    (model / "empty-directory").mkdir(parents=True)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
                "files": {},
            }
        ),
        encoding="utf-8",
    )
    settings = {
        "EDAI2_EMBEDDING_MODEL_PATH": str(model),
        "EDAI2_EMBEDDING_SHA256_MANIFEST": str(manifest),
    }
    with pytest.raises(ValueError) as caught:
        operations_rag.verified_model(settings)
    assert str(caught.value) == "Embedding snapshot does not match its recorded file hashes"


def test_embedding_config_sha256_uses_sorted_keys_and_default_json_format():
    files = {"z_model.bin": "f" * 64, "a_config.json": "0" * 64}
    expected_bytes = (
        '{"a_config.json": "' + "0" * 64 + '", "z_model.bin": "' + "f" * 64 + '"}'
    ).encode("utf-8")
    expected = hashlib.sha256(expected_bytes).hexdigest()
    assert operations_rag.embedding_config_sha256(files) == expected


def test_operations_pipeline_wires_verified_model_tokenizer_and_embedder(tmp_path, monkeypatch):
    model = tmp_path / "bge-snapshot"
    files = {"config.json": "a" * 64}
    events = []
    tokenizer = object()
    embedders = []
    pipelines = []

    def fake_verified_model():
        events.append(("verified_model",))
        return model, files

    class FakePinnedBgeEmbedder:
        def __init__(self, *, model_path):
            events.append(("embedder", model_path))
            self.model_path = model_path
            embedders.append(self)

    class FakeRagIndexPipeline:
        def __init__(self, *, tokenizer, embedder):
            events.append(("pipeline", tokenizer, embedder))
            self.tokenizer = tokenizer
            self.embedder = embedder
            pipelines.append(self)

    class FakeAutoTokenizer:
        @classmethod
        def from_pretrained(cls, model_path, *, local_files_only):
            events.append(("from_pretrained", model_path, local_files_only))
            return tokenizer

    transformers = ModuleType("transformers")
    transformers.AutoTokenizer = FakeAutoTokenizer
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    monkeypatch.setattr(operations_rag, "verified_model", fake_verified_model)
    monkeypatch.setattr(operations_rag, "PinnedBgeEmbedder", FakePinnedBgeEmbedder)
    monkeypatch.setattr(operations_rag, "RagIndexPipeline", FakeRagIndexPipeline)

    result = operations_rag.operations_pipeline()
    assert result == (pipelines[0], files)
    assert result[0].tokenizer is tokenizer
    assert result[0].embedder is embedders[0]
    assert embedders[0].model_path == model
    assert events == [
        ("verified_model",),
        ("embedder", model),
        ("from_pretrained", str(model), True),
        ("pipeline", tokenizer, embedders[0]),
    ]


def test_instant_parses_epoch_numbers_and_iso_strings():
    assert operations_rag._instant(0) == datetime(1970, 1, 1, tzinfo=UTC)
    assert operations_rag._instant(1704067200.5) == datetime(2024, 1, 1, 0, 0, 0, 500000, tzinfo=UTC)
    assert operations_rag._instant("2024-05-06T07:08:09Z") == datetime(2024, 5, 6, 7, 8, 9, tzinfo=UTC)
    assert operations_rag._instant("2024-05-06T07:08:09+00:00") == datetime(
        2024, 5, 6, 7, 8, 9, tzinfo=UTC
    )
    assert operations_rag._instant("2024-05-06T09:08:09+02:00") == datetime(
        2024, 5, 6, 9, 8, 9, tzinfo=timezone(timedelta(hours=2))
    )
    existing = datetime(2025, 2, 3, 4, 5, 6, tzinfo=UTC)
    assert operations_rag._instant(existing) is existing
    assert operations_rag._instant(None) is None


def test_instant_rejects_malformed_timestamp_strings():
    with pytest.raises(ValueError):
        operations_rag._instant("2024-05-06T07:08:09z")
    with pytest.raises(ValueError):
        operations_rag._instant("2024-05-06T07:08:09XXZXX")


def test_match_from_row_builds_complete_citation_and_match_with_end():
    row = {
        "chunk_id": "chunk-match-01",
        "index_version": "rag-index-12",
        "source_path": "data/knowledge/operations/customer-order-frequency.md",
        "document_id": "customer-order-frequency",
        "version": "2.3.0",
        "category": "metric_definition",
        "effective_from": "2025-01-02T03:04:05Z",
        "effective_to": "2025-12-31T23:59:59+00:00",
        "content_sha256": "b" * 64,
        "content": "Placed orders count in the seven-day window.",
    }
    expected = SearchMatch(
        content="Placed orders count in the seven-day window.",
        score=0.875,
        citation=KnowledgeCitation(
            chunk_id="chunk-match-01",
            index_version="rag-index-12",
            source_path="data/knowledge/operations/customer-order-frequency.md",
            document_id="customer-order-frequency",
            version="2.3.0",
            category="metric_definition",
            effective_from=datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC),
            effective_to=datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC),
            content_sha256="b" * 64,
        ),
    )
    assert operations_rag.match_from_row(row, 0.875) == expected


def test_match_from_row_keeps_none_effective_to_and_numeric_effective_from():
    row = {
        "chunk_id": "chunk-match-02",
        "index_version": "rag-index-13",
        "source_path": "data/knowledge/operations/customer-order-frequency.md",
        "document_id": "customer-order-frequency",
        "version": "1.0.0",
        "category": "metric_definition",
        "effective_from": 1704067200,
        "effective_to": None,
        "content_sha256": "c" * 64,
        "content": "Seven-day order frequency.",
    }
    expected = SearchMatch(
        content="Seven-day order frequency.",
        score=1.0,
        citation=KnowledgeCitation(
            chunk_id="chunk-match-02",
            index_version="rag-index-13",
            source_path="data/knowledge/operations/customer-order-frequency.md",
            document_id="customer-order-frequency",
            version="1.0.0",
            category="metric_definition",
            effective_from=datetime(2024, 1, 1, tzinfo=UTC),
            effective_to=None,
            content_sha256="c" * 64,
        ),
    )
    assert operations_rag.match_from_row(row, 1.0) == expected


def test_operations_store_keeps_configuration():
    connection = RecordingConnection()
    store = operations_store(connection, embedding_config="embed-cfg-1")
    assert store._dsn == "postgresql://offline"
    assert store.feast_repo == "feast-repo"
    assert store.embedding_config == "embed-cfg-1"
    default_store = operations_store(connection)
    assert default_store.embedding_config is None


@pytest.mark.asyncio
async def test_is_validated_with_embedding_config_queries_configured_candidate():
    connection = RecordingConnection([{"present": 1}])
    store = operations_store(connection, embedding_config="embed-config-7")
    assert await store.is_validated("rag-index-8") is True
    assert connection.statements == [
        (
            "SELECT 1 FROM edai2_rag_candidate_version "
            "WHERE index_version = %s AND embedding_config = %s AND validation_sha256 IS NOT NULL",
            ("rag-index-8", "embed-config-7"),
        )
    ]
    assert connection.events == ["close"]


@pytest.mark.asyncio
async def test_is_validated_with_embedding_config_returns_false_without_a_row():
    connection = RecordingConnection([])
    store = operations_store(connection, embedding_config="embed-config-7")
    assert await store.is_validated("rag-index-8") is False
    assert connection.statements == [
        (
            "SELECT 1 FROM edai2_rag_candidate_version "
            "WHERE index_version = %s AND embedding_config = %s AND validation_sha256 IS NOT NULL",
            ("rag-index-8", "embed-config-7"),
        )
    ]
    assert connection.events == ["close"]


@pytest.mark.asyncio
async def test_is_validated_without_embedding_config_uses_base_query():
    connection = RecordingConnection([{"validated": True}])
    store = operations_store(connection)
    assert await store.is_validated("rag-index-8") is True
    assert connection.statements == [(BASE_VALIDATED_SQL, ("rag-index-8",))]
    assert connection.events == ["close"]


@pytest.mark.asyncio
async def test_is_validated_without_embedding_config_returns_false_when_unvalidated():
    connection = RecordingConnection([{"validated": False}])
    store = operations_store(connection)
    assert await store.is_validated("rag-index-8") is False
    assert connection.statements == [(BASE_VALIDATED_SQL, ("rag-index-8",))]
    assert connection.events == ["close"]


def test_from_environment_reads_exact_environment_keys(monkeypatch):
    monkeypatch.setattr(
        operations_rag,
        "os",
        SimpleNamespace(
            environ={
                "EDAI2_POSTGRES_DSN": "postgresql://env-host:5432/edai2",
                "EDAI2_FEAST_REPO": "feast-repo-env",
            }
        ),
    )
    store = operations_rag.OperationsStore.from_environment()
    assert store._dsn == "postgresql://env-host:5432/edai2"
    assert store.feast_repo == "feast-repo-env"
    assert store.embedding_config is None


@pytest.mark.asyncio
async def test_lookup_customer_validates_snapshot_and_passes_manifest(monkeypatch):
    customer_id = "CUS-BDG-00000004"
    manifest = "d" * 64
    row = _customer_row(customer_id, manifest)
    log = install_feast(monkeypatch, customers={customer_id: row})
    store = operations_store(RecordingConnection())
    result = await store.lookup_customer(customer_id, manifest)
    expected = CustomerSnapshot(
        id=customer_id,
        event_timestamp=datetime(2025, 2, 1, 10, 0, tzinfo=UTC),
        f_customer_total_orders_90d=5,
        f_customer_paid_revenue_90d=120.5,
        f_customer_avg_order_value_90d=24.1,
        f_customer_distinct_categories_90d=3,
        f_stream_views_60m=12,
        f_stream_add_to_cart_60m=4,
        f_stream_checkout_started_60m=2,
        f_stream_order_placed_60m=1,
        f_stream_cart_to_purchase_ratio_60m=0.5,
        created=datetime(2025, 2, 1, 10, 0, tzinfo=UTC),
        manifest_sha256=manifest,
    )
    assert result == expected
    assert log.calls == [("customer", "feast-repo", customer_id, manifest)]


@pytest.mark.asyncio
async def test_lookup_customer_returns_none_for_unknown_customer(monkeypatch):
    log = install_feast(monkeypatch, customers={})
    store = operations_store(RecordingConnection())
    assert await store.lookup_customer("CUS-MISSING-1", "e" * 64) is None
    assert log.calls == [("customer", "feast-repo", "CUS-MISSING-1", "e" * 64)]


@pytest.mark.asyncio
async def test_customer_lookup_ready_probes_the_exact_l04_contract(monkeypatch):
    log = install_feast(monkeypatch, customers={})
    store = operations_store(RecordingConnection())
    assert await store.customer_lookup_ready() is True
    assert log.calls == [("customer", "feast-repo", "l04-readiness-probe", "0" * 64)]


@pytest.mark.asyncio
async def test_chunk_lookup_ready_probes_exact_index_and_zero_hash(monkeypatch):
    log = install_feast(monkeypatch, chunks={})
    store = operations_store(RecordingConnection())
    assert await store.chunk_lookup_ready("rag-index-9") is True
    assert log.calls == [("chunks", "feast-repo", "rag-index-9", ["0" * 64])]


@pytest.mark.asyncio
async def test_candidate_rows_queries_by_index_version_with_parameters():
    connection = RecordingConnection(
        [{"index_version": "rag-7", "chunk_id": "chunk-2"}, {"index_version": "rag-7", "chunk_id": "chunk-1"}]
    )
    store = operations_store(connection)
    result = await store.candidate_rows("rag-7")
    assert result == [
        {"index_version": "rag-7", "chunk_id": "chunk-2"},
        {"index_version": "rag-7", "chunk_id": "chunk-1"},
    ]
    assert connection.statements == [(CANDIDATE_ROWS_SQL, ("rag-7",))]
    assert connection.events == ["close"]


@pytest.mark.asyncio
async def test_publish_verifies_projection_and_publishes_to_feast(
    monkeypatch, publish_case, tmp_path
):
    connection = RecordingConnection(
        publish_case.chunks,
        [{"manifest_sha256": "bundle-hash-77"}],
        publish_case.stored_sorted,
    )
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    result = await store.publish("rag-publish-5", publish_case.bundle)
    assert result == {
        "chunk_count": 2,
        "customer_count": 2,
        "manifest_sha256": "bundle-hash-77",
    }
    assert connection.statements == [
        (publish_case.candidate_sql, ("rag-publish-5",)),
        (publish_case.lock_sql, None),
        (publish_case.existing_sql, None),
        (publish_case.insert_sql, publish_case.insert_rows),
        (publish_case.select_sql, None),
    ]
    assert [
        [type(value) for value in row] for row in connection.statements[3][1]
    ] == [
        [str, str, datetime, datetime, datetime, int, int, int, int, int, int, float, float, float],
        [str, str, datetime, datetime, datetime, int, int, int, int, int, int, float, float, float],
    ]
    assert connection.events == ["close", "begin", "commit", "close"]
    assert log.calls == [
        ("publish", "feast-repo", publish_case.expected_online, publish_case.stored_sorted)
    ]


@pytest.mark.asyncio
async def test_publish_accepts_an_empty_customer_snapshot_table(monkeypatch, publish_case):
    connection = RecordingConnection(publish_case.chunks, [], publish_case.stored_sorted)
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    result = await store.publish("rag-publish-5", publish_case.bundle)
    assert result == {
        "chunk_count": 2,
        "customer_count": 2,
        "manifest_sha256": "bundle-hash-77",
    }
    assert connection.events == ["close", "begin", "commit", "close"]
    assert log.calls == [
        ("publish", "feast-repo", publish_case.expected_online, publish_case.stored_sorted)
    ]


@pytest.mark.asyncio
async def test_publish_rejects_missing_candidate_without_transaction(monkeypatch, publish_case):
    connection = RecordingConnection([])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.publish("rag-publish-5", publish_case.bundle)
    assert str(caught.value) == "Feast publication requires a stored candidate"
    assert connection.statements == [(publish_case.candidate_sql, ("rag-publish-5",))]
    assert connection.events == ["close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_publish_rejects_customer_store_from_another_bundle(monkeypatch, publish_case):
    connection = RecordingConnection(
        publish_case.chunks, [{"manifest_sha256": "other-hash-99"}]
    )
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.publish("rag-publish-5", publish_case.bundle)
    assert str(caught.value) == "The isolated customer store already uses another verified bundle"
    assert connection.statements == [
        (publish_case.candidate_sql, ("rag-publish-5",)),
        (publish_case.lock_sql, None),
        (publish_case.existing_sql, None),
    ]
    assert connection.events == ["close", "begin", "rollback", "close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_publish_rejects_stored_customer_projection_mismatch(monkeypatch, publish_case):
    reversed_rows = list(reversed(publish_case.stored_sorted))
    connection = RecordingConnection(publish_case.chunks, [], reversed_rows)
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.publish("rag-publish-5", publish_case.bundle)
    assert str(caught.value) == "Stored customer projection differs from the verified manifest"
    assert connection.statements == [
        (publish_case.candidate_sql, ("rag-publish-5",)),
        (publish_case.lock_sql, None),
        (publish_case.existing_sql, None),
        (publish_case.insert_sql, publish_case.insert_rows),
        (publish_case.select_sql, None),
    ]
    assert connection.events == ["close", "begin", "rollback", "close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_search_verified_index_runs_exact_filtered_query_and_verifies_online_chunk(
    monkeypatch, verified_row
):
    row = verified_row
    ranked = {**row, "distance": 0.25}
    loaded = {
        **row,
        "effective_from": "2025-01-01T00:00:00+00:00",
        "effective_to": "2025-12-31T00:00:00+00:00",
    }
    log = install_feast(monkeypatch, chunks={row["chunk_id"]: loaded})
    connection = RecordingConnection([ranked])
    store = operations_store(connection)
    vector = [1.0] + [0.0] * 383
    query = "[" + ",".join(["1"] + ["0"] * 383) + "]"
    effective_at = datetime(2025, 6, 1, 12, 0, tzinfo=UTC)
    matches = await store.search_verified_index(
        "rag-index-1", vector, top_k=3, category="runbook", effective_at=effective_at
    )
    assert matches == [_expected_match(0.75)]
    assert connection.statements == [
        (
            SEARCH_SQL,
            (
                query,
                "rag-index-1",
                "runbook",
                "runbook",
                effective_at,
                effective_at,
                3,
            ),
        )
    ]
    assert connection.events == ["close"]
    assert log.calls == [
        ("chunks", "feast-repo", "rag-index-1", [row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_search_verified_index_without_category_and_no_rows_returns_empty(monkeypatch):
    connection = RecordingConnection([])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    vector = [1.0] + [0.0] * 383
    query = "[" + ",".join(["1"] + ["0"] * 383) + "]"
    effective_at = datetime(2025, 6, 2, tzinfo=UTC)
    assert (
        await store.search_verified_index(
            "rag-index-none", vector, top_k=8, category=None, effective_at=effective_at
        )
        == []
    )
    assert connection.statements == [
        (
            SEARCH_SQL,
            (query, "rag-index-none", None, None, effective_at, effective_at, 8),
        )
    ]
    assert connection.events == ["close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_check_online_rows_returns_verified_match_with_distance_score(
    monkeypatch, verified_row
):
    ranked = {**verified_row, "distance": 0.125}
    loaded = {
        **verified_row,
        "effective_from": "2025-01-01T00:00:00+00:00",
        "effective_to": "2025-12-31T00:00:00+00:00",
    }
    log = install_feast(monkeypatch, chunks={verified_row["chunk_id"]: loaded})
    store = operations_store(RecordingConnection())
    matches = await store.check_online_rows("rag-online-index", [ranked])
    assert matches == [_expected_match(0.875)]
    assert log.calls == [
        ("chunks", "feast-repo", "rag-online-index", [verified_row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_check_online_rows_defaults_missing_distance_to_full_score(
    monkeypatch, verified_row
):
    log = install_feast(
        monkeypatch,
        chunks={
            verified_row["chunk_id"]: {
                **verified_row,
                "effective_from": "2025-01-01T00:00:00+00:00",
                "effective_to": "2025-12-31T00:00:00+00:00",
            }
        },
    )
    store = operations_store(RecordingConnection())
    matches = await store.check_online_rows("rag-online-index", [verified_row])
    assert matches == [_expected_match(1.0)]
    assert log.calls == [
        ("chunks", "feast-repo", "rag-online-index", [verified_row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_check_online_rows_skips_feast_for_empty_rows(monkeypatch):
    log = install_feast(monkeypatch)
    store = operations_store(RecordingConnection())
    assert await store.check_online_rows("rag-online-index", []) == []
    assert log.calls == []


@pytest.mark.asyncio
async def test_check_online_rows_rejects_malformed_online_chunk(monkeypatch, verified_row):
    ranked = {**verified_row, "distance": 0.0}
    loaded = {"chunk_id": verified_row["chunk_id"]}
    install_feast(monkeypatch, chunks={verified_row["chunk_id"]: loaded})
    store = operations_store(RecordingConnection())
    with pytest.raises(CitationIntegrityError) as caught:
        await store.check_online_rows("rag-online-index", [ranked])
    assert str(caught.value) == "invalid_feast_chunk"


@pytest.mark.asyncio
async def test_check_online_rows_rejects_missing_online_embedding(monkeypatch, verified_row):
    ranked = {**verified_row, "distance": 0.0}
    loaded = {key: value for key, value in verified_row.items() if key != "embedding"}
    install_feast(monkeypatch, chunks={verified_row["chunk_id"]: loaded})
    store = operations_store(RecordingConnection())
    with pytest.raises(CitationIntegrityError) as caught:
        await store.check_online_rows("rag-online-index", [ranked])
    assert str(caught.value) == "invalid_feast_embedding"


@pytest.mark.asyncio
async def test_check_online_rows_rejects_embedding_hash_mismatch(monkeypatch, verified_row):
    ranked = {**verified_row, "distance": 0.0}
    loaded = {**verified_row, "embedding": [0.0, 0.0, 1.0] + [0.0] * 381}
    log = install_feast(monkeypatch, chunks={verified_row["chunk_id"]: loaded})
    store = operations_store(RecordingConnection())
    with pytest.raises(CitationIntegrityError) as caught:
        await store.check_online_rows("rag-online-index", [ranked])
    assert str(caught.value) == "embedding_sha256_mismatch"
    assert log.calls == [
        ("chunks", "feast-repo", "rag-online-index", [verified_row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_check_online_rows_rejects_chunk_missing_from_feast(monkeypatch, verified_row):
    ranked = {**verified_row, "distance": 0.0}
    log = install_feast(monkeypatch, chunks={})
    store = operations_store(RecordingConnection())
    with pytest.raises(CitationIntegrityError) as caught:
        await store.check_online_rows("rag-online-index", [ranked])
    assert str(caught.value) == "citation_not_found"
    assert log.calls == [
        ("chunks", "feast-repo", "rag-online-index", [verified_row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_check_online_rows_rejects_reloaded_content_mismatch(monkeypatch, verified_row):
    ranked = {**verified_row, "distance": 0.0}
    other_content = "A different online chunk body."
    loaded = {
        **verified_row,
        "content": other_content,
        "content_sha256": hashlib.sha256(other_content.encode("utf-8")).hexdigest(),
    }
    install_feast(monkeypatch, chunks={verified_row["chunk_id"]: loaded})
    store = operations_store(RecordingConnection())
    with pytest.raises(CitationIntegrityError) as caught:
        await store.check_online_rows("rag-online-index", [ranked])
    assert str(caught.value) == "citation_reload_mismatch"


@pytest.mark.asyncio
async def test_get_verified_chunk_loads_active_validated_chunk(monkeypatch, verified_row):
    row = verified_row
    loaded = {
        **row,
        "effective_from": "2025-01-01T00:00:00+00:00",
        "effective_to": "2025-12-31T00:00:00+00:00",
    }
    connection = RecordingConnection(
        [{"index_version": "rag-index-1"}],
        [{"validated": True}],
        [row],
    )
    log = install_feast(monkeypatch, chunks={row["chunk_id"]: loaded})
    store = operations_store(connection)
    result = await store.get_verified_chunk(
        chunk_id=row["chunk_id"], content_sha256=row["content_sha256"]
    )
    assert result == _expected_match(1.0)
    assert connection.statements == [
        (ACTIVE_VERSION_SQL, None),
        (BASE_VALIDATED_SQL, ("rag-index-1",)),
        (GET_CHUNK_SQL, ("rag-index-1", row["chunk_id"], row["content_sha256"])),
    ]
    assert connection.events == ["close", "close", "close"]
    assert log.calls == [
        ("chunks", "feast-repo", "rag-index-1", [row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_get_verified_chunk_returns_none_when_no_active_version(monkeypatch):
    connection = RecordingConnection([])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    assert (
        await store.get_verified_chunk(chunk_id="chunk-x", content_sha256="a" * 64) is None
    )
    assert connection.statements == [(ACTIVE_VERSION_SQL, None)]
    assert connection.events == ["close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_get_verified_chunk_returns_none_for_unvalidated_version(monkeypatch):
    connection = RecordingConnection([{"index_version": "rag-index-1"}], [])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    assert (
        await store.get_verified_chunk(chunk_id="chunk-x", content_sha256="a" * 64) is None
    )
    assert connection.statements == [
        (ACTIVE_VERSION_SQL, None),
        (BASE_VALIDATED_SQL, ("rag-index-1",)),
    ]
    assert connection.events == ["close", "close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_get_verified_chunk_returns_none_when_no_candidate_row(monkeypatch):
    connection = RecordingConnection([{"index_version": "rag-index-1"}], [{"validated": True}], [])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    assert (
        await store.get_verified_chunk(chunk_id="chunk-x", content_sha256="a" * 64) is None
    )
    assert connection.statements == [
        (ACTIVE_VERSION_SQL, None),
        (BASE_VALIDATED_SQL, ("rag-index-1",)),
        (GET_CHUNK_SQL, ("rag-index-1", "chunk-x", "a" * 64)),
    ]
    assert connection.events == ["close", "close", "close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_lookup_chunk_reads_joined_active_chunk_and_verifies_online(
    monkeypatch, verified_row
):
    row = verified_row
    loaded = {
        **row,
        "effective_from": "2025-01-01T00:00:00+00:00",
        "effective_to": "2025-12-31T00:00:00+00:00",
    }
    connection = RecordingConnection([row])
    log = install_feast(monkeypatch, chunks={row["chunk_id"]: loaded})
    store = operations_store(connection)
    result = await store.lookup_chunk("rag-index-1", row["chunk_id"])
    assert result == _expected_match(1.0)
    assert connection.statements == [
        (LOOKUP_CHUNK_SQL, ("rag-index-1", row["chunk_id"]))
    ]
    assert connection.events == ["close"]
    assert log.calls == [
        ("chunks", "feast-repo", "rag-index-1", [row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_lookup_chunk_returns_none_when_no_row(monkeypatch):
    connection = RecordingConnection([])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    assert await store.lookup_chunk("rag-chunk-9", "chunk-missing") is None
    assert connection.statements == [
        (LOOKUP_CHUNK_SQL, ("rag-chunk-9", "chunk-missing"))
    ]
    assert connection.events == ["close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_validate_release_checks_hashes_and_online_rows(
    monkeypatch, verified_row, release_report
):
    row = verified_row
    loaded = {
        **row,
        "effective_from": "2025-01-01T00:00:00+00:00",
        "effective_to": "2025-12-31T00:00:00+00:00",
    }
    connection = RecordingConnection([row])
    log = install_feast(monkeypatch, chunks={row["chunk_id"]: loaded})
    store = operations_store(connection)
    result = await store.validate_release(release_report)
    assert result == [_expected_match(1.0)]
    assert connection.statements == [
        (CANDIDATE_ROWS_SQL, ("rag-index-1",))
    ]
    assert connection.events == ["close"]
    assert log.calls == [
        ("chunks", "feast-repo", "rag-index-1", [row["chunk_id"]])
    ]


@pytest.mark.asyncio
async def test_validate_release_rejects_content_hash_mismatch(
    monkeypatch, verified_row, release_report
):
    row = verified_row
    report = release_report.model_copy(
        update={"chunk_content_sha256": {row["chunk_id"]: "f" * 64}}
    )
    connection = RecordingConnection([row])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.validate_release(report)
    assert str(caught.value) == "Candidate rows do not match the build report"
    assert connection.statements == [(CANDIDATE_ROWS_SQL, ("rag-index-1",))]
    assert connection.events == ["close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_validate_release_rejects_vector_hash_mismatch(
    monkeypatch, verified_row, release_report
):
    row = verified_row
    report = release_report.model_copy(
        update={"embedding_sha256": {row["chunk_id"]: "f" * 64}}
    )
    connection = RecordingConnection([row])
    log = install_feast(monkeypatch)
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.validate_release(report)
    assert str(caught.value) == "Candidate rows do not match the build report"
    assert connection.statements == [(CANDIDATE_ROWS_SQL, ("rag-index-1",))]
    assert connection.events == ["close"]
    assert log.calls == []


@pytest.mark.asyncio
async def test_cases_compares_expected_documents_and_reports_abstention(monkeypatch):
    query1 = "What counts as customer order frequency, and which runbook should I consult when it changes?"
    query2 = "Which placed orders count in the seven-day window?"
    query3 = "Which runbook should I consult when order frequency changes?"
    vector1 = [1.0] + [0.0] * 383
    vector2 = [0.0, 1.0] + [0.0] * 382
    vector3 = [0.0, 0.0, 1.0] + [0.0] * 381
    effective_at = datetime(2025, 6, 1, 12, 0, tzinfo=UTC)
    match_a = SearchMatch(
        content="Placed orders count in the seven-day window.",
        score=0.75,
        citation=KnowledgeCitation(
            chunk_id="chunk-case-1a",
            index_version="rag-cases-3",
            source_path="data/knowledge/operations/customer-order-frequency.md",
            document_id="customer-order-frequency",
            version="1.0.0",
            category="metric_definition",
            effective_from=datetime(2025, 1, 1, tzinfo=UTC),
            effective_to=None,
            content_sha256="a" * 64,
        ),
    )
    match_b = SearchMatch(
        content="Consult the runbook when order frequency changes.",
        score=0.875,
        citation=KnowledgeCitation(
            chunk_id="chunk-case-1b",
            index_version="rag-cases-3",
            source_path="data/knowledge/operations/customer-order-frequency-runbook.md",
            document_id="customer-order-frequency-runbook",
            version="2.0.0",
            category="runbook",
            effective_from=datetime(2025, 1, 1, 12, 0, tzinfo=UTC),
            effective_to=datetime(2026, 1, 1, tzinfo=UTC),
            content_sha256="b" * 64,
        ),
    )
    match_c = SearchMatch(
        content="Which placed orders count in the seven-day window?",
        score=0.5,
        citation=KnowledgeCitation(
            chunk_id="chunk-case-2",
            index_version="rag-cases-3",
            source_path="data/knowledge/operations/customer-order-frequency.md",
            document_id="customer-order-frequency",
            version="1.0.0",
            category="metric_definition",
            effective_from=datetime(2025, 2, 1, tzinfo=UTC),
            effective_to=None,
            content_sha256="c" * 64,
        ),
    )
    embedding_calls = []
    vectors = {query1: vector1, query2: vector2, query3: vector3}

    class Embedder:
        async def embed_query(self, query):
            embedding_calls.append(query)
            return vectors[query]

    search_calls = []
    result_batches = [[match_a, match_b], [match_c], []]

    async def fake_search(index_version, vector, *, top_k, category, effective_at):
        search_calls.append((index_version, vector, top_k, category, effective_at))
        return result_batches.pop(0)

    store = operations_store(RecordingConnection())
    monkeypatch.setattr(store, "search_verified_index", fake_search)
    comparisons = await store.cases("rag-cases-3", Embedder(), effective_at)
    assert comparisons == [
        {
            "request": {
                "query": query1,
                "top_k": 4,
                "category": None,
                "effective_at": "2025-06-01T12:00:00Z",
            },
            "expected": ["customer-order-frequency", "customer-order-frequency-runbook"],
            "passed": True,
            "abstained": False,
            "reason": None,
            "matches": [
                {
                    "content": "Placed orders count in the seven-day window.",
                    "score": 0.75,
                    "citation": {
                        "kind": "knowledge",
                        "chunk_id": "chunk-case-1a",
                        "index_version": "rag-cases-3",
                        "source_path": "data/knowledge/operations/customer-order-frequency.md",
                        "document_id": "customer-order-frequency",
                        "version": "1.0.0",
                        "category": "metric_definition",
                        "effective_from": "2025-01-01T00:00:00Z",
                        "effective_to": None,
                        "content_sha256": "a" * 64,
                    },
                },
                {
                    "content": "Consult the runbook when order frequency changes.",
                    "score": 0.875,
                    "citation": {
                        "kind": "knowledge",
                        "chunk_id": "chunk-case-1b",
                        "index_version": "rag-cases-3",
                        "source_path": "data/knowledge/operations/customer-order-frequency-runbook.md",
                        "document_id": "customer-order-frequency-runbook",
                        "version": "2.0.0",
                        "category": "runbook",
                        "effective_from": "2025-01-01T12:00:00Z",
                        "effective_to": "2026-01-01T00:00:00Z",
                        "content_sha256": "b" * 64,
                    },
                },
            ],
        },
        {
            "request": {
                "query": query2,
                "top_k": 4,
                "category": "metric_definition",
                "effective_at": "2025-06-01T12:00:00Z",
            },
            "expected": ["customer-order-frequency"],
            "passed": True,
            "abstained": False,
            "reason": None,
            "matches": [
                {
                    "content": "Which placed orders count in the seven-day window?",
                    "score": 0.5,
                    "citation": {
                        "kind": "knowledge",
                        "chunk_id": "chunk-case-2",
                        "index_version": "rag-cases-3",
                        "source_path": "data/knowledge/operations/customer-order-frequency.md",
                        "document_id": "customer-order-frequency",
                        "version": "1.0.0",
                        "category": "metric_definition",
                        "effective_from": "2025-02-01T00:00:00Z",
                        "effective_to": None,
                        "content_sha256": "c" * 64,
                    },
                }
            ],
        },
        {
            "request": {
                "query": query3,
                "top_k": 4,
                "category": "runbook",
                "effective_at": "2025-06-01T12:00:00Z",
            },
            "expected": ["customer-order-frequency-runbook"],
            "passed": False,
            "abstained": True,
            "reason": "no_matching_knowledge",
            "matches": [],
        },
    ]
    assert embedding_calls == [query1, query2, query3]
    assert search_calls == [
        ("rag-cases-3", vector1, 4, None, effective_at),
        ("rag-cases-3", vector2, 4, "metric_definition", effective_at),
        ("rag-cases-3", vector3, 4, "runbook", effective_at),
    ]


@pytest.mark.asyncio
async def test_customer_examples_reads_known_and_unknown_customers(monkeypatch, tmp_path):
    manifest = "c" * 64
    bundle = VerifiedSection03(
        manifest={},
        manifest_sha256=manifest,
        training_count=1,
        health_count=0,
        training_path=tmp_path / "training.csv",
        health_path=tmp_path / "health.csv",
    )
    known_row = {
        "id": "CUS-BDG-00000004",
        "manifest_sha256": manifest,
        "f_customer_total_orders_90d": 7,
    }
    log = install_feast(monkeypatch, customers={"CUS-BDG-00000004": known_row})
    store = operations_store(RecordingConnection())
    result = await store.customer_examples(bundle)
    assert result == {"known": known_row, "unknown": None}
    assert log.calls == [
        ("customer", "feast-repo", "CUS-BDG-00000004", manifest),
        ("customer", "feast-repo", "CUS-L02-UNKNOWN", manifest),
    ]


@pytest.mark.asyncio
async def test_record_governance_upserts_and_marks_version_validated():
    connection = RecordingConnection([{"run_id": "run-101"}])
    store = operations_store(connection)
    result = await store.record_governance("run-101", "rag-index-42", "e" * 64)
    assert result is None
    assert connection.statements == [
        (GOVERNANCE_INSERT_SQL, ("run-101", "rag-index-42", "e" * 64)),
        (GOVERNANCE_UPDATE_SQL, ("e" * 64, "rag-index-42")),
    ]
    assert connection.events == ["begin", "commit", "close"]


@pytest.mark.asyncio
async def test_record_governance_rejects_conflicting_run_without_update():
    connection = RecordingConnection([])
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.record_governance("run-101", "rag-index-42", "e" * 64)
    assert str(caught.value) == "Governance run already names a different validation"
    assert connection.statements == [
        (GOVERNANCE_INSERT_SQL, ("run-101", "rag-index-42", "e" * 64))
    ]
    assert connection.events == ["begin", "rollback", "close"]


@pytest.mark.asyncio
async def test_publish_active_if_current_runs_publish_when_alias_matches():
    calls = []

    def publish():
        calls.append("publish")
        return "published-ok"

    connection = RecordingConnection(
        [{"index_version": "rag-88", "activation_run_id": "run-88"}]
    )
    store = operations_store(connection)
    result = await store.publish_active_if_current("rag-88", "run-88", publish)
    assert result == "published-ok"
    assert calls == ["publish"]
    assert connection.statements == [(ACTIVE_IF_CURRENT_SQL, None)]
    assert connection.events == ["begin", "commit", "close"]


@pytest.mark.asyncio
async def test_publish_active_if_current_rejects_superseded_alias_without_publishing():
    calls = []

    def publish():
        calls.append("publish")

    connection = RecordingConnection(
        [{"index_version": "rag-88", "activation_run_id": "run-other"}]
    )
    store = operations_store(connection)
    with pytest.raises(StaleActiveAliasError) as caught:
        await store.publish_active_if_current("rag-88", "run-88", publish)
    assert str(caught.value) == "The catalog retry names a superseded index"
    assert calls == []
    assert connection.statements == [(ACTIVE_IF_CURRENT_SQL, None)]
    assert connection.events == ["begin", "rollback", "close"]


@pytest.mark.asyncio
async def test_activate_checks_governance_and_completeness_then_switches_alias():
    connection = RecordingConnection(
        [{"index_version": "rag-prev", "activation_run_id": "run-prev"}],
        [],
        [{"complete": True}],
        [{"present": 1}],
    )
    store = operations_store(connection)
    result = await store.activate("run-new", "rag-new", "rag-prev")
    assert result is None
    assert connection.statements == [
        (ACTIVE_FOR_UPDATE_SQL, None),
        (COMPLETED_SQL, ("run-new",)),
        (ELIGIBLE_SQL, ("rag-new",)),
        (GOVERNED_SQL, ("run-new", "rag-new")),
        (ACTIVATION_INSERT_SQL, ("run-new", "rag-new", "rag-prev")),
        (ALIAS_UPDATE_SQL, ("rag-new", "run-new")),
    ]
    assert connection.events == ["begin", "commit", "close"]


@pytest.mark.asyncio
async def test_activate_returns_without_changes_when_completion_is_already_recorded():
    connection = RecordingConnection(
        [{"index_version": "rag-new", "activation_run_id": "run-new"}],
        [{"index_version": "rag-new", "previous_index_version": "rag-prev"}],
    )
    store = operations_store(connection)
    assert await store.activate("run-new", "rag-new", "rag-prev") is None
    assert connection.statements == [
        (ACTIVE_FOR_UPDATE_SQL, None),
        (COMPLETED_SQL, ("run-new",)),
    ]
    assert connection.events == ["begin", "commit", "close"]


@pytest.mark.asyncio
async def test_activate_rejects_completed_run_whose_active_alias_differs():
    connection = RecordingConnection(
        [{"index_version": "rag-other", "activation_run_id": "run-new"}],
        [{"index_version": "rag-new", "previous_index_version": "rag-prev"}],
    )
    store = operations_store(connection)
    with pytest.raises(StaleActiveAliasError) as caught:
        await store.activate("run-new", "rag-new", "rag-prev")
    assert str(caught.value) == "Active index expected 'rag-prev'; observed 'rag-other'"
    assert connection.statements == [
        (ACTIVE_FOR_UPDATE_SQL, None),
        (COMPLETED_SQL, ("run-new",)),
    ]
    assert connection.events == ["begin", "rollback", "close"]


@pytest.mark.asyncio
async def test_activate_rejects_superseded_expected_alias():
    connection = RecordingConnection(
        [{"index_version": "rag-observed", "activation_run_id": "run-old"}],
        [],
    )
    store = operations_store(connection)
    with pytest.raises(StaleActiveAliasError) as caught:
        await store.activate("run-new", "rag-new", "rag-expected")
    assert str(caught.value) == "Active index expected 'rag-expected'; observed 'rag-observed'"
    assert connection.statements == [
        (ACTIVE_FOR_UPDATE_SQL, None),
        (COMPLETED_SQL, ("run-new",)),
    ]
    assert connection.events == ["begin", "rollback", "close"]


@pytest.mark.asyncio
async def test_activate_rejects_missing_governance_even_when_documents_complete():
    connection = RecordingConnection(
        [{"index_version": "rag-prev", "activation_run_id": "run-prev"}],
        [],
        [{"complete": True}],
        [],
    )
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.activate("run-new", "rag-new", "rag-prev")
    assert str(caught.value) == "Activation requires verified governance and three eligible documents"
    assert connection.statements == [
        (ACTIVE_FOR_UPDATE_SQL, None),
        (COMPLETED_SQL, ("run-new",)),
        (ELIGIBLE_SQL, ("rag-new",)),
        (GOVERNED_SQL, ("run-new", "rag-new")),
    ]
    assert connection.events == ["begin", "rollback", "close"]


@pytest.mark.asyncio
async def test_activate_rejects_governance_when_documents_are_incomplete():
    connection = RecordingConnection(
        [{"index_version": "rag-prev", "activation_run_id": "run-prev"}],
        [],
        [{"complete": False}],
        [{"present": 1}],
    )
    store = operations_store(connection)
    with pytest.raises(CandidateIndexError) as caught:
        await store.activate("run-new", "rag-new", "rag-prev")
    assert str(caught.value) == "Activation requires verified governance and three eligible documents"
    assert connection.statements == [
        (ACTIVE_FOR_UPDATE_SQL, None),
        (COMPLETED_SQL, ("run-new",)),
        (ELIGIBLE_SQL, ("rag-new",)),
        (GOVERNED_SQL, ("run-new", "rag-new")),
    ]
    assert connection.events == ["begin", "rollback", "close"]


@pytest.mark.asyncio
async def test_connection_translates_psycopg_errors():
    import psycopg

    for error_type in (psycopg.OperationalError, psycopg.ProgrammingError):
        class FailingConnection:
            def __init__(self, kind):
                self.kind = kind
                self.events = []

            async def execute(self, sql, parameters=None):
                self.events.append((flat(sql), parameters))
                raise self.kind("database unavailable")

            async def close(self):
                self.events.append("close")

        connection = FailingConnection(error_type)
        store = operations_store(connection)
        with pytest.raises(ConnectionError) as caught:
            await store.candidate_rows("rag-db-down")
        assert str(caught.value) == "The RAG PostgreSQL store is unavailable"
        assert isinstance(caught.value.__cause__, error_type)
        assert connection.events == [
            (CANDIDATE_ROWS_SQL, ("rag-db-down",)),
            "close",
        ]
