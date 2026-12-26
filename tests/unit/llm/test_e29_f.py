"""Offline tests with fakes for the LLM retrieval, drift, indexing, and MCP contracts."""

from __future__ import annotations

import hashlib
import struct
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from pydantic import ValidationError

from e29_fakes import RecordingConnection, flat
from vina_bim_shop.llm import drift as drift_module
from vina_bim_shop.llm import indexing as indexing_module
from vina_bim_shop.llm import retrieval as retrieval_module
from vina_bim_shop.llm import routing as routing_module
from vina_bim_shop.llm import section03_ingestion as section03_module
from vina_bim_shop.llm.adapters import feast_postgres as feast_postgres_module
from vina_bim_shop.llm.contracts import (
    CustomerSnapshot,
    DriftDetectRequest,
    DriftDetectResponse,
    DriftEvidenceCitation,
    FeatureHealthPoint,
    IndexBuildReport,
    KnowledgeCategory,
    KnowledgeChunk,
    KnowledgeCitation,
    KnowledgeDocumentVersion,
    SearchMatch,
    SearchRequest,
    SearchResponse,
    Section03FeatureRow,
    TimeWindow,
)
from vina_bim_shop.llm.mcp import private_transport
from vina_bim_shop.llm.mcp import drift as drift_mcp
from vina_bim_shop.llm.mcp import retrieval as retrieval_mcp


UTC = timezone.utc
BASELINE_DATE = date(2026, 4, 10)
BGE_MODEL = "BAAI/bge-small-en-v1.5"
BGE_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
OPERATIONS_NAMES = (
    "customer-order-frequency-contract.md",
    "customer-order-frequency-runbook.md",
    "customer-order-frequency.md",
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _vector_sha(vector: list[float]) -> str:
    return hashlib.sha256(struct.pack("<384f", *vector)).hexdigest()


def _unit_vector() -> list[float]:
    return [1.0] + [0.0] * 383


class _RecordingSpan:
    def __init__(self, log: list[tuple[str, object, object]]) -> None:
        self.log = log

    def set_attribute(self, key: object, value: object) -> None:
        self.log.append(("attribute", key, value))


class _RecordingSpanContext:
    def __init__(self, log: list[tuple[str, object, object]]) -> None:
        self.log = log

    def __enter__(self) -> _RecordingSpan:
        return _RecordingSpan(self.log)

    def __exit__(self, *_args: object) -> bool:
        return False


class _RecordingTracer:
    def __init__(self, log: list[tuple[str, object, object]]) -> None:
        self.log = log

    def start_as_current_span(self, name: object, *, context: object = None) -> _RecordingSpanContext:
        self.log.append(("span", name, context))
        return _RecordingSpanContext(self.log)


class _RecordingTimeout:
    def __init__(self, seconds: object, log: list[object]) -> None:
        self.seconds = seconds
        self.log = log

    async def __aenter__(self) -> "_RecordingTimeout":
        self.log.append(self.seconds)
        return self

    async def __aexit__(self, *_args: object) -> bool:
        return False


def _install_recording_timeout(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    calls: list[object] = []
    monkeypatch.setattr(
        retrieval_module.asyncio,
        "timeout",
        lambda seconds: _RecordingTimeout(seconds, calls),
    )
    return calls


# ---------------------------------------------------------------------------
# feast_postgres adapter tests
# ---------------------------------------------------------------------------


def _feast_vector() -> list[float]:
    return _unit_vector()


def _feast_chunk(
    content: str = "Returns are accepted within thirty days.",
    *,
    chunk_id: str = "b" * 64,
    source_sha256: str = "a" * 64,
    document_id: str = "returns-policy",
    category: KnowledgeCategory = KnowledgeCategory.RETURNS,
    version: str = "1.0.0",
) -> KnowledgeChunk:
    return KnowledgeChunk(
        chunk_id=chunk_id,
        source_sha256=source_sha256,
        document_id=document_id,
        category=category,
        version=version,
        effective_from=datetime(2025, 1, 1, tzinfo=UTC),
        effective_to=None,
        ordinal=0,
        token_start=0,
        token_end=3,
        content=content,
        content_sha256=_sha(content),
        tokenizer_model=BGE_MODEL,
        tokenizer_revision=BGE_REVISION,
    )


def _feast_version(
    content: str = "Returns are accepted within thirty days.",
    *,
    source_sha256: str = "a" * 64,
) -> KnowledgeDocumentVersion:
    return KnowledgeDocumentVersion(
        source_path=Path("returns.md"),
        source_sha256=source_sha256,
        document_id="returns-policy",
        category=KnowledgeCategory.RETURNS,
        version="1.0.0",
        effective_from=datetime(2025, 1, 1, tzinfo=UTC),
        effective_to=None,
        content=content,
        content_sha256=_sha(content),
    )


def _feast_report(chunk: KnowledgeChunk, **overrides: object) -> IndexBuildReport:
    values: dict[str, object] = {
        "index_version": "candidate-7",
        "candidate_label": "ci-bootstrap",
        "document_count": 8,
        "document_version_count": 9,
        "chunk_count": 1,
        "embedding_dimension": 384,
        "source_sha256": {"returns.md": "a" * 64},
        "version_content_sha256": {"returns-policy@1.0.0": "c" * 64},
        "chunk_content_sha256": {chunk.chunk_id: chunk.content_sha256},
        "embedding_sha256": {chunk.chunk_id: _vector_sha(_feast_vector())},
        "embedding_model": BGE_MODEL,
        "embedding_revision": BGE_REVISION,
        "tokenizer_model": BGE_MODEL,
        "tokenizer_revision": BGE_REVISION,
    }
    values.update(overrides)
    return IndexBuildReport(**values)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_verify_persisted_candidate_accepts_matching_rows_and_rejects_each_mismatch() -> None:
    content = "Returns are accepted within thirty days."
    chunk = _feast_chunk(content)
    vector = _feast_vector()
    row = {
        "chunk_id": chunk.chunk_id,
        "content": content,
        "content_sha256": chunk.content_sha256,
        "embedding": vector,
    }
    report = _feast_report(chunk, candidate_label="operations", document_count=3, document_version_count=3)
    connection = RecordingConnection([row])
    await feast_postgres_module._verify_persisted_candidate(connection, report)
    assert connection.statements == [
        (
            flat("""
                SELECT chunk_id, content, content_sha256, embedding
                FROM edai2_rag_candidate_feature WHERE index_version = %s
            """),
            ("candidate-7",),
        )
    ]

    bad_row_hash = RecordingConnection([{**row, "content_sha256": "f" * 64}])
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await feast_postgres_module._verify_persisted_candidate(bad_row_hash, report)
    assert str(caught.value) == "The persisted operations candidate differs from the build report"

    wrong_report_hashes = _feast_report(
        chunk,
        candidate_label="operations",
        document_count=3,
        document_version_count=3,
        chunk_content_sha256={chunk.chunk_id: "f" * 64},
    )
    wrong_hash_connection = RecordingConnection([row])
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await feast_postgres_module._verify_persisted_candidate(wrong_hash_connection, wrong_report_hashes)
    assert str(caught.value) == "The persisted operations candidate differs from the build report"

    wrong_count = _feast_report(
        chunk,
        candidate_label="operations",
        document_count=3,
        document_version_count=3,
        chunk_count=2,
    )
    wrong_count_connection = RecordingConnection([row])
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await feast_postgres_module._verify_persisted_candidate(wrong_count_connection, wrong_count)
    assert str(caught.value) == "The persisted operations candidate differs from the build report"

    wrong_vector = _feast_report(
        chunk,
        candidate_label="operations",
        document_count=3,
        document_version_count=3,
        embedding_sha256={chunk.chunk_id: "e" * 64},
    )
    wrong_vector_connection = RecordingConnection([row])
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await feast_postgres_module._verify_persisted_candidate(wrong_vector_connection, wrong_vector)
    assert str(caught.value) == "The persisted operations candidate differs from the build report"


def test_candidate_digest_matches_canonical_literal_json() -> None:
    chunk = _feast_chunk("Returns are accepted within thirty days.", chunk_id="b" * 64)
    report = IndexBuildReport(
        index_version="rag-candidate-9",
        candidate_label="operations",
        document_count=3,
        document_version_count=3,
        chunk_count=2,
        embedding_dimension=384,
        source_sha256={"b.md": "2" * 64, "a.md": "1" * 64},
        version_content_sha256={"doc-b@1.0.0": "4" * 64, "doc-a@1.0.0": "3" * 64},
        chunk_content_sha256={"b" * 64: "6" * 64, "a" * 64: "5" * 64},
        embedding_sha256={"b" * 64: "8" * 64, "a" * 64: "7" * 64},
        embedding_model=BGE_MODEL,
        embedding_revision=BGE_REVISION,
        tokenizer_model=BGE_MODEL,
        tokenizer_revision=BGE_REVISION,
    )
    assert (
        feast_postgres_module._candidate_digest(report)
        == "f5a28ae4917da161d7fc4e18c0bf1f5ba975b92c1e2f777d4b723188b569080a"
    )
    configured = report.model_copy(update={"embedding_config_sha256": "9" * 64})
    assert (
        feast_postgres_module._candidate_digest(configured)
        == "65aa7f211b2e0ceb91dc8999193a730bb4873c3ea9d35c3f0b3c49e3b453c11f"
    )
    assert chunk.content_sha256 == _sha(chunk.content)


@pytest.mark.asyncio
async def test_upsert_candidate_validates_version_count_and_exact_error_messages() -> None:
    version = _feast_version()
    chunk = _feast_chunk()
    vector = _feast_vector()
    adapter = feast_postgres_module.FeastPostgresAdapter(
        connection_factory=lambda: RecordingConnection([])
    )
    empty_index_report = _feast_report(chunk, index_version="")
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await adapter.upsert_candidate(
            index_version="",
            versions=[version],
            chunks=[chunk],
            vectors=[vector],
            report=empty_index_report,
        )
    assert str(caught.value) == "candidate report and requested index version differ"

    differing_report = _feast_report(chunk, index_version="candidate-other")
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await adapter.upsert_candidate(
            index_version="candidate-requested",
            versions=[version],
            chunks=[chunk],
            vectors=[vector],
            report=differing_report,
        )
    assert str(caught.value) == "candidate report and requested index version differ"

    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await adapter.upsert_candidate(
            index_version="candidate-7",
            versions=[version],
            chunks=[chunk],
            vectors=[vector, vector],
            report=_feast_report(chunk),
        )
    assert str(caught.value) == "embedding count does not match candidate chunks"


@pytest.mark.asyncio
async def test_upsert_candidate_operations_takes_exact_advisory_lock_and_stages_rows() -> None:
    content = "Returns are accepted within thirty days."
    version = _feast_version(content)
    chunk = _feast_chunk(content)
    vector = _feast_vector()
    report = _feast_report(
        chunk,
        index_version="candidate-7",
        candidate_label="operations",
        document_count=3,
        document_version_count=3,
        embedding_sha256={chunk.chunk_id: _vector_sha(vector)},
    )
    persisted_row = {
        "chunk_id": chunk.chunk_id,
        "content": content,
        "content_sha256": chunk.content_sha256,
        "embedding": vector,
    }
    connection = RecordingConnection([], [], [persisted_row])
    adapter = feast_postgres_module.FeastPostgresAdapter(connection_factory=lambda: connection)

    await adapter.upsert_candidate(
        index_version="candidate-7",
        versions=[version],
        chunks=[chunk],
        vectors=[vector],
        report=report,
    )

    assert connection.statements[0] == (
        "SELECT pg_advisory_xact_lock(hashtextextended('edai2-rag-build', 0))",
        None,
    )
    assert connection.events == ["begin", "commit", "close"]


@pytest.mark.asyncio
async def test_upsert_candidate_rejects_duplicates_with_exact_messages() -> None:
    version = _feast_version()
    chunk = _feast_chunk()
    vector = _feast_vector()
    duplicate_candidate = RecordingConnection([{"candidate_sha256": "0" * 64}])
    adapter = feast_postgres_module.FeastPostgresAdapter(
        connection_factory=lambda: duplicate_candidate
    )
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await adapter.upsert_candidate(
            index_version="candidate-7",
            versions=[version],
            chunks=[chunk],
            vectors=[vector],
            report=_feast_report(chunk),
        )
    assert str(caught.value) == "duplicate candidate version has different content"

    duplicate_document = RecordingConnection(
        [],
        [{"source_sha256": "f" * 64, "content_sha256": version.content_sha256}],
    )
    adapter = feast_postgres_module.FeastPostgresAdapter(
        connection_factory=lambda: duplicate_document
    )
    with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
        await adapter.upsert_candidate(
            index_version="candidate-7",
            versions=[version],
            chunks=[chunk],
            vectors=[vector],
            report=_feast_report(chunk),
        )
    assert str(caught.value) == "duplicate document version has different immutable content"


@pytest.mark.asyncio
async def test_candidate_complete_uses_exact_query_and_parameter() -> None:
    connection = RecordingConnection([{"complete": True}])
    adapter = feast_postgres_module.FeastPostgresAdapter(connection_factory=lambda: connection)
    assert await adapter.candidate_complete("candidate-7") is True
    assert connection.statements == [
        (
            flat("""
                SELECT
                    COUNT(member.chunk_id) = candidate.chunk_count
                    AND COUNT(embedding.chunk_id) = candidate.chunk_count
                    AND COALESCE(
                        BOOL_AND(vector_dims(embedding.embedding) = 384),
                        FALSE
                    ) AS complete
                FROM edai2_rag_candidate_version candidate
                LEFT JOIN edai2_rag_candidate_chunk member
                  ON member.index_version = candidate.index_version
                LEFT JOIN edai2_rag_embedding embedding
                  ON embedding.chunk_id = member.chunk_id
                 AND embedding.embedding_config = candidate.embedding_config
                WHERE candidate.index_version = %s
                GROUP BY candidate.index_version, candidate.chunk_count
            """),
            ("candidate-7",),
        )
    ]


@pytest.mark.asyncio
async def test_compare_and_swap_active_uses_exact_update_and_error_text() -> None:
    ok_connection = RecordingConnection([{"index_version": "candidate-2"}])
    adapter = feast_postgres_module.FeastPostgresAdapter(connection_factory=lambda: ok_connection)
    assert await adapter.compare_and_swap_active("candidate-0", "candidate-1") == "candidate-2"
    assert ok_connection.statements == [
        (
            flat("""
                UPDATE edai2_rag_active_alias
                SET index_version = %s, activation_run_id = NULL, updated_at = CURRENT_TIMESTAMP
                WHERE alias_name = 'active'
                  AND index_version IS NOT DISTINCT FROM %s
                RETURNING index_version
            """),
            ("candidate-1", "candidate-0"),
        )
    ]
    assert ok_connection.events == ["begin", "commit", "close"]

    stale_connection = RecordingConnection([])
    adapter = feast_postgres_module.FeastPostgresAdapter(
        connection_factory=lambda: stale_connection
    )
    with pytest.raises(feast_postgres_module.StaleActiveAliasError) as caught:
        await adapter.compare_and_swap_active("candidate-0", "candidate-1")
    assert str(caught.value) == "active alias no longer matches the expected version"


@pytest.mark.asyncio
async def test_search_exact_top_k_boundaries_and_exact_error_text() -> None:
    adapter = feast_postgres_module.FeastPostgresAdapter(
        connection_factory=lambda: RecordingConnection([])
    )
    vector = _feast_vector()
    effective_at = datetime(2026, 4, 15, tzinfo=UTC)
    for top_k in (0, 9):
        with pytest.raises(feast_postgres_module.CandidateIndexError) as caught:
            await adapter.search_documents(
                vector, top_k=top_k, category="returns", effective_at=effective_at
            )
        assert str(caught.value) == "top_k must be between 1 and 8"

    accepted = feast_postgres_module.FeastPostgresAdapter(
        connection_factory=lambda: RecordingConnection([], [])
    )
    for top_k in (1, 8):
        assert (
            await accepted.search_documents(
                vector, top_k=top_k, category="returns", effective_at=effective_at
            )
            == []
        )


@pytest.mark.asyncio
async def test_search_exact_records_full_sql_parameters_trace_and_full_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chunk_id = "b" * 64
    row = {
        "chunk_id": chunk_id,
        "document_id": "returns-policy-7",
        "category": "returns",
        "version": "2.3.4",
        "effective_from": datetime(2025, 1, 1, tzinfo=UTC),
        "effective_to": datetime(2026, 1, 1, tzinfo=UTC),
        "content": "Returns are accepted within thirty days.",
        "content_sha256": "c" * 64,
        "cosine_distance": 0.25,
    }
    connection = RecordingConnection([row])
    adapter = feast_postgres_module.FeastPostgresAdapter(connection_factory=lambda: connection)
    log: list[tuple[str, object, object]] = []
    monkeypatch.setattr(feast_postgres_module, "_TRACER", _RecordingTracer(log))
    vector = [0.5, 0.25] + [0.0] * 382
    expected_vector = "[0.5,0.25," + ",".join(["0"] * 382) + "]"
    effective_at = datetime(2026, 4, 15, 12, 30, tzinfo=UTC)

    matches = await adapter.search_documents(
        vector, top_k=2, category="returns", effective_at=effective_at
    )

    assert connection.statements == [
        (
            flat("""
                SELECT chunk.chunk_id, chunk.document_id, chunk.category, chunk.version,
                       chunk.effective_from, chunk.effective_to, chunk.content,
                       chunk.content_sha256,
                       embedding.embedding <=> %s::vector AS cosine_distance
                FROM edai2_rag_active_alias alias
                JOIN edai2_rag_candidate_chunk candidate
                  ON candidate.index_version = alias.index_version
                JOIN edai2_rag_chunk chunk ON chunk.chunk_id = candidate.chunk_id
                JOIN edai2_rag_candidate_version release ON release.index_version = candidate.index_version
                JOIN edai2_rag_embedding embedding ON embedding.chunk_id = chunk.chunk_id
                   AND embedding.embedding_config = release.embedding_config
                WHERE alias.alias_name = 'active'
                  AND (%s::text IS NULL OR chunk.category = %s)
                  AND chunk.effective_from <= %s
                  AND (chunk.effective_to IS NULL OR %s < chunk.effective_to)
                ORDER BY embedding.embedding <=> %s::vector, chunk.chunk_id
                LIMIT %s
            """),
            (
                expected_vector,
                "returns",
                "returns",
                effective_at,
                effective_at,
                expected_vector,
                2,
            ),
        )
    ]
    assert log == [
        ("span", "Feast/PostgreSQL", None),
        ("attribute", "db.system", "postgresql"),
        ("attribute", "retrieval.top_k", 2),
        ("attribute", "retrieval.row_count", 1),
    ]
    assert matches == [
        SearchMatch(
            content="Returns are accepted within thirty days.",
            score=0.75,
            citation=KnowledgeCitation(
                chunk_id=chunk_id,
                document_id="returns-policy-7",
                category=KnowledgeCategory.RETURNS,
                version="2.3.4",
                effective_from=datetime(2025, 1, 1, tzinfo=UTC),
                effective_to=datetime(2026, 1, 1, tzinfo=UTC),
                content_sha256="c" * 64,
            ),
        )
    ]


@pytest.mark.asyncio
async def test_read_published_feature_health_uses_exact_sql_parameters_and_points() -> None:
    row = {
        "monitoring_date": date(2026, 4, 10),
        "feature_name": "f_customer_order_frequency_7d",
        "window_days": 7,
        "baseline_date": date(2026, 4, 10),
        "customer_count": 12,
        "mean_value": 3.25,
        "psi_vs_baseline": 0.0,
        "drift_status": "stable",
    }
    connection = RecordingConnection([row])
    adapter = feast_postgres_module.FeastPostgresAdapter(connection_factory=lambda: connection)
    comparison = TimeWindow(
        start=datetime(2026, 4, 11, tzinfo=UTC),
        end=datetime(2026, 4, 13, tzinfo=UTC),
    )

    points = await adapter.read_published_feature_health(
        feature_name="f_customer_order_frequency_7d",
        manifest_sha256="a" * 64,
        baseline_date=date(2026, 4, 10),
        comparison=comparison,
    )

    assert connection.statements == [
        (
            flat("""
                SELECT monitoring_date, feature_name, window_days, baseline_date,
                       customer_count, mean_value, psi_vs_baseline, drift_status
                FROM edai2_section03_health_active
                WHERE manifest_sha256 = %s AND feature_name = %s
                  AND (monitoring_date = %s OR (monitoring_date >= %s AND monitoring_date < %s))
                ORDER BY monitoring_date
            """),
            (
                "a" * 64,
                "f_customer_order_frequency_7d",
                date(2026, 4, 10),
                date(2026, 4, 11),
                date(2026, 4, 13),
            ),
        )
    ]
    assert points == [
        FeatureHealthPoint(
            monitoring_date=date(2026, 4, 10),
            feature_name="f_customer_order_frequency_7d",
            window_days=7,
            baseline_date=date(2026, 4, 10),
            customer_count=12,
            mean_value=3.25,
            psi_vs_baseline=0.0,
            drift_status="stable",
        )
    ]


@pytest.mark.asyncio
async def test_read_feature_health_uses_exact_sql_parameters_and_points() -> None:
    row = {
        "monitoring_date": date(2026, 4, 11),
        "feature_name": "f_customer_order_frequency_7d",
        "window_days": 7,
        "baseline_date": date(2026, 4, 10),
        "customer_count": 12,
        "mean_value": 1.75,
        "psi_vs_baseline": 0.05,
        "drift_status": "stable",
    }
    connection = RecordingConnection([row])
    adapter = feast_postgres_module.FeastPostgresAdapter(connection_factory=lambda: connection)
    window = TimeWindow(
        start=datetime(2026, 4, 10, tzinfo=UTC),
        end=datetime(2026, 4, 12, tzinfo=UTC),
    )

    points = await adapter.read_feature_health(
        feature_name="f_customer_order_frequency_7d", window=window
    )

    assert connection.statements == [
        (
            flat("""
                SELECT monitoring_date, feature_name, window_days, baseline_date,
                       customer_count, mean_value, psi_vs_baseline, drift_status
                FROM edai2_section03_health_active
                WHERE feature_name = %s
                  AND monitoring_date >= %s AND monitoring_date < %s
                ORDER BY monitoring_date
            """),
            ("f_customer_order_frequency_7d", date(2026, 4, 10), date(2026, 4, 12)),
        )
    ]
    assert points == [
        FeatureHealthPoint(
            monitoring_date=date(2026, 4, 11),
            feature_name="f_customer_order_frequency_7d",
            window_days=7,
            baseline_date=date(2026, 4, 10),
            customer_count=12,
            mean_value=1.75,
            psi_vs_baseline=0.05,
            drift_status="stable",
        )
    ]


# ---------------------------------------------------------------------------
# drift service tests
# ---------------------------------------------------------------------------


def _health_point(
    day: date,
    *,
    psi: float = 0.05,
    mean: float = 1.75,
    count: int = 12,
    drift_status: str = "stable",
    baseline_date: date = BASELINE_DATE,
    feature_name: str = "f_customer_order_frequency_7d",
    window_days: int = 7,
) -> FeatureHealthPoint:
    return FeatureHealthPoint(
        monitoring_date=day,
        feature_name=feature_name,
        window_days=window_days,
        baseline_date=baseline_date,
        customer_count=count,
        mean_value=mean,
        psi_vs_baseline=psi,
        drift_status=drift_status,
    )


def _published_points(days: int, *, count: int = 12) -> list[FeatureHealthPoint]:
    return [
        _health_point(BASELINE_DATE, psi=0.0, mean=3.25, count=count),
        *[
            _health_point(BASELINE_DATE + timedelta(days=offset), count=count)
            for offset in range(1, days + 1)
        ],
    ]


def _baseline_window() -> TimeWindow:
    return TimeWindow(
        start=datetime(2026, 4, 4, tzinfo=UTC),
        end=datetime(2026, 4, 11, tzinfo=UTC),
    )


def _drift_request(
    days: int = 1,
    *,
    id: str | None = None,
    baseline_window: TimeWindow | None = None,
    candidate_start: datetime | None = None,
) -> DriftDetectRequest:
    start = candidate_start or datetime(2026, 4, 11, tzinfo=UTC)
    return DriftDetectRequest(
        id=id,
        baseline_window=baseline_window or _baseline_window(),
        candidate_window=TimeWindow(
            start=start,
            end=start + timedelta(days=days),
        ),
    )


def _make_snapshot(
    *,
    id: str = "customer-007",
    event_timestamp: datetime = datetime(2026, 4, 10, 12, tzinfo=UTC),
    manifest_sha256: str = "a" * 64,
) -> CustomerSnapshot:
    return CustomerSnapshot(
        id=id,
        event_timestamp=event_timestamp,
        f_customer_total_orders_90d=2,
        f_customer_paid_revenue_90d=3.5,
        f_customer_avg_order_value_90d=1.75,
        f_customer_distinct_categories_90d=4,
        f_stream_views_60m=5,
        f_stream_add_to_cart_60m=6,
        f_stream_checkout_started_60m=7,
        f_stream_order_placed_60m=2,
        f_stream_cart_to_purchase_ratio_60m=0.25,
        created=datetime(2026, 4, 10, 11, tzinfo=UTC),
        manifest_sha256=manifest_sha256,
    )


def _make_feature_row(
    *,
    id: str = "customer-007",
    event_timestamp: datetime = datetime(2026, 4, 10, 12, tzinfo=UTC),
) -> Section03FeatureRow:
    return Section03FeatureRow(
        id=id,
        event_timestamp=event_timestamp,
        label=1,
        f_customer_total_orders_90d=2,
        f_customer_paid_revenue_90d=3.5,
        f_customer_avg_order_value_90d=1.75,
        f_customer_distinct_categories_90d=4,
        f_stream_views_60m=5,
        f_stream_add_to_cart_60m=6,
        f_stream_checkout_started_60m=7,
        f_stream_order_placed_60m=2,
        f_stream_cart_to_purchase_ratio_60m=0.25,
        created=datetime(2026, 4, 10, 11, tzinfo=UTC),
    )


def _make_publication(**overrides: object) -> drift_module.DriftPublication:
    values: dict[str, object] = {
        "manifest_sha256": "b" * 64,
        "health_sha256": "c" * 64,
        "baseline_date": BASELINE_DATE,
        "monitoring_start": BASELINE_DATE,
        "monitoring_end": date(2026, 5, 1),
        "window_days": 7,
        "cohort_size": 12,
        "warning": 0.10,
        "alert": 0.15,
    }
    values.update(overrides)
    return drift_module.DriftPublication(**values)  # type: ignore[arg-type]


class _DriftFakeFeast:
    def __init__(
        self,
        points: list[FeatureHealthPoint] | None = None,
        *,
        snapshot: Section03FeatureRow | None = None,
    ) -> None:
        self.points = list(points or [])
        self.snapshot = snapshot
        self.calls: list[tuple[object, ...]] = []
        self.snapshot_calls: list[tuple[str, str, datetime]] = []

    async def read_feature_health(
        self, *, feature_name: str, window: TimeWindow
    ) -> list[FeatureHealthPoint]:
        self.calls.append(("health", feature_name, window))
        return list(self.points)

    async def read_published_feature_health(
        self,
        *,
        feature_name: str,
        manifest_sha256: str,
        baseline_date: date,
        comparison: TimeWindow,
    ) -> list[FeatureHealthPoint]:
        self.calls.append(
            ("published", feature_name, manifest_sha256, baseline_date, comparison)
        )
        return list(self.points)

    async def read_customer_snapshot(
        self, *, id: str, as_of: datetime
    ) -> Section03FeatureRow | None:
        self.snapshot_calls.append(("snapshot", id, as_of))
        return self.snapshot


def _drift_hash_response() -> DriftDetectResponse:
    return DriftDetectResponse(
        request_id=UUID("12345678-1234-5678-1234-567812345678"),
        scope="population",
        feature_name="f_customer_order_frequency_7d",
        window_days=7,
        baseline_window=_baseline_window(),
        candidate_window=TimeWindow(
            start=datetime(2026, 4, 11, tzinfo=UTC),
            end=datetime(2026, 4, 12, tzinfo=UTC),
        ),
        population_size=12,
        candidate_day_count=1,
        baseline_mean=3.25,
        candidate_mean=1.75,
        psi=0.15,
        status="alert",
        drift_detected=True,
        feature_service_version="v1",
        customer_context=_make_snapshot(),
        observed_at=datetime(2026, 5, 2, 12, 0, tzinfo=UTC),
        peak_monitoring_date=date(2026, 4, 11),
        evidence=DriftEvidenceCitation(
            section03_manifest_sha256="a" * 64,
            feature_health_sha256="b" * 64,
            feature_name="f_customer_order_frequency_7d",
            window_days=7,
            baseline_date=date(2026, 4, 10),
            monitoring_date=date(2026, 4, 11),
            result_sha256="c" * 64,
        ),
        customer_context_status="found",
    )


def test_drift_result_hash_matches_literal_for_all_excluded_fields() -> None:
    response = _drift_hash_response()
    assert (
        drift_module.drift_result_hash(response)
        == "13dd43e48acb94bcc25fb2f53aee5df089d2ac2140ee3c9bf28f826dc594afb7"
    )


def test_feature_unavailable_error_default_detail_and_message() -> None:
    error = drift_module.FeatureUnavailableError()
    assert error.detail == "verified Section 03 feature health is unavailable"
    assert str(error) == "feature_unavailable: verified Section 03 feature health is unavailable"
    custom = drift_module.FeatureUnavailableError("custom detail")
    assert custom.detail == "custom detail"
    assert str(custom) == "feature_unavailable: custom detail"


@pytest.mark.asyncio
async def test_detect_with_publication_passes_exact_arguments_and_default_version() -> None:
    publication = _make_publication()
    points = _published_points(1)
    feast = _DriftFakeFeast(points)
    service = drift_module.DriftDetectionService(
        feast=feast,
        publication=publication,
        clock=lambda: datetime(2026, 5, 2, 12, 0, tzinfo=UTC),
    )
    request = _drift_request(1)

    response = await service.detect(request)

    assert feast.calls == [
        (
            "published",
            "f_customer_order_frequency_7d",
            publication.manifest_sha256,
            BASELINE_DATE,
            request.candidate_window,
        )
    ]
    assert response.feature_service_version == "unavailable"
    assert response.population_size == 12
    assert response.baseline_mean == 3.25
    assert response.candidate_mean == 1.75
    assert response.psi == 0.05
    assert response.status == "stable"
    assert response.candidate_day_count == 1
    assert response.peak_monitoring_date == date(2026, 4, 11)
    assert response.observed_at == datetime(2026, 5, 2, 12, 0, tzinfo=UTC)
    assert response.evidence is not None
    assert response.evidence.section03_manifest_sha256 == publication.manifest_sha256
    assert response.evidence.feature_health_sha256 == publication.health_sha256
    assert response.evidence.baseline_date == BASELINE_DATE
    assert response.evidence.monitoring_date == date(2026, 4, 11)


@pytest.mark.asyncio
async def test_detect_without_publication_passes_published_window_and_feature_name() -> None:
    points = _published_points(1)
    feast = _DriftFakeFeast(points)
    service = drift_module.DriftDetectionService(
        feast=feast,
        baseline_date=BASELINE_DATE,
        published_monitoring_end=date(2026, 5, 1),
        clock=lambda: datetime(2026, 5, 2, 12, 0, tzinfo=UTC),
    )
    request = _drift_request(1)

    response = await service.detect(request)

    assert feast.calls == [
        (
            "health",
            "f_customer_order_frequency_7d",
            TimeWindow(
                start=datetime(2026, 4, 10, tzinfo=UTC),
                end=datetime(2026, 4, 12, tzinfo=UTC),
            ),
        )
    ]
    assert response.candidate_day_count == 1
    assert response.peak_monitoring_date == date(2026, 4, 11)


@pytest.mark.asyncio
async def test_detect_requires_both_feast_and_baseline_date() -> None:
    request = _drift_request(1)
    with pytest.raises(drift_module.FeatureUnavailableError) as caught:
        await drift_module.DriftDetectionService(baseline_date=BASELINE_DATE).detect(request)
    assert str(caught.value) == "feature_unavailable: verified Section 03 feature health is unavailable"

    with pytest.raises(drift_module.FeatureUnavailableError) as caught:
        await drift_module.DriftDetectionService(feast=_DriftFakeFeast([])).detect(request)
    assert str(caught.value) == "feature_unavailable: verified Section 03 feature health is unavailable"


@pytest.mark.asyncio
async def test_detect_uses_a_timezone_aware_utc_clock_by_default() -> None:
    service = drift_module.DriftDetectionService(
        feast=_DriftFakeFeast(_published_points(1)),
        baseline_date=BASELINE_DATE,
    )

    response = await service.detect(_drift_request(1))

    assert response.observed_at.tzinfo == timezone.utc
    assert response.observed_at.utcoffset() == timedelta(0)


@pytest.mark.asyncio
async def test_customer_context_fallback_passes_exact_id_as_of_and_builds_snapshot() -> None:
    row = _make_feature_row()
    feast = _DriftFakeFeast(snapshot=row)
    service = drift_module.DriftDetectionService(feast=feast, baseline_date=BASELINE_DATE)
    request = _drift_request(1, id="customer-007")

    context, status = await service._customer_context(request)

    assert feast.snapshot_calls == [("snapshot", "customer-007", request.candidate_window.end)]
    assert status == "found"
    assert context == CustomerSnapshot(
        id="customer-007",
        event_timestamp=datetime(2026, 4, 10, 12, tzinfo=UTC),
        f_customer_total_orders_90d=2,
        f_customer_paid_revenue_90d=3.5,
        f_customer_avg_order_value_90d=1.75,
        f_customer_distinct_categories_90d=4,
        f_stream_views_60m=5,
        f_stream_add_to_cart_60m=6,
        f_stream_checkout_started_60m=7,
        f_stream_order_placed_60m=2,
        f_stream_cart_to_purchase_ratio_60m=0.25,
        created=datetime(2026, 4, 10, 11, tzinfo=UTC),
        manifest_sha256="af7189d00a187e539bb777d89111d2860a97822f34c2c911adc3eadf6166f8ad",
    )


@pytest.mark.asyncio
async def test_customer_context_uses_snapshot_lookup_and_maps_value_failure() -> None:
    looked_up: list[str] = []

    async def missing_lookup(customer_id: str) -> CustomerSnapshot | None:
        looked_up.append(customer_id)
        return None

    service = drift_module.DriftDetectionService(
        snapshot_lookup=missing_lookup, baseline_date=BASELINE_DATE
    )
    request = _drift_request(1, id="customer-007")
    assert await service._customer_context(request) == (None, "not_found")
    assert looked_up == ["customer-007"]

    async def failing_lookup(customer_id: str) -> CustomerSnapshot | None:
        looked_up.append(customer_id)
        raise ValueError("invalid snapshot")

    failing = drift_module.DriftDetectionService(
        snapshot_lookup=failing_lookup, baseline_date=BASELINE_DATE
    )
    assert await failing._customer_context(request) == (None, "dependency_failure")


@pytest.mark.asyncio
async def test_customer_context_accepts_a_snapshot_up_to_the_cutoff() -> None:
    request = _drift_request(1, id="customer-007")
    cutoff = request.candidate_window.end
    snapshot_at_cutoff = _make_snapshot(event_timestamp=cutoff)

    async def lookup_at_cutoff(customer_id: str) -> CustomerSnapshot | None:
        assert customer_id == "customer-007"
        return snapshot_at_cutoff

    service = drift_module.DriftDetectionService(
        feast=_DriftFakeFeast([]),
        publication=_make_publication(),
        snapshot_lookup=lookup_at_cutoff,
    )
    assert await service._customer_context(request) == (snapshot_at_cutoff, "found")

    snapshot_after = _make_snapshot(event_timestamp=cutoff + timedelta(seconds=1))

    async def lookup_after_cutoff(customer_id: str) -> CustomerSnapshot | None:
        assert customer_id == "customer-007"
        return snapshot_after

    after_service = drift_module.DriftDetectionService(
        feast=_DriftFakeFeast([]),
        publication=_make_publication(),
        snapshot_lookup=lookup_after_cutoff,
    )
    assert await after_service._customer_context(request) == (None, "after_cutoff")


@pytest.mark.asyncio
async def test_read_section03_join_passes_exact_id_and_as_of() -> None:
    row = _make_feature_row()
    feast = _DriftFakeFeast(snapshot=row)
    service = drift_module.DriftDetectionService(feast=feast, baseline_date=BASELINE_DATE)
    as_of = datetime(2026, 4, 12, tzinfo=UTC)
    assert await service.read_section03_join("customer-007", as_of) == row
    assert feast.snapshot_calls == [("snapshot", "customer-007", as_of)]


@pytest.mark.asyncio
async def test_is_ready_requires_exact_active_hash_and_customer_lookup_when_published() -> None:
    class ReadyFeast:
        def __init__(self, active_hash: str, probe: bool = True) -> None:
            self.active_hash = active_hash
            self.probe = probe
            self.calls: list[tuple[str, str]] = []

        async def active_section03_manifest_hash(self) -> str | None:
            self.calls.append(("hash", "check"))
            return self.active_hash

        async def customer_lookup_ready(self) -> bool:
            self.calls.append(("customer_lookup_ready", "check"))
            return self.probe

    expected_hash = "af7189d00a187e539bb777d89111d2860a97822f34c2c911adc3eadf6166f8ad"
    assert await drift_module.DriftDetectionService().is_ready() is False
    ready = ReadyFeast(expected_hash)
    assert await drift_module.DriftDetectionService(feast=ready).is_ready() is True
    assert ready.calls == [("hash", "check")]

    mismatched = ReadyFeast("f" * 64)
    assert await drift_module.DriftDetectionService(feast=mismatched).is_ready() is False

    class MissingHash:
        pass

    assert await drift_module.DriftDetectionService(feast=MissingHash()).is_ready() is False

    non_callable = SimpleNamespace(active_section03_manifest_hash="not-callable")
    assert await drift_module.DriftDetectionService(feast=non_callable).is_ready() is False

    class BrokenHash:
        async def active_section03_manifest_hash(self) -> str | None:
            raise ConnectionError("down")

    assert await drift_module.DriftDetectionService(feast=BrokenHash()).is_ready() is False

    class TimeoutHash:
        async def active_section03_manifest_hash(self) -> str | None:
            raise TimeoutError

    assert await drift_module.DriftDetectionService(feast=TimeoutHash()).is_ready() is False

    publication = _make_publication()
    published_ready = ReadyFeast(publication.manifest_sha256, probe=True)
    published_service = drift_module.DriftDetectionService(
        feast=published_ready, publication=publication
    )
    assert await published_service.is_ready() is True
    assert published_ready.calls == [
        ("hash", "check"),
        ("customer_lookup_ready", "check"),
    ]

    published_not_ready = ReadyFeast(publication.manifest_sha256, probe=False)
    assert (
        await drift_module.DriftDetectionService(
            feast=published_not_ready, publication=publication
        ).is_ready()
        is False
    )


def test_validate_windows_rejects_incomplete_baseline_with_exact_text() -> None:
    service = drift_module.DriftDetectionService(
        baseline_date=BASELINE_DATE, published_monitoring_end=date(2026, 5, 1)
    )
    for baseline in (
        TimeWindow(
            start=datetime(2026, 4, 4, 0, 0, 1, tzinfo=UTC),
            end=datetime(2026, 4, 11, tzinfo=UTC),
        ),
        TimeWindow(
            start=datetime(2026, 4, 4, tzinfo=UTC),
            end=datetime(2026, 4, 11, 0, 0, 1, tzinfo=UTC),
        ),
    ):
        with pytest.raises(ValueError) as caught:
            service._validate_windows(_drift_request(1, baseline_window=baseline))
        assert str(caught.value) == "baseline_window must contain complete UTC days"


def test_validate_windows_rejects_baseline_mismatch_with_exact_text() -> None:
    service = drift_module.DriftDetectionService(
        baseline_date=BASELINE_DATE, published_monitoring_end=date(2026, 5, 1)
    )
    for baseline in (
        TimeWindow(
            start=datetime(2026, 4, 3, tzinfo=UTC),
            end=datetime(2026, 4, 11, tzinfo=UTC),
        ),
        TimeWindow(
            start=datetime(2026, 4, 4, tzinfo=UTC),
            end=datetime(2026, 4, 12, tzinfo=UTC),
        ),
    ):
        with pytest.raises(drift_module.FeatureUnavailableError) as caught:
            service._validate_windows(_drift_request(1, baseline_window=baseline))
        assert (
            str(caught.value)
            == "feature_unavailable: baseline_window does not match the published baseline"
        )


def test_validate_windows_rejects_incomplete_candidate_and_exact_text() -> None:
    service = drift_module.DriftDetectionService(
        baseline_date=BASELINE_DATE, published_monitoring_end=date(2026, 5, 1)
    )
    for start, end in (
        (
            datetime(2026, 4, 11, 0, 0, 1, tzinfo=UTC),
            datetime(2026, 4, 12, tzinfo=UTC),
        ),
        (
            datetime(2026, 4, 11, tzinfo=UTC),
            datetime(2026, 4, 12, 0, 0, 1, tzinfo=UTC),
        ),
    ):
        request = DriftDetectRequest(
            baseline_window=_baseline_window(),
            candidate_window=TimeWindow(start=start, end=end),
        )
        with pytest.raises(ValueError) as caught:
            service._validate_windows(request)
        assert str(caught.value) == "candidate_window must contain complete UTC days"


def test_validate_windows_rejects_candidate_start_on_or_before_baseline() -> None:
    service = drift_module.DriftDetectionService(
        baseline_date=BASELINE_DATE, published_monitoring_end=date(2026, 5, 1)
    )
    for start in (
        datetime(2026, 4, 10, tzinfo=UTC),
        datetime(2026, 4, 9, tzinfo=UTC),
    ):
        request = _drift_request(1, candidate_start=start)
        with pytest.raises(drift_module.FeatureUnavailableError) as caught:
            service._validate_windows(request)
        assert (
            str(caught.value)
            == "feature_unavailable: candidate_window must begin after baseline_date"
        )


def test_validate_windows_rejects_range_and_monitoring_boundaries() -> None:
    service = drift_module.DriftDetectionService(
        baseline_date=BASELINE_DATE, published_monitoring_end=date(2026, 5, 1)
    )
    too_long = DriftDetectRequest(
        baseline_window=_baseline_window(),
        candidate_window=TimeWindow(
            start=datetime(2026, 4, 11, tzinfo=UTC),
            end=datetime(2026, 5, 12, tzinfo=UTC),
        ),
    )
    with pytest.raises(ValueError) as caught:
        service._validate_windows(too_long)
    assert str(caught.value) == "candidate_window must contain 1-30 complete UTC days"

    bounded = drift_module.DriftDetectionService(
        baseline_date=BASELINE_DATE, published_monitoring_end=date(2026, 4, 12)
    )
    allowed = DriftDetectRequest(
        baseline_window=_baseline_window(),
        candidate_window=TimeWindow(
            start=datetime(2026, 4, 11, tzinfo=UTC),
            end=datetime(2026, 4, 13, tzinfo=UTC),
        ),
    )
    assert bounded._validate_windows(allowed) is None

    exceeds = DriftDetectRequest(
        baseline_window=_baseline_window(),
        candidate_window=TimeWindow(
            start=datetime(2026, 4, 11, tzinfo=UTC),
            end=datetime(2026, 4, 14, tzinfo=UTC),
        ),
    )
    with pytest.raises(drift_module.FeatureUnavailableError) as caught:
        bounded._validate_windows(exceeds)
    assert (
        str(caught.value)
        == "feature_unavailable: candidate_window exceeds the published monitoring range"
    )


def test_validate_published_points_reports_missing_days_and_order_mismatch_exactly() -> None:
    service = drift_module.DriftDetectionService(baseline_date=BASELINE_DATE)
    request = _drift_request(3)
    missing_points = [
        _health_point(BASELINE_DATE, psi=0.0, mean=3.25),
        _health_point(date(2026, 4, 12)),
    ]
    with pytest.raises(drift_module.FeatureUnavailableError) as caught:
        service._validate_published_points(missing_points, request)
    assert (
        str(caught.value)
        == "feature_unavailable: Missing published days: 2026-04-11, 2026-04-13"
    )

    ordered_request = _drift_request(2)
    misordered = [
        _health_point(BASELINE_DATE, psi=0.0, mean=3.25),
        _health_point(date(2026, 4, 12)),
        _health_point(date(2026, 4, 11)),
    ]
    with pytest.raises(drift_module.FeatureUnavailableError) as caught:
        service._validate_published_points(misordered, ordered_request)
    assert (
        str(caught.value)
        == "feature_unavailable: Published rows do not match the requested dates"
    )


def test_validate_published_points_covers_each_invalid_operand_and_cohort_boundary() -> None:
    service = drift_module.DriftDetectionService(baseline_date=BASELINE_DATE)
    request = _drift_request(1)

    zero_baseline = _published_points(1, count=0)
    with pytest.raises(drift_module.FeatureUnavailableError) as caught:
        service._validate_published_points(zero_baseline, request)
    assert str(caught.value) == "feature_unavailable: feature_unavailable"

    single_customer = _published_points(1, count=1)
    baseline, selected = service._validate_published_points(single_customer, request)
    assert baseline == single_customer[0]
    assert selected == single_customer[1:]

    publication_service = drift_module.DriftDetectionService(
        baseline_date=BASELINE_DATE,
        publication=_make_publication(cohort_size=12),
    )
    wrong_cohort = _published_points(1, count=11)
    with pytest.raises(drift_module.FeatureUnavailableError) as caught:
        publication_service._validate_published_points(wrong_cohort, request)
    assert str(caught.value) == "feature_unavailable: feature_unavailable"

    baseline_point = _health_point(BASELINE_DATE, psi=0.0, mean=3.25)
    valid_candidate = _health_point(date(2026, 4, 11))
    faults = [
        valid_candidate.model_copy(update={"feature_name": "other_feature"}),
        valid_candidate.model_copy(update={"window_days": 8}),
        valid_candidate.model_copy(update={"baseline_date": date(2026, 4, 9)}),
        valid_candidate.model_copy(update={"customer_count": 13}),
        valid_candidate.model_copy(update={"mean_value": float("nan")}),
        valid_candidate.model_copy(update={"psi_vs_baseline": float("nan")}),
        valid_candidate.model_copy(update={"psi_vs_baseline": -0.05}),
        valid_candidate.model_copy(update={"drift_status": "warning"}),
    ]
    for faulty in faults:
        with pytest.raises(drift_module.FeatureUnavailableError) as caught:
            service._validate_published_points([baseline_point, faulty], request)
        assert str(caught.value) == "feature_unavailable: feature_unavailable"


@pytest.mark.asyncio
async def test_dependency_retries_exactly_once_with_exact_jitter_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uniform_calls: list[tuple[float, float]] = []

    def recording_uniform(low: float, high: float) -> float:
        uniform_calls.append((low, high))
        return 0.0

    monkeypatch.setattr(drift_module.random, "uniform", recording_uniform)
    service = drift_module.DriftDetectionService()

    connection_calls: list[str] = []

    async def always_connection() -> None:
        connection_calls.append("attempt")
        raise ConnectionError("down")

    with pytest.raises(drift_module.DependencyFailureError) as caught:
        await service._dependency(always_connection)
    assert str(caught.value) == "dependency_failure"
    assert connection_calls == ["attempt", "attempt"]
    assert uniform_calls == [(0.01, 0.05)]

    os_calls: list[str] = []

    async def os_failure() -> None:
        os_calls.append("attempt")
        raise OSError("socket")

    with pytest.raises(drift_module.DependencyFailureError) as caught:
        await service._dependency(os_failure)
    assert str(caught.value) == "dependency_failure"
    assert os_calls == ["attempt"]

    timeout_calls: list[str] = []

    async def timeout_failure() -> None:
        timeout_calls.append("attempt")
        raise TimeoutError

    with pytest.raises(drift_module.DependencyTimeoutError) as caught:
        await service._dependency(timeout_failure)
    assert str(caught.value) == "dependency_timeout"
    assert timeout_calls == ["attempt"]


# ---------------------------------------------------------------------------
# retrieval service tests
# ---------------------------------------------------------------------------


NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _retrieval_match(
    content: str = "Returns are accepted within thirty days.",
    *,
    chunk_id: str = "c" * 64,
    document_id: str = "returns-policy",
    category: KnowledgeCategory = KnowledgeCategory.RETURNS,
    version: str = "1.0.0",
    score: float = 0.75,
) -> SearchMatch:
    return SearchMatch(
        content=content,
        score=score,
        citation=KnowledgeCitation(
            chunk_id=chunk_id,
            document_id=document_id,
            category=category,
            version=version,
            effective_from=datetime(2025, 1, 1, tzinfo=UTC),
            effective_to=None,
            content_sha256=_sha(content),
        ),
    )


class _RetrievalEmbedder:
    def __init__(self, vector: list[float] | None = None) -> None:
        self.vector = list(vector) if vector is not None else _unit_vector()
        self.queries: list[str] = []

    async def embed_query(self, query: str) -> list[float]:
        self.queries.append(query)
        return list(self.vector)


class _ActiveIndexFeast:
    def __init__(
        self,
        *,
        active: object = "active-index-7",
        complete: bool = True,
        validated: bool = True,
    ) -> None:
        self.active = active
        self.complete = complete
        self.validated = validated
        self.active_calls = 0
        self.complete_calls: list[str] = []
        self.validated_calls: list[str] = []

    async def active_version(self) -> object:
        self.active_calls += 1
        return self.active

    async def candidate_complete(self, index_version: str) -> bool:
        self.complete_calls.append(index_version)
        return self.complete

    async def is_validated(self, index_version: str) -> bool:
        self.validated_calls.append(index_version)
        return self.validated


class _SearchVerifiedFeast(_ActiveIndexFeast):
    def __init__(
        self,
        *,
        active: object = "active-index-7",
        complete: bool = True,
        validated: bool = True,
        matches: list[SearchMatch] | None = None,
        outcomes: list[object] | None = None,
    ) -> None:
        super().__init__(active=active, complete=complete, validated=validated)
        self.matches = list(matches or [])
        self.outcomes = list(outcomes or [])
        self.search_calls: list[tuple[object, list[float], object, object, object]] = []

    async def search_verified_index(
        self,
        index_version: object,
        vector: list[float],
        *,
        top_k: object,
        category: object,
        effective_at: object,
    ) -> list[SearchMatch]:
        self.search_calls.append(
            (index_version, list(vector), top_k, category, effective_at)
        )
        if self.outcomes:
            outcome = self.outcomes.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome  # type: ignore[return-value]
        return list(self.matches)


class _ProbeFeast(_ActiveIndexFeast):
    def __init__(self, *, probe_result: bool) -> None:
        super().__init__()
        self.probe_result = probe_result
        self.probe_calls: list[object] = []

    async def chunk_lookup_ready(self, index_version: object) -> bool:
        self.probe_calls.append(index_version)
        return self.probe_result


class _CustomerLookupFeast:
    def __init__(self, snapshot: CustomerSnapshot | None) -> None:
        self.snapshot = snapshot
        self.calls: list[tuple[str, str]] = []

    async def lookup_customer(
        self, customer_id: str, manifest_sha256: str
    ) -> CustomerSnapshot | None:
        self.calls.append((customer_id, manifest_sha256))
        return self.snapshot


class _ChunkLookupFeast(_ActiveIndexFeast):
    def __init__(
        self,
        *,
        active: object = "active-index-7",
        match: SearchMatch | None = None,
    ) -> None:
        super().__init__(active=active)
        self.match = match
        self.lookup_calls: list[tuple[str, str]] = []

    async def lookup_chunk(self, index_version: str, chunk_id: str) -> SearchMatch | None:
        self.lookup_calls.append((index_version, chunk_id))
        return self.match


@pytest.mark.asyncio
async def test_search_verified_success_has_exact_trace_elapsed_and_full_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _retrieval_match()
    second = _retrieval_match(
        "Shipping is free over the stated threshold.",
        chunk_id="d" * 64,
        document_id="shipping-policy",
        category=KnowledgeCategory.SHIPPING,
        score=0.5,
    )
    feast = _SearchVerifiedFeast(matches=[first, second])
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    log: list[tuple[str, object, object]] = []
    monkeypatch.setattr(retrieval_module, "_TRACER", _RecordingTracer(log))
    fixed_uuid = UUID("11111111-2222-3333-4444-555555555555")
    monkeypatch.setattr(retrieval_module, "uuid4", lambda: fixed_uuid)
    clock_values = iter([10.0, 10.25])
    monkeypatch.setattr(retrieval_module, "perf_counter", lambda: next(clock_values))

    response = await service.search(
        SearchRequest(query="returns", top_k=4, effective_at=NOW)
    )

    assert response == SearchResponse(
        request_id=fixed_uuid,
        index_version="active-index-7",
        embedding_model="BAAI/bge-small-en-v1.5",
        matches=[first, second],
        retrieval_ms=250.0,
        abstained=False,
        reason=None,
    )
    assert log == [
        ("span", "retrieval.search", None),
        ("attribute", "retrieval.index_version", "active-index-7"),
        ("attribute", "retrieval.match_count", 2),
    ]


@pytest.mark.asyncio
async def test_search_verified_passes_exact_arguments_and_embedding_query() -> None:
    match = _retrieval_match()
    feast = _SearchVerifiedFeast(matches=[match])
    embedder = _RetrievalEmbedder()
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=embedder, clock=lambda: NOW
    )
    effective_at = datetime(2026, 6, 1, 12, 30, tzinfo=UTC)

    response = await service.search(
        SearchRequest(
            query="returns policy",
            top_k=3,
            category=KnowledgeCategory.RETURNS,
            effective_at=effective_at,
        )
    )

    assert response.matches == [match]
    assert embedder.queries == ["returns policy"]
    assert feast.search_calls == [
        ("active-index-7", _unit_vector(), 3, "returns", effective_at)
    ]


@pytest.mark.asyncio
async def test_search_empty_abstention_uses_index_reason_or_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(retrieval_module, "uuid4", lambda: UUID("11111111-2222-3333-4444-555555555555"))
    clock_values = iter([5.0, 5.5, 6.0, 6.5])
    monkeypatch.setattr(retrieval_module, "perf_counter", lambda: next(clock_values))

    custom_feast = _SearchVerifiedFeast(matches=[])
    custom_feast.empty_search_reason = "index_empty"
    custom_service = retrieval_module.FeastRetrievalService(
        feast=custom_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    custom = await custom_service.search(SearchRequest(query="returns"))
    assert custom == SearchResponse(
        request_id=UUID("11111111-2222-3333-4444-555555555555"),
        index_version="active-index-7",
        embedding_model="BAAI/bge-small-en-v1.5",
        matches=[],
        retrieval_ms=500.0,
        abstained=True,
        reason="index_empty",
    )

    default_feast = _SearchVerifiedFeast(matches=[])
    default_service = retrieval_module.FeastRetrievalService(
        feast=default_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    default = await default_service.search(SearchRequest(query="returns"))
    assert default == SearchResponse(
        request_id=UUID("11111111-2222-3333-4444-555555555555"),
        index_version="active-index-7",
        embedding_model="BAAI/bge-small-en-v1.5",
        matches=[],
        retrieval_ms=500.0,
        abstained=True,
        reason="no_matching_policy_row",
    )


@pytest.mark.asyncio
async def test_search_timeout_records_exact_outcome_and_raises_exact_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    feast = _SearchVerifiedFeast(outcomes=[TimeoutError("slow")])
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    log: list[tuple[str, object, object]] = []
    monkeypatch.setattr(retrieval_module, "_TRACER", _RecordingTracer(log))

    with pytest.raises(retrieval_module.DependencyTimeoutError) as caught:
        await service.search(SearchRequest(query="returns"))

    assert str(caught.value) == "dependency_timeout"
    assert log == [
        ("span", "retrieval.search", None),
        ("attribute", "retrieval.outcome", "dependency_timeout"),
    ]


@pytest.mark.asyncio
async def test_search_default_clock_passes_aware_utc_effective_at() -> None:
    feast = _SearchVerifiedFeast(matches=[])
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=_RetrievalEmbedder()
    )

    await service.search(SearchRequest(query="returns"))

    effective_at = feast.search_calls[0][4]
    assert isinstance(effective_at, datetime)
    assert effective_at.tzinfo == timezone.utc
    assert effective_at.utcoffset() == timedelta(0)


@pytest.mark.asyncio
async def test_search_retry_uses_exact_jitter_and_preserves_effective_at(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    match = _retrieval_match()
    feast = _SearchVerifiedFeast(outcomes=[ConnectionError("temporary"), [match]])
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    uniform_calls: list[tuple[float, float]] = []

    def recording_uniform(low: float, high: float) -> float:
        uniform_calls.append((low, high))
        return 0.0

    monkeypatch.setattr(retrieval_module.random, "uniform", recording_uniform)
    effective_at = datetime(2026, 6, 1, 12, 30, tzinfo=UTC)

    response = await service.search(
        SearchRequest(query="returns", top_k=3, effective_at=effective_at)
    )

    assert response.matches == [match]
    assert uniform_calls == [(0.0, 0.05)]
    assert [call[4] for call in feast.search_calls] == [effective_at, effective_at]
    assert [call[2] for call in feast.search_calls] == [3, 3]
    assert [call[3] for call in feast.search_calls] == [None, None]


@pytest.mark.asyncio
async def test_is_ready_probe_timeout_and_fail_closed_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timeout_calls = _install_recording_timeout(monkeypatch)

    not_ready_feast = _ProbeFeast(probe_result=False)
    not_ready_service = retrieval_module.FeastRetrievalService(
        feast=not_ready_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    assert await not_ready_service.is_ready() is False
    assert not_ready_feast.probe_calls == ["active-index-7"]
    assert timeout_calls == [0.7]

    ready_feast = _ProbeFeast(probe_result=True)
    ready_service = retrieval_module.FeastRetrievalService(
        feast=ready_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    assert await ready_service.is_ready() is True
    assert ready_feast.probe_calls == ["active-index-7"]
    assert timeout_calls == [0.7, 0.7]

    no_probe_service = retrieval_module.FeastRetrievalService(
        feast=_ActiveIndexFeast(), embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    assert await no_probe_service.is_ready() is True

    class BrokenActive(_ActiveIndexFeast):
        async def active_version(self) -> object:
            raise RuntimeError("boom")

    broken_service = retrieval_module.FeastRetrievalService(
        feast=BrokenActive(), embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    assert await broken_service.is_ready() is False


@pytest.mark.asyncio
async def test_lookup_customer_exact_timeout_arguments_and_unavailable_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timeout_calls = _install_recording_timeout(monkeypatch)
    snapshot = _make_snapshot()
    feast = _CustomerLookupFeast(snapshot)
    service = retrieval_module.FeastRetrievalService(
        feast=feast,
        embedder=_RetrievalEmbedder(),
        section03_manifest_sha256="a" * 64,
        clock=lambda: NOW,
    )

    assert await service.lookup_customer("CUS-0007") == snapshot
    assert feast.calls == [("CUS-0007", "a" * 64)]
    assert timeout_calls == [0.7]

    missing_manifest = retrieval_module.FeastRetrievalService(
        feast=_CustomerLookupFeast(snapshot),
        embedder=_RetrievalEmbedder(),
        section03_manifest_sha256=None,
        clock=lambda: NOW,
    )
    with pytest.raises(ConnectionError) as caught:
        await missing_manifest.lookup_customer("CUS-0007")
    assert str(caught.value) == "customer lookup is unavailable"

    missing_lookup = retrieval_module.FeastRetrievalService(
        feast=SimpleNamespace(),
        embedder=_RetrievalEmbedder(),
        section03_manifest_sha256="a" * 64,
        clock=lambda: NOW,
    )
    with pytest.raises(ConnectionError) as caught:
        await missing_lookup.lookup_customer("CUS-0007")
    assert str(caught.value) == "customer lookup is unavailable"


@pytest.mark.asyncio
async def test_lookup_chunk_exact_arguments_active_match_timeout_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timeout_calls = _install_recording_timeout(monkeypatch)
    match = _retrieval_match()
    feast = _ChunkLookupFeast(match=match)
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )

    assert await service.lookup_chunk("active-index-7", "chunk-9") == match
    assert feast.lookup_calls == [("active-index-7", "chunk-9")]
    assert timeout_calls == [0.7]

    mismatch_feast = _ChunkLookupFeast(match=match)
    mismatch_service = retrieval_module.FeastRetrievalService(
        feast=mismatch_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    assert await mismatch_service.lookup_chunk("other-index", "chunk-9") is None
    assert mismatch_feast.lookup_calls == []

    missing_feast = _ActiveIndexFeast()
    missing_service = retrieval_module.FeastRetrievalService(
        feast=missing_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    with pytest.raises(ConnectionError) as caught:
        await missing_service.lookup_chunk("active-index-7", "chunk-9")
    assert str(caught.value) == "chunk lookup is unavailable"


@pytest.mark.asyncio
async def test_active_index_version_cache_boundary_and_invalid_alias_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    feast = _ActiveIndexFeast(active="active-index-7")
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    boundary_values = iter([100.0, 102.0, 102.0])
    monkeypatch.setattr(retrieval_module, "perf_counter", lambda: next(boundary_values))

    assert await service._active_index_version() == "active-index-7"
    assert await service._active_index_version() == "active-index-7"
    assert feast.active_calls == 2

    cached_feast = _ActiveIndexFeast(active="active-index-7")
    cached_service = retrieval_module.FeastRetrievalService(
        feast=cached_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )
    cached_values = iter([100.0, 101.999])
    monkeypatch.setattr(retrieval_module, "perf_counter", lambda: next(cached_values))
    assert await cached_service._active_index_version() == "active-index-7"
    assert await cached_service._active_index_version() == "active-index-7"
    assert cached_feast.active_calls == 1

    for invalid in ("", 123):
        invalid_feast = _ActiveIndexFeast(active=invalid)
        invalid_service = retrieval_module.FeastRetrievalService(
            feast=invalid_feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
        )
        with pytest.raises(retrieval_module.IndexUnavailableError) as caught:
            await invalid_service._active_index_version()
        assert str(caught.value) == "index_unavailable"


# ---------------------------------------------------------------------------
# indexing tests
# ---------------------------------------------------------------------------


def _index_version_record(
    *,
    source_name: str,
    source_sha256: str,
    document_id: str,
    category: KnowledgeCategory,
    content_sha256: str,
    version: str = "1.0.0",
    content: str = "content",
) -> KnowledgeDocumentVersion:
    return KnowledgeDocumentVersion(
        source_path=Path(source_name),
        source_sha256=source_sha256,
        document_id=document_id,
        category=category,
        version=version,
        effective_from=datetime(2025, 1, 1, tzinfo=UTC),
        effective_to=None,
        content=content,
        content_sha256=content_sha256,
    )


def test_operations_index_version_matches_literal_digest_for_full_identity() -> None:
    versions = [
        _index_version_record(
            source_name="runbook.md",
            source_sha256="3" * 64,
            document_id="customer-order-frequency-runbook",
            category=KnowledgeCategory.RUNBOOK,
            content_sha256="c" * 64,
        ),
        _index_version_record(
            source_name="metric.md",
            source_sha256="1" * 64,
            document_id="customer-order-frequency",
            category=KnowledgeCategory.METRIC_DEFINITION,
            content_sha256="a" * 64,
        ),
        _index_version_record(
            source_name="contract.md",
            source_sha256="2" * 64,
            document_id="customer-order-frequency-contract",
            category=KnowledgeCategory.DATA_CONTRACT,
            content_sha256="b" * 64,
        ),
    ]
    model_files = {"z.onnx": "5" * 64, "a.json": "4" * 64}
    assert (
        indexing_module.operations_index_version(versions, model_files=model_files)
        == "rag-d4cb17be65c71d4cb3bb1dd15e6bb2d9f7fca9156ccaf392cf141bc9572377c0"
    )


class _RecordingTokenizer:
    def __init__(self, token_ids: list[int], offsets: list[tuple[int, int]] | None = None) -> None:
        self.token_ids = list(token_ids)
        self.offsets = list(offsets or [])
        self.calls: list[tuple[object, ...]] = []

    def __call__(
        self,
        text: str,
        *,
        add_special_tokens: object,
        return_offsets_mapping: object,
    ) -> dict[str, object]:
        self.calls.append(
            ("call", text, add_special_tokens, return_offsets_mapping)
        )
        return {
            "input_ids": list(self.token_ids),
            "offset_mapping": list(self.offsets),
        }

    def encode(self, text: str, *, add_special_tokens: object) -> list[int]:
        self.calls.append(("encode", text, add_special_tokens))
        return list(self.token_ids)

    def decode(
        self,
        token_ids: list[int],
        *,
        skip_special_tokens: object,
        clean_up_tokenization_spaces: object,
    ) -> str:
        self.calls.append(
            (
                "decode",
                list(token_ids),
                skip_special_tokens,
                clean_up_tokenization_spaces,
            )
        )
        return "decoded"


def _chunk_identity(document_id: str, version: str, ordinal: int, start: int, end: int, content_sha256: str) -> str:
    payload = (
        '{"content_sha256":"' + content_sha256 + '","document_id":"' + document_id
        + '","ordinal":' + str(ordinal) + ',"token_end":' + str(end)
        + ',"token_start":' + str(start) + ',"tokenizer_revision":"' + BGE_REVISION
        + '","version":"' + version + '"}'
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_build_chunks_operations_offsets_full_fields_and_tokenizer_arguments() -> None:
    content = "".join(f"{index:02d}" for index in range(401))
    offsets = [(index * 2, index * 2 + 2) for index in range(401)]
    tokenizer = _RecordingTokenizer(list(range(401)), offsets)
    version = KnowledgeDocumentVersion(
        source_path=Path("customer-order-frequency-runbook.md"),
        source_sha256="a" * 64,
        document_id="customer-order-frequency-runbook",
        category=KnowledgeCategory.RUNBOOK,
        version="2.3.4",
        effective_from=datetime(2025, 1, 1, tzinfo=UTC),
        effective_to=datetime(2026, 1, 1, tzinfo=UTC),
        content=content,
        content_sha256=_sha(content),
    )

    chunks = indexing_module.build_chunks(
        [version],
        tokenizer=tokenizer,
        tokenizer_model=BGE_MODEL,
        tokenizer_revision=BGE_REVISION,
    )

    assert tokenizer.calls == [("call", content, False, True)]
    expected_contents = [content[0:800], content[640:802]]
    expected_hashes = [_sha(expected_contents[0]), _sha(expected_contents[1])]
    expected = [
        KnowledgeChunk(
            chunk_id=_chunk_identity(
                "customer-order-frequency-runbook", "2.3.4", 0, 0, 400, expected_hashes[0]
            ),
            source_sha256="a" * 64,
            document_id="customer-order-frequency-runbook",
            category=KnowledgeCategory.RUNBOOK,
            version="2.3.4",
            effective_from=datetime(2025, 1, 1, tzinfo=UTC),
            effective_to=datetime(2026, 1, 1, tzinfo=UTC),
            ordinal=0,
            token_start=0,
            token_end=400,
            content=expected_contents[0],
            content_sha256=expected_hashes[0],
            tokenizer_model=BGE_MODEL,
            tokenizer_revision=BGE_REVISION,
        ),
        KnowledgeChunk(
            chunk_id=_chunk_identity(
                "customer-order-frequency-runbook", "2.3.4", 1, 320, 401, expected_hashes[1]
            ),
            source_sha256="a" * 64,
            document_id="customer-order-frequency-runbook",
            category=KnowledgeCategory.RUNBOOK,
            version="2.3.4",
            effective_from=datetime(2025, 1, 1, tzinfo=UTC),
            effective_to=datetime(2026, 1, 1, tzinfo=UTC),
            ordinal=1,
            token_start=320,
            token_end=401,
            content=expected_contents[1],
            content_sha256=expected_hashes[1],
            tokenizer_model=BGE_MODEL,
            tokenizer_revision=BGE_REVISION,
        ),
    ]
    assert chunks == expected


def test_build_chunks_rejects_model_revision_and_empty_tokens_with_exact_text() -> None:
    version = KnowledgeDocumentVersion(
        source_path=Path("customer-order-frequency-runbook.md"),
        source_sha256="a" * 64,
        document_id="customer-order-frequency-runbook",
        category=KnowledgeCategory.RUNBOOK,
        version="1.0.0",
        effective_from=datetime(2025, 1, 1, tzinfo=UTC),
        effective_to=None,
        content="content",
        content_sha256=_sha("content"),
    )
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.build_chunks(
            [],
            tokenizer=object(),
            tokenizer_model="other-model",
            tokenizer_revision=BGE_REVISION,
        )
    assert str(caught.value) == "tokenizer model must be the pinned BGE model"

    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.build_chunks(
            [],
            tokenizer=object(),
            tokenizer_model=BGE_MODEL,
            tokenizer_revision="main",
        )
    assert str(caught.value) == "tokenizer revision must be an immutable SHA"

    empty_tokenizer = _RecordingTokenizer([], [])
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.build_chunks(
            [version],
            tokenizer=empty_tokenizer,
            tokenizer_model=BGE_MODEL,
            tokenizer_revision=BGE_REVISION,
        )
    assert str(caught.value) == "tokenizer produced no tokens for a document version"


def _record_text(
    *,
    document_id: str = "shipping-policy",
    category: str = "shipping",
    version: str = "1.0.0",
    effective_from: str = "2025-01-01T00:00:00Z",
    effective_to: str = "null",
    body: str = "one two three policy\n",
) -> str:
    return (
        "---\n"
        f"document_id: {document_id}\n"
        f"category: {category}\n"
        f"version: {version}\n"
        f"effective_from: {effective_from}\n"
        f"effective_to: {effective_to}\n"
        "---\n"
        f"{body}"
    )


def test_parse_record_returns_complete_version_and_normalizes_only_non_operations() -> None:
    text = _record_text(body="Cafe\u0301 one\n---\ntwo three\n")
    version = indexing_module._parse_record(
        text,
        source_path=Path("shipping.md"),
        source_sha256="f" * 64,
        expected_category=KnowledgeCategory.SHIPPING,
    )
    expected_content = "Caf\u00e9 one\n---\ntwo three\n"
    assert version == KnowledgeDocumentVersion(
        source_path=Path("shipping.md"),
        source_sha256="f" * 64,
        document_id="shipping-policy",
        category=KnowledgeCategory.SHIPPING,
        version="1.0.0",
        effective_from=datetime(2025, 1, 1, tzinfo=UTC),
        effective_to=None,
        content=expected_content,
        content_sha256=_sha(expected_content),
    )

    operations_text = _record_text(
        document_id="customer-order-frequency-runbook",
        category="runbook",
        body="Cafe\u0301 runbook\n",
    )
    operations = indexing_module._parse_record(
        operations_text,
        source_path=Path("customer-order-frequency-runbook.md"),
        source_sha256="e" * 64,
        expected_category=KnowledgeCategory.RUNBOOK,
    )
    assert operations.content == "Cafe\u0301 runbook\n"
    assert operations.content_sha256 == _sha("Cafe\u0301 runbook\n")


def test_parse_record_errors_have_exact_messages() -> None:
    path = Path("shipping.md")
    cases = [
        (
            _record_text(body="   \n"),
            "shipping.md record body is required",
        ),
        (
            _record_text(document_id="Shipping_Policy"),
            "document_id must be stable kebab-case",
        ),
        (
            _record_text(version="1.0"),
            "version must be SemVer",
        ),
        (
            _record_text(category="unknown_category"),
            "category is not allowlisted",
        ),
        (
            _record_text(category="returns"),
            "category must match the source filename",
        ),
        (
            _record_text(
                effective_from="2026-01-01T00:00:00Z",
                effective_to="2026-01-01T00:00:00Z",
            ),
            "effective window must be non-empty",
        ),
    ]
    for text, expected in cases:
        with pytest.raises(indexing_module.SourceParseError) as caught:
            indexing_module._parse_record(
                text,
                source_path=path,
                source_sha256="f" * 64,
                expected_category=KnowledgeCategory.SHIPPING,
            )
        assert str(caught.value) == expected


def test_parse_record_word_count_boundaries_are_inclusive() -> None:
    path = Path("shipping.md")
    minimum = indexing_module._parse_record(
        _record_text(body="one two three\n"),
        source_path=path,
        source_sha256="f" * 64,
        expected_category=KnowledgeCategory.SHIPPING,
        word_minimum=3,
        word_maximum=5,
    )
    assert minimum.content == "one two three\n"

    maximum = indexing_module._parse_record(
        _record_text(body="one two three four five\n"),
        source_path=path,
        source_sha256="f" * 64,
        expected_category=KnowledgeCategory.SHIPPING,
        word_minimum=3,
        word_maximum=5,
    )
    assert maximum.content == "one two three four five\n"

    for body in ("one two\n", "one two three four five six\n"):
        with pytest.raises(indexing_module.SourceParseError):
            indexing_module._parse_record(
                _record_text(body=body),
                source_path=path,
                source_sha256="f" * 64,
                expected_category=KnowledgeCategory.SHIPPING,
                word_minimum=3,
                word_maximum=5,
            )


def _write_operations_inventory(
    root: Path, contents: dict[str, bytes] | None = None
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    supplied = contents or {}
    for name in OPERATIONS_NAMES:
        (root / name).write_bytes(supplied.get(name, b"x\n"))
    return root


def test_parse_operations_sources_inventory_errors_have_exact_messages(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.parse_operations_sources(empty)
    assert (
        str(caught.value)
        == "Operations source inventory differs. Missing: "
        "customer-order-frequency-contract.md, customer-order-frequency-runbook.md, "
        "customer-order-frequency.md. Extra: ."
    )

    extra = _write_operations_inventory(tmp_path / "extra")
    (extra / "aaa.md").write_bytes(b"x\n")
    (extra / "zzz.md").write_bytes(b"x\n")
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.parse_operations_sources(extra)
    assert (
        str(caught.value)
        == "Operations source inventory differs. Missing: . Extra: aaa.md, zzz.md."
    )


def test_parse_operations_sources_file_errors_have_exact_messages(tmp_path: Path) -> None:
    bom_root = _write_operations_inventory(
        tmp_path / "bom",
        {"customer-order-frequency-contract.md": b"\xef\xbb\xbfx\n"},
    )
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.parse_operations_sources(bom_root)
    assert str(caught.value) == "customer-order-frequency-contract.md must not contain a UTF-8 BOM"

    utf8_root = _write_operations_inventory(
        tmp_path / "utf8",
        {"customer-order-frequency-contract.md": b"\xff\n"},
    )
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.parse_operations_sources(utf8_root)
    assert str(caught.value) == "customer-order-frequency-contract.md must use UTF-8"

    separator_root = _write_operations_inventory(
        tmp_path / "separator",
        {"customer-order-frequency-contract.md": b"<!-- version-separator -->\n"},
    )
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.parse_operations_sources(separator_root)
    assert (
        str(caught.value)
        == "customer-order-frequency-contract.md must contain one document version"
    )

    wrong_id = _record_text(
        document_id="other-document",
        category="data_contract",
        body="one two three\n",
    ).encode("utf-8")
    id_root = _write_operations_inventory(
        tmp_path / "document_id",
        {"customer-order-frequency-contract.md": wrong_id},
    )
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module.parse_operations_sources(id_root)
    assert (
        str(caught.value)
        == "customer-order-frequency-contract.md must declare document_id "
        "customer-order-frequency-contract"
    )


def test_source_root_validates_inventory_duplicates_and_shared_parent(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    valid = [str(root / name) for name in OPERATIONS_NAMES]
    assert indexing_module._source_root(valid) == root

    duplicate = valid + [str(root / OPERATIONS_NAMES[0])]
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module._source_root(duplicate)
    assert (
        str(caught.value)
        == "candidate build requires all eight historical source paths or the three operations paths"
    )

    wrong_names = [str(root / "one.md"), str(root / "two.md"), str(root / "three.md")]
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module._source_root(wrong_names)
    assert (
        str(caught.value)
        == "candidate build requires all eight historical source paths or the three operations paths"
    )

    split = [
        str(tmp_path / "a" / OPERATIONS_NAMES[0]),
        str(tmp_path / "a" / OPERATIONS_NAMES[1]),
        str(tmp_path / "b" / OPERATIONS_NAMES[2]),
    ]
    with pytest.raises(indexing_module.SourceParseError) as caught:
        indexing_module._source_root(split)
    assert str(caught.value) == "candidate source paths must share one source root"


@pytest.mark.asyncio
async def test_pipeline_embed_query_passes_exact_query() -> None:
    class Embedder:
        def __init__(self) -> None:
            self.queries: list[str] = []

        async def embed_query(self, query: str) -> list[float]:
            self.queries.append(query)
            return [0.5, 0.25] + [0.0] * 382

    embedder = Embedder()
    pipeline = indexing_module.RagIndexPipeline(embedder=embedder)
    result = await pipeline.embed_query("returns policy")
    assert result == [0.5, 0.25] + [0.0] * 382
    assert embedder.queries == ["returns policy"]


def test_build_candidate_report_rejects_chunk_vector_count_mismatch_exact_message() -> None:
    chunk = _feast_chunk()
    pipeline = indexing_module.RagIndexPipeline()
    with pytest.raises(indexing_module.EmbeddingValidationError) as caught:
        pipeline.build_candidate_report("candidate-7", [], [chunk], [])
    assert str(caught.value) == "embedding count does not match candidate chunks"


# ---------------------------------------------------------------------------
# MCP tests
# ---------------------------------------------------------------------------


def test_private_transport_allows_exact_private_hosts() -> None:
    transport = private_transport("demo-agent")
    assert transport.allowed_hosts == [
        "127.0.0.1",
        "127.0.0.1:*",
        "localhost",
        "localhost:*",
        "[::1]",
        "[::1]:*",
        "demo-agent",
        "demo-agent:*",
        "demo-agent.edai2.svc.cluster.local",
        "demo-agent.edai2.svc.cluster.local:*",
        "edai2-private-gateway.edai2.svc.cluster.local",
        "edai2-private-gateway.edai2.svc.cluster.local:*",
    ]


@pytest.mark.asyncio
async def test_drift_mcp_tool_forwards_exact_request_trace_and_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = _drift_hash_response()

    class FakeDriftService:
        def __init__(self) -> None:
            self.requests: list[DriftDetectRequest] = []

        async def detect(self, request: DriftDetectRequest) -> DriftDetectResponse:
            self.requests.append(request)
            return response

    fake_service = FakeDriftService()
    monkeypatch.setattr(drift_mcp, "get_drift_service", lambda: fake_service)
    log: list[tuple[str, object, object]] = []
    monkeypatch.setattr(drift_mcp, "_TRACER", _RecordingTracer(log))
    baseline = _baseline_window()
    candidate = TimeWindow(
        start=datetime(2026, 4, 11, tzinfo=UTC),
        end=datetime(2026, 4, 12, tzinfo=UTC),
    )

    result = await drift_mcp.detect_customer_order_drift(
        baseline_window=baseline,
        candidate_window=candidate,
        id="customer-007",
        feature_name="f_customer_order_frequency_7d",
    )

    assert result is response
    assert fake_service.requests == [
        DriftDetectRequest(
            id="customer-007",
            baseline_window=baseline,
            candidate_window=candidate,
            feature_name="f_customer_order_frequency_7d",
        )
    ]
    assert log == [
        ("span", "detect_customer_order_drift", None),
        ("attribute", "mcp.result_request_id", "12345678-1234-5678-1234-567812345678"),
    ]

    with pytest.raises(ValidationError):
        await drift_mcp.detect_customer_order_drift(
            baseline_window=baseline,
            candidate_window=candidate,
            id="customer-007",
            feature_name="other_feature",
        )
    assert len(fake_service.requests) == 1


def _fastmcp_name(server: object) -> object:
    if hasattr(server, "name"):
        return getattr(server, "name")
    return getattr(getattr(server, "settings"), "name")


def test_drift_mcp_create_server_uses_exact_configuration_and_output_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_calls: list[str] = []
    real_private_transport = drift_mcp.private_transport

    def recording_transport(service: str):
        service_calls.append(service)
        return real_private_transport(service)

    monkeypatch.setattr(drift_mcp, "private_transport", recording_transport)
    server = drift_mcp.create_mcp()
    assert service_calls == ["drift-agent"]
    assert _fastmcp_name(server) == "edai2-drift-mcp"
    tools = server._tool_manager._tools
    assert list(tools) == ["detect_customer_order_drift"]
    tool = tools["detect_customer_order_drift"]
    assert tool.fn_metadata.output_schema["title"] == "DriftDetectResponse"
    assert set(tool.fn_metadata.output_schema["properties"]) == {
        "request_id",
        "scope",
        "feature_name",
        "window_days",
        "baseline_window",
        "candidate_window",
        "population_size",
        "candidate_day_count",
        "baseline_mean",
        "candidate_mean",
        "psi",
        "status",
        "drift_detected",
        "feature_service_version",
        "customer_context",
        "observed_at",
        "peak_monitoring_date",
        "evidence",
        "customer_context_status",
    }


@pytest.mark.asyncio
async def test_retrieval_mcp_tool_forwards_exact_requests_trace_and_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = SearchResponse(
        request_id=UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
        index_version="index-9",
        embedding_model="BAAI/bge-small-en-v1.5",
        matches=[],
        retrieval_ms=1.5,
        abstained=True,
        reason="no_matching_policy_row",
    )

    class FakeRetrievalService:
        def __init__(self) -> None:
            self.requests: list[SearchRequest] = []

        async def search(self, request: SearchRequest) -> SearchResponse:
            self.requests.append(request)
            return response

    fake_service = FakeRetrievalService()
    monkeypatch.setattr(retrieval_mcp, "get_retrieval_service", lambda: fake_service)
    log: list[tuple[str, object, object]] = []
    monkeypatch.setattr(retrieval_mcp, "_TRACER", _RecordingTracer(log))
    effective_at = datetime(2026, 6, 1, tzinfo=UTC)

    result = await retrieval_mcp.search_ecommerce_knowledge(
        query="returns policy",
        top_k=6,
        category=KnowledgeCategory.RETURNS,
        effective_at=effective_at,
    )

    assert result == response
    assert fake_service.requests == [
        SearchRequest(
            query="returns policy",
            top_k=6,
            category=KnowledgeCategory.RETURNS,
            effective_at=effective_at,
        )
    ]
    assert log == [
        ("span", "search_ecommerce_knowledge", None),
        ("attribute", "mcp.result_request_id", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
    ]

    default_result = await retrieval_mcp.search_ecommerce_knowledge(query="returns")
    assert default_result == response
    assert fake_service.requests[1] == SearchRequest(query="returns", top_k=3)
    assert log[2:] == [
        ("span", "search_ecommerce_knowledge", None),
        ("attribute", "mcp.result_request_id", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
    ]


def test_retrieval_mcp_create_server_uses_exact_configuration_and_output_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_calls: list[str] = []
    real_private_transport = retrieval_mcp.private_transport

    def recording_transport(service: str):
        service_calls.append(service)
        return real_private_transport(service)

    monkeypatch.setattr(retrieval_mcp, "private_transport", recording_transport)
    server = retrieval_mcp.create_mcp()
    assert service_calls == ["retrieval-agent"]
    assert _fastmcp_name(server) == "edai2-retrieval-mcp"
    tools = server._tool_manager._tools
    assert list(tools) == ["search_ecommerce_knowledge"]
    tool = tools["search_ecommerce_knowledge"]
    assert tool.fn_metadata.output_schema["title"] == "SearchResponse"
    assert set(tool.fn_metadata.output_schema["properties"]) == {
        "request_id",
        "index_version",
        "embedding_model",
        "matches",
        "retrieval_ms",
        "abstained",
        "reason",
    }


# ---------------------------------------------------------------------------
# routing and section03 manifest tests
# ---------------------------------------------------------------------------


def test_comparison_dates_reads_exact_iso_dates() -> None:
    assert routing_module.comparison_dates(
        "Compare orders between 2026-04-11 and 2026-05-01 please."
    ) == (date(2026, 4, 11), date(2026, 5, 1))


def test_keyword_route_returns_exact_support_for_both_support_branches() -> None:
    strategy = routing_module.KeywordRouteStrategy()
    assert strategy.route("Explain the drift runbook.") == "support"
    assert strategy.route("Customer order frequency") == "support"


def test_manifest_reader_loads_named_repo_verifier_when_cwd_differs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    reader = section03_module.Section03ManifestReader(tmp_path / "manifest.json")
    module = reader._verifier()
    assert module.__name__ == "edai2_section03_verifier"
    assert callable(module.verify_manifest)


def test_manifest_reader_falls_back_to_cwd_verifier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    script = work / "scripts" / "generate" / "verify_section03_manifest.py"
    script.parent.mkdir(parents=True)
    script.write_text(
        "def verify_manifest(path, strict):\n"
        "    return {'path': str(path), 'strict': strict}\n",
        encoding="utf-8",
    )
    fake_file = tmp_path / "installed" / "a" / "b" / "c" / "section03_ingestion.py"
    monkeypatch.setattr(section03_module, "__file__", str(fake_file))
    monkeypatch.chdir(work)
    manifest_path = tmp_path / "manifest.json"
    reader = section03_module.Section03ManifestReader(manifest_path)

    assert reader.read_verified() == {"path": str(manifest_path), "strict": True}


def test_manifest_reader_rejects_missing_spec_or_loader_with_exact_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MissingLoaderSpec:
        loader = None

    reader = section03_module.Section03ManifestReader(Path("manifest.json"))
    monkeypatch.setattr(
        section03_module.importlib.util,
        "spec_from_file_location",
        lambda name, path: MissingLoaderSpec(),
    )
    with pytest.raises(RuntimeError) as caught:
        reader._verifier()
    assert str(caught.value) == "strict Section 03 verifier is unavailable"

    monkeypatch.setattr(
        section03_module.importlib.util,
        "spec_from_file_location",
        lambda name, path: None,
    )
    with pytest.raises(RuntimeError) as caught:
        reader._verifier()
    assert str(caught.value) == "strict Section 03 verifier is unavailable"


@pytest.mark.asyncio
async def test_retrieval_is_ready_only_after_one_search_finishes_in_time() -> None:
    feast = _SearchVerifiedFeast(outcomes=[TimeoutError(), []])
    service = retrieval_module.FeastRetrievalService(
        feast=feast, embedder=_RetrievalEmbedder(), clock=lambda: NOW
    )

    assert await service.is_ready() is False
    assert await service.is_ready() is True
    assert await service.is_ready() is True
    assert len(feast.search_calls) == 2
