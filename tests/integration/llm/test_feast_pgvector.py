from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings, strategies as st

from vina_bim_shop.llm.adapters.feast_postgres import (
    CandidateIndexError,
    FeastPostgresAdapter,
    StaleActiveAliasError,
)
from vina_bim_shop.llm.contracts import (
    IndexBuildReport,
    KnowledgeCategory,
    KnowledgeChunk,
    KnowledgeDocumentVersion,
)


REPO_ROOT = Path(__file__).resolve().parents[3]
EXTENSIONS_SQL = REPO_ROOT / "infra/postgres/edai2/001_extensions.sql"
INDEX_SQL = REPO_ROOT / "infra/postgres/edai2/002_knowledge_index.sql"


def _version() -> KnowledgeDocumentVersion:
    content = "Returns are accepted within thirty days."
    return KnowledgeDocumentVersion(
        source_path=Path("returns.md"),
        source_sha256="a" * 64,
        document_id="returns-policy",
        category=KnowledgeCategory.RETURNS,
        version="1.0.0",
        effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        effective_to=None,
        content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
    )


def _chunk(chunk_id: str = "b" * 64, content: str = "Returns are accepted.") -> KnowledgeChunk:
    return KnowledgeChunk(
        chunk_id=chunk_id,
        source_sha256="a" * 64,
        document_id="returns-policy",
        category=KnowledgeCategory.RETURNS,
        version="1.0.0",
        effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        effective_to=None,
        ordinal=0,
        token_start=0,
        token_end=3,
        content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        tokenizer_model="BAAI/bge-small-en-v1.5",
        tokenizer_revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    )


def _report(chunk: KnowledgeChunk) -> IndexBuildReport:
    return IndexBuildReport(
        index_version="candidate-1",
        candidate_label="ci-bootstrap",
        document_count=8,
        document_version_count=9,
        chunk_count=1,
        embedding_dimension=384,
        source_sha256={"returns.md": "a" * 64},
        version_content_sha256={"returns-policy@1.0.0": "c" * 64},
        chunk_content_sha256={chunk.chunk_id: chunk.content_sha256},
        embedding_sha256={chunk.chunk_id: "d" * 64},
        embedding_model="BAAI/bge-small-en-v1.5",
        embedding_revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        tokenizer_model="BAAI/bge-small-en-v1.5",
        tokenizer_revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    )


class RecordingCursor:
    def __init__(self, connection: "RecordingConnection") -> None:
        self.connection = connection

    async def fetchall(self) -> list[dict[str, Any]]:
        return self.connection.rows.pop(0) if self.connection.rows else []


class RecordingTransaction:
    def __init__(self, connection: "RecordingConnection") -> None:
        self.connection = connection

    async def __aenter__(self) -> None:
        self.connection.transaction_count += 1

    async def __aexit__(self, *_args: object) -> None:
        return None


class RecordingConnection:
    def __init__(self, rows: list[list[dict[str, Any]]] | None = None) -> None:
        self.rows = rows or []
        self.statements: list[tuple[str, tuple[object, ...] | None]] = []
        self.transaction_count = 0

    def transaction(self) -> RecordingTransaction:
        return RecordingTransaction(self)

    async def execute(
        self, sql: str, parameters: tuple[object, ...] | None = None
    ) -> RecordingCursor:
        self.statements.append((sql, parameters))
        return RecordingCursor(self)

    async def close(self) -> None:
        return None


@pytest.mark.asyncio
@settings(max_examples=10, deadline=None)
@given(replays=st.integers(min_value=1, max_value=5))
async def test_candidate_replay_keeps_keys_digests_and_active_pointer(replays):
    """Run the writer's immutable INSERTs against an isolated SQL fixture."""
    from vina_bim_shop.llm.indexing import vector_sha256

    version, chunk = _version(), _chunk()
    vector = [1.0] + [0.0] * 383
    report = _report(chunk).model_copy(update={
        "candidate_label": "operations", "document_count": 3, "document_version_count": 3,
        "embedding_sha256": {chunk.chunk_id: vector_sha256(vector)},
    })
    with closing(sqlite3.connect(":memory:")) as database:
        database.row_factory = sqlite3.Row
        database.executescript("""
            CREATE TABLE edai2_rag_candidate_version (index_version PRIMARY KEY, candidate_sha256, document_count,
                document_version_count, chunk_count, embedding_dimension, embedding_config);
            CREATE TABLE edai2_rag_source (source_sha256 PRIMARY KEY, source_path);
            CREATE TABLE edai2_rag_document_version (document_id, version, source_sha256, category,
                effective_from, effective_to, content, content_sha256, PRIMARY KEY(document_id, version));
            CREATE TABLE edai2_rag_chunk (chunk_id PRIMARY KEY, document_id, version, source_sha256, category,
                effective_from, effective_to, ordinal, token_start, token_end, content, content_sha256,
                tokenizer_model, tokenizer_revision);
            CREATE TABLE edai2_rag_embedding (chunk_id, embedding, embedding_sha256, embedding_model,
                embedding_revision, embedding_config, PRIMARY KEY(chunk_id, embedding_config));
            CREATE TABLE edai2_rag_candidate_chunk (index_version, chunk_id, PRIMARY KEY(index_version, chunk_id));
            CREATE TABLE edai2_rag_active_alias (index_version PRIMARY KEY);
            INSERT INTO edai2_rag_active_alias VALUES ('previous-index');
            CREATE TABLE edai2_rag_activation_event (event_id PRIMARY KEY);
            CREATE VIEW edai2_rag_candidate_feature AS
                SELECT m.index_version, m.chunk_id, c.content, c.content_sha256, e.embedding FROM edai2_rag_candidate_chunk m
                JOIN edai2_rag_chunk c USING (chunk_id) JOIN edai2_rag_embedding e USING (chunk_id);
        """)

        class Cursor:
            def __init__(self, cursor):
                self.cursor = cursor

            async def fetchall(self):
                return [dict(row) | ({"embedding": json.loads(row["embedding"])} if "embedding" in row.keys() else {})
                        for row in self.cursor.fetchall()]

        class Connection:
            @asynccontextmanager
            async def transaction(self):
                with database:
                    yield

            async def execute(self, sql, parameters=None):
                if "pg_advisory_xact_lock" in sql:
                    return None  # This fixture runs a single worker.
                values = tuple(value.isoformat() if isinstance(value, datetime) else value for value in parameters or ())
                return Cursor(database.execute(sql.replace("%s", "?").replace("::vector", ""), values))

            async def close(self):
                pass

        adapter = FeastPostgresAdapter(connection_factory=Connection)

        async def write(candidate):
            await adapter.upsert_candidate(index_version=candidate.index_version, versions=[version], chunks=[chunk],
                                           vectors=[vector], report=candidate)

        await write(report)
        original = tuple(database.iterdump())
        for _ in range(replays):
            await write(report)
            assert tuple(database.iterdump()) == original
        with pytest.raises(CandidateIndexError, match="duplicate candidate"):
            await write(report.model_copy(update={"source_sha256": {"returns.md": "f" * 64}}))
        assert tuple(database.iterdump()) == original
        assert database.execute("SELECT index_version FROM edai2_rag_active_alias").fetchone()[0] == "previous-index"
        assert database.execute("SELECT count(*) FROM edai2_rag_activation_event").fetchone()[0] == 0


def test_migrations_own_pgvector_immutable_candidates_and_exact_scan() -> None:
    extension_sql = EXTENSIONS_SQL.read_text(encoding="utf-8")
    index_sql = INDEX_SQL.read_text(encoding="utf-8")
    combined = f"{extension_sql}\n{index_sql}".lower()

    assert "create extension if not exists vector" in combined
    assert "embedding vector(384)" in combined
    for table_name in [
        "edai2_rag_source",
        "edai2_rag_document_version",
        "edai2_rag_chunk",
        "edai2_rag_embedding",
        "edai2_rag_candidate_version",
        "edai2_rag_candidate_chunk",
        "edai2_rag_active_alias",
    ]:
        assert table_name in combined
    assert "btree" in combined
    assert "prevent_mutation" in combined
    assert "hnsw" not in combined
    assert "ivfflat" not in combined


@pytest.mark.asyncio
async def test_candidate_write_is_transactional_idempotent_and_rejects_bad_vectors() -> None:
    connection = RecordingConnection()
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)
    version = _version()
    chunk = _chunk()

    await adapter.upsert_candidate(
        index_version="candidate-1",
        versions=[version],
        chunks=[chunk],
        vectors=[[1.0] + [0.0] * 383],
        report=_report(chunk),
    )

    assert connection.transaction_count == 1
    statements = "\n".join(sql for sql, _params in connection.statements).lower()
    assert "insert into edai2_rag_candidate_version" in statements
    assert "insert into edai2_rag_embedding" in statements
    assert "on conflict" in statements
    candidate_digest = hashlib.sha256(
        json.dumps(_report(chunk).model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    parameters = [parameters for _, parameters in connection.statements]
    assert parameters == [
        ("candidate-1",),
        ("candidate-1", candidate_digest, 8, 9, 1, 384, "legacy"),
        ("returns-policy", "1.0.0"),
        ("a" * 64, "returns.md"),
        (
            "returns-policy", "1.0.0", "a" * 64, "returns", version.effective_from,
            None, version.content, version.content_sha256,
        ),
        (
            chunk.chunk_id, "returns-policy", "1.0.0", "a" * 64, "returns",
            chunk.effective_from, None, 0, 0, 3, chunk.content, chunk.content_sha256,
            "BAAI/bge-small-en-v1.5", "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        ),
        (
            chunk.chunk_id, "[1," + ",".join("0" for _ in range(383)) + "]", "d" * 64,
            "BAAI/bge-small-en-v1.5", "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", "legacy",
        ),
        ("candidate-1", chunk.chunk_id),
    ]

    with pytest.raises(CandidateIndexError, match="length 384"):
        await adapter.upsert_candidate(
            index_version="candidate-1",
            versions=[version],
            chunks=[chunk],
            vectors=[[1.0]],
            report=_report(chunk),
        )


@pytest.mark.asyncio
async def test_candidate_write_rejects_a_duplicate_document_version_with_new_content() -> None:
    connection = RecordingConnection(
        rows=[
            [],
            [{"source_sha256": "f" * 64, "content_sha256": "f" * 64}],
        ]
    )
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)
    version = _version()
    chunk = _chunk()

    with pytest.raises(CandidateIndexError, match="duplicate document version"):
        await adapter.upsert_candidate(
            index_version="candidate-1",
            versions=[version],
            chunks=[chunk],
            vectors=[[1.0] + [0.0] * 383],
            report=_report(chunk),
        )


@pytest.mark.asyncio
async def test_candidate_write_rejects_matching_source_with_changed_immutable_content() -> None:
    version = _version()
    chunk = _chunk()
    connection = RecordingConnection(
        rows=[
            [],
            [{"source_sha256": version.source_sha256, "content_sha256": "f" * 64}],
        ]
    )
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)

    with pytest.raises(CandidateIndexError, match="duplicate document version"):
        await adapter.upsert_candidate(
            index_version="candidate-1",
            versions=[version],
            chunks=[chunk],
            vectors=[[1.0] + [0.0] * 383],
            report=_report(chunk),
        )


@pytest.mark.asyncio
async def test_candidate_complete_requires_every_declared_member_embedding() -> None:
    connection = RecordingConnection(rows=[[{"complete": False}]])
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)

    assert await adapter.candidate_complete("candidate-1") is False

    query = connection.statements[0][0].lower()
    assert "candidate.chunk_count" in query
    assert "count(member.chunk_id)" in query
    assert "count(embedding.chunk_id)" in query
    assert "vector_dims(embedding.embedding) = 384" in query


@pytest.mark.asyncio
async def test_get_verified_chunk_requires_active_candidate_membership_and_exact_hash(
) -> None:
    chunk_id = "b" * 64
    content_sha256 = "c" * 64
    connection = RecordingConnection(
        rows=[
            [
                {
                    "chunk_id": chunk_id,
                    "document_id": "returns-policy",
                    "category": "returns",
                    "version": "1.0.0",
                    "effective_from": datetime(2025, 1, 1, tzinfo=timezone.utc),
                    "effective_to": None,
                    "content": "Returns are accepted within thirty days.",
                    "content_sha256": content_sha256,
                }
            ]
        ]
    )
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)

    match = await adapter.get_verified_chunk(
        chunk_id=chunk_id,
        content_sha256=content_sha256,
    )

    assert match is not None
    assert match.content == "Returns are accepted within thirty days."
    assert match.score == 1.0
    assert match.citation.chunk_id == chunk_id
    assert match.citation.document_id == "returns-policy"
    assert match.citation.content_sha256 == content_sha256
    query, parameters = connection.statements[0]
    normalized_query = query.lower()
    assert "from edai2_rag_active_alias alias" in normalized_query
    assert "join edai2_rag_candidate_chunk candidate" in normalized_query
    assert "chunk.chunk_id = %s" in normalized_query
    assert "chunk.content_sha256 = %s" in normalized_query
    assert "order by" not in normalized_query
    assert "<=>" not in normalized_query
    assert parameters == (chunk_id, content_sha256)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "chunk_id", "content_sha256"),
    [
        ("missing", "f" * 64, "c" * 64),
        ("inactive", "b" * 64, "c" * 64),
        ("hash-mismatched", "b" * 64, "f" * 64),
    ],
)
async def test_get_verified_chunk_returns_none_without_an_active_exact_match(
    case: str,
    chunk_id: str,
    content_sha256: str,
) -> None:
    connection = RecordingConnection(rows=[[]])
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)

    assert await adapter.get_verified_chunk(
        chunk_id=chunk_id,
        content_sha256=content_sha256,
    ) is None, case


@pytest.mark.asyncio
async def test_exact_query_filters_before_rank_and_keeps_chunk_id_ties_stable() -> None:
    rows = [
        [
            {
                "chunk_id": "b" * 64,
                "document_id": "returns-policy",
                "category": "returns",
                "version": "1.0.0",
                "effective_from": datetime(2025, 1, 1, tzinfo=timezone.utc),
                "effective_to": None,
                "content": "Second stable tie.",
                "content_sha256": "b" * 64,
                "cosine_distance": 0.25,
            },
            {
                "chunk_id": "a" * 64,
                "document_id": "returns-policy",
                "category": "returns",
                "version": "1.0.0",
                "effective_from": datetime(2025, 1, 1, tzinfo=timezone.utc),
                "effective_to": None,
                "content": "First stable tie.",
                "content_sha256": "a" * 64,
                "cosine_distance": 0.25,
            },
        ],
        [
            {
                "chunk_id": "a" * 64,
                "document_id": "returns-policy",
                "category": "returns",
                "version": "1.0.0",
                "effective_from": datetime(2025, 1, 1, tzinfo=timezone.utc),
                "effective_to": None,
                "content": "First stable tie.",
                "content_sha256": "a" * 64,
                "cosine_distance": 0.25,
            },
            {
                "chunk_id": "b" * 64,
                "document_id": "returns-policy",
                "category": "returns",
                "version": "1.0.0",
                "effective_from": datetime(2025, 1, 1, tzinfo=timezone.utc),
                "effective_to": None,
                "content": "Second stable tie.",
                "content_sha256": "b" * 64,
                "cosine_distance": 0.25,
            },
        ],
    ]
    connection = RecordingConnection(rows=rows)
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)
    vector = [1.0] + [0.0] * 383
    effective_at = datetime(2026, 1, 1, tzinfo=timezone.utc)

    direct = await adapter.search_documents(
        vector, top_k=2, category="returns", effective_at=effective_at
    )
    feast = await adapter.search_documents_via_feast(
        vector, top_k=2, category="returns", effective_at=effective_at
    )

    assert [match.citation.chunk_id for match in direct] == ["a" * 64, "b" * 64]
    assert direct == feast
    assert all(match.score == 0.75 for match in direct)
    query = connection.statements[0][0].lower()
    assert query.index("where") < query.index("order by")
    assert "embedding <=> %s::vector" in query
    assert "order by embedding.embedding <=> %s::vector, chunk.chunk_id" in query
    assert "effective_from <= %s" in query
    assert "chunk.effective_to is null or %s < chunk.effective_to" in query


@pytest.mark.asyncio
async def test_compare_and_swap_rejects_a_stale_alias() -> None:
    connection = RecordingConnection(rows=[[], [{"index_version": "candidate-2"}]])
    adapter = FeastPostgresAdapter(connection_factory=lambda: connection)

    with pytest.raises(StaleActiveAliasError):
        await adapter.compare_and_swap_active("candidate-0", "candidate-1")
    assert await adapter.compare_and_swap_active("candidate-1", "candidate-2") == "candidate-2"
