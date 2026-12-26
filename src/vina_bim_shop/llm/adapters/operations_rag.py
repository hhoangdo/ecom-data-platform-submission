"""Release-scoped storage and verified retrieval for the analyst corpus."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import os
import struct
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from .feast_online import CUSTOMER_AMOUNTS, CUSTOMER_COUNTS, FeastOnline
from .feast_postgres import (
    CandidateIndexError, FeastPostgresAdapter, StaleActiveAliasError, _fetch_all, _vector_literal,
)
from ..contracts import CustomerSnapshot, IndexBuildReport, KnowledgeCitation, SearchMatch, SearchRequest
from ..indexing import BGE_REVISION, PinnedBgeEmbedder, RagIndexPipeline, _validated_vector, vector_sha256
from ..safety import CitationIntegrityError, verify_reloaded_match
from ..section03_ingestion import Section03Loader, VerifiedSection03

QUESTION = "What counts as customer order frequency, and which runbook should I consult when it changes?"
CASE_QUERIES = (
    (QUESTION, None, {"customer-order-frequency", "customer-order-frequency-runbook"}),
    ("Which placed orders count in the seven-day window?", "metric_definition", {"customer-order-frequency"}),
    ("Which runbook should I consult when order frequency changes?", "runbook", {"customer-order-frequency-runbook"}),
)
CUSTOMER_ID = "CUS-BDG-00000004"
CUSTOMER_FIELDS = ("id", "manifest_sha256", "event_timestamp", "created", "observed_at", *CUSTOMER_COUNTS, *CUSTOMER_AMOUNTS)
CHUNK_FIELDS = (
    "index_version", "chunk_id", "document_id", "category", "version", "effective_from",
    "effective_to", "source_path", "content", "content_sha256", "embedding", "observed_at",
)


def verified_bundle(path: Path, expected_hash: str | None = None) -> VerifiedSection03:
    """Verify a Section 03 bundle on disk. Raise ValueError when it is invalid or has an unexpected hash."""

    verified = Section03Loader(path).verify_only()
    if expected_hash is not None and verified.manifest_sha256 != expected_hash:
        raise ValueError("Section 03 manifest hash mismatch")
    return verified


def verified_model(settings=None) -> tuple[Path, dict[str, str]]:
    """Return the model folder and its file hashes. Raise ValueError when they differ from the recorded ones."""

    settings = os.environ if settings is None else settings
    path = Path(settings["EDAI2_EMBEDDING_MODEL_PATH"])
    receipt = json.loads(Path(settings["EDAI2_EMBEDDING_SHA256_MANIFEST"]).read_text(encoding="utf-8"))
    if receipt.get("revision") != BGE_REVISION:
        raise ValueError("Embedding snapshot revision mismatch")
    expected = receipt["files"]
    actual = {}
    for file in sorted(path.rglob("*")):
        if file.is_file():
            with file.open("rb") as stream:
                actual[file.relative_to(path).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    if not actual or actual != expected:
        raise ValueError("Embedding snapshot does not match its recorded file hashes")
    return path, actual


def embedding_config_sha256(files: dict[str, str]) -> str:
    """Return one hash that changes when any embedding model file changes."""

    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def operations_pipeline() -> tuple[RagIndexPipeline, dict[str, str]]:
    """Build the pipeline from the verified local model and return it with the model file hashes."""

    from transformers import AutoTokenizer

    model, files = verified_model()
    embedder = PinnedBgeEmbedder(model_path=model)
    tokenizer = AutoTokenizer.from_pretrained(str(model), local_files_only=True)
    return RagIndexPipeline(tokenizer=tokenizer, embedder=embedder), files


def _instant(value) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, UTC)
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value


def match_from_row(row: dict, score: float) -> SearchMatch:
    """Build a cited match from a PostgreSQL or Feast row. Times may be numbers, ISO text or datetimes."""

    citation = KnowledgeCitation(
        chunk_id=row["chunk_id"], index_version=row["index_version"], source_path=row["source_path"],
        document_id=row["document_id"], version=row["version"], category=row["category"],
        effective_from=_instant(row["effective_from"]),
        effective_to=_instant(row["effective_to"]) if row["effective_to"] is not None else None,
        content_sha256=row["content_sha256"],
    )
    return SearchMatch(content=row["content"], score=score, citation=citation)


class OperationsStore(FeastPostgresAdapter):
    """Use the same candidate tables with an explicit version on every Feast read."""

    empty_search_reason = "no_matching_knowledge"

    def __init__(self, dsn: str, feast_repo: str, *, embedding_config: str | None = None) -> None:
        super().__init__(dsn=dsn)
        self.feast_repo = feast_repo
        self.embedding_config = embedding_config

    async def is_validated(self, index_version: str) -> bool:
        """Return True for a validated index. A configured embedding hash must also match the index."""

        if self.embedding_config is None:
            return await super().is_validated(index_version)
        async with self._connection() as connection:
            rows = await _fetch_all(connection, """
                SELECT 1 FROM edai2_rag_candidate_version
                WHERE index_version = %s AND embedding_config = %s AND validation_sha256 IS NOT NULL
            """, (index_version, self.embedding_config))
        return bool(rows)

    @classmethod
    def from_environment(cls) -> OperationsStore:
        """Build a store from the PostgreSQL and Feast settings. A missing setting raises KeyError."""

        return cls(os.environ["EDAI2_POSTGRES_DSN"], os.environ["EDAI2_FEAST_REPO"])

    @asynccontextmanager
    async def _connection(self):
        from psycopg import OperationalError, ProgrammingError

        try:
            async with super()._connection() as connection:
                yield connection
        except (OperationalError, ProgrammingError) as error:
            raise ConnectionError("The RAG PostgreSQL store is unavailable") from error

    async def lookup_customer(self, customer_id: str, manifest_sha256: str) -> CustomerSnapshot | None:
        """Return the online snapshot, or None if unknown. Raise ValueError when it belongs to another manifest."""

        row = await asyncio.to_thread(lambda: FeastOnline(self.feast_repo).customer(customer_id, manifest_sha256))
        return None if row is None else CustomerSnapshot.model_validate(row)

    async def customer_lookup_ready(self) -> bool:
        """Return True after a test read of the customer view. A failed read raises instead of returning False."""

        await asyncio.to_thread(lambda: FeastOnline(self.feast_repo).customer("l04-readiness-probe", "0" * 64))
        return True

    async def chunk_lookup_ready(self, index_version: str) -> bool:
        """Return True after a test read of the chunk view. A failed read raises instead of returning False."""

        await asyncio.to_thread(lambda: FeastOnline(self.feast_repo).chunks(index_version, ["0" * 64]))
        return True

    async def candidate_rows(self, index_version: str) -> list[dict]:
        """Return every stored row of one index, ordered by chunk ID."""

        async with self._connection() as connection:
            return await _fetch_all(connection, """
                SELECT * FROM edai2_rag_candidate_feature
                WHERE index_version = %s ORDER BY chunk_id
            """, (index_version,))

    async def publish(self, index_version: str, bundle: VerifiedSection03) -> dict:
        """Store the customer rows, then copy them and the index chunks to Feast. Return the row counts."""

        with bundle.training_path.open(encoding="utf-8", newline="") as stream:
            rows = [
                {
                    "id": row["id"], "manifest_sha256": bundle.manifest_sha256,
                    "event_timestamp": _instant(row["event_timestamp"]),
                    "created": _instant(row["created"]),
                    "observed_at": _instant(row["event_timestamp"]),
                    **{field: int(row[field]) for field in CUSTOMER_COUNTS},
                    **{field: float(row[field]) for field in CUSTOMER_AMOUNTS},
                }
                for row in csv.DictReader(stream)
            ]
        chunks = await self.candidate_rows(index_version)
        if not chunks:
            raise CandidateIndexError("Feast publication requires a stored candidate")
        async with self._connection() as connection:
            async with connection.transaction():
                await connection.execute("SELECT pg_advisory_xact_lock(hashtextextended('edai2-rag-customer', 0))")
                existing = await _fetch_all(connection, "SELECT DISTINCT manifest_sha256 FROM edai2_rag_customer_snapshot", None)
                if existing and {row["manifest_sha256"] for row in existing} != {bundle.manifest_sha256}:
                    raise CandidateIndexError("The isolated customer store already uses another verified bundle")
                columns = ", ".join(CUSTOMER_FIELDS)
                placeholders = ", ".join(["%s"] * len(CUSTOMER_FIELDS))
                async with connection.cursor() as cursor:
                    await cursor.executemany(
                        f"INSERT INTO edai2_rag_customer_snapshot ({columns}) VALUES ({placeholders}) ON CONFLICT (id) DO NOTHING",
                        [tuple(row[field] for field in CUSTOMER_FIELDS) for row in rows],
                    )
                stored = await _fetch_all(connection, f"SELECT {columns} FROM edai2_rag_customer_snapshot ORDER BY id", None)
                if stored != sorted(rows, key=lambda row: row["id"]):
                    raise CandidateIndexError("Stored customer projection differs from the verified manifest")
        online_chunks = [{field: row[field] for field in CHUNK_FIELDS} for row in chunks]
        for row in online_chunks:
            row["effective_from"] = row["effective_from"].isoformat()
            row["effective_to"] = row["effective_to"].isoformat() if row["effective_to"] else None
        await asyncio.to_thread(lambda: FeastOnline(self.feast_repo).publish(online_chunks, stored))
        return {"chunk_count": len(chunks), "customer_count": len(stored), "manifest_sha256": bundle.manifest_sha256}

    async def search_verified_index(
        self, index_version: str, vector, *, top_k: int, category: str | None, effective_at: datetime,
    ) -> list[SearchMatch]:
        """Rank the passages in effect at the given time and check each one against the online store."""

        query = _vector_literal(_validated_vector(vector))
        async with self._connection() as connection:
            ranked = await _fetch_all(connection, """
                SELECT *, embedding::vector <=> %s::vector AS distance
                FROM edai2_rag_candidate_feature
                WHERE index_version = %s AND (%s::text IS NULL OR category = %s)
                  AND effective_from <= %s AND (effective_to IS NULL OR %s < effective_to)
                ORDER BY distance, chunk_id LIMIT %s
            """, (query, index_version, category, category, effective_at, effective_at, top_k))
        return await self.check_online_rows(index_version, ranked)

    async def check_online_rows(self, index_version: str, rows: list[dict]) -> list[SearchMatch]:
        """Return rows as matches. Raise CitationIntegrityError when the online text, citation or vector differs."""

        online = await asyncio.to_thread(
            lambda: FeastOnline(self.feast_repo).chunks(index_version, [row["chunk_id"] for row in rows])
        ) if rows else {}
        matches = []
        for row in rows:
            match = match_from_row(row, 1.0 - float(row.get("distance", 0.0)))
            loaded = online.get(row["chunk_id"])
            try:
                reloaded = match_from_row(loaded, match.score) if loaded else None
            except (KeyError, ValueError, TypeError) as error:
                raise CitationIntegrityError("invalid_feast_chunk") from error
            verify_reloaded_match(match, reloaded)
            try:
                loaded_hash = vector_sha256(loaded["embedding"])
            except (KeyError, ValueError, TypeError, struct.error) as error:
                raise CitationIntegrityError("invalid_feast_embedding") from error
            if loaded_hash != row["embedding_sha256"]:
                raise CitationIntegrityError("embedding_sha256_mismatch")
            matches.append(match)
        return matches

    async def get_verified_chunk(self, *, chunk_id: str, content_sha256: str) -> SearchMatch | None:
        """Return the active passage with this ID and content hash if it is in effect now, otherwise None."""

        index_version = await self.active_version()
        if index_version is None or not await self.is_validated(index_version):
            return None
        async with self._connection() as connection:
            rows = await _fetch_all(connection, """
                SELECT * FROM edai2_rag_candidate_feature
                WHERE index_version = %s AND chunk_id = %s AND content_sha256 = %s
                  AND effective_from <= CURRENT_TIMESTAMP
                  AND (effective_to IS NULL OR CURRENT_TIMESTAMP < effective_to)
            """, (index_version, chunk_id, content_sha256))
        matches = await self.check_online_rows(index_version, rows)
        return matches[0] if matches else None

    async def lookup_chunk(self, index_version: str, chunk_id: str) -> SearchMatch | None:
        """Return a passage in effect now, or None when it is missing or the given index is not active."""

        async with self._connection() as connection:
            rows = await _fetch_all(connection, """
                SELECT chunk.* FROM edai2_rag_candidate_feature AS chunk
                JOIN edai2_rag_active_alias AS active ON active.index_version = chunk.index_version
                WHERE active.alias_name = 'active' AND chunk.index_version = %s AND chunk.chunk_id = %s
                  AND effective_from <= CURRENT_TIMESTAMP
                  AND (effective_to IS NULL OR CURRENT_TIMESTAMP < effective_to)
            """, (index_version, chunk_id))
        matches = await self.check_online_rows(index_version, rows)
        return matches[0] if matches else None

    async def validate_release(self, report: IndexBuildReport) -> list[SearchMatch]:
        """Compare the stored and online rows with the build report. Raise an error on any difference."""

        rows = await self.candidate_rows(report.index_version)
        content_hashes = {row["chunk_id"]: row["content_sha256"] for row in rows}
        vector_hashes = {row["chunk_id"]: vector_sha256(row["embedding"]) for row in rows}
        if content_hashes != report.chunk_content_sha256 or vector_hashes != report.embedding_sha256:
            raise CandidateIndexError("Candidate rows do not match the build report")
        return await self.check_online_rows(report.index_version, rows)

    async def cases(self, index_version: str, embedder, effective_at: datetime) -> list[dict]:
        """Run the fixed test questions and report whether each one found all its expected documents."""

        comparisons = []
        for query, category, expected in CASE_QUERIES:
            request = SearchRequest(query=query, category=category, effective_at=effective_at)
            vector = await embedder.embed_query(query)
            results = await self.search_verified_index(
                index_version, vector, top_k=request.top_k, category=category, effective_at=effective_at,
            )
            observed = {match.citation.document_id for match in results}
            comparisons.append({
                "request": request.model_dump(mode="json"), "expected": sorted(expected),
                "passed": expected <= observed,
                "abstained": not results,
                "reason": self.empty_search_reason if not results else None,
                "matches": [match.model_dump(mode="json") for match in results],
            })
        return comparisons

    async def customer_examples(self, bundle: VerifiedSection03) -> dict:
        """Read one known and one unknown customer online, as evidence for both outcomes."""

        def read():
            """Do both blocking Feast reads in one worker thread."""

            store = FeastOnline(self.feast_repo)
            return {
                "known": store.customer(CUSTOMER_ID, bundle.manifest_sha256),
                "unknown": store.customer("CUS-L02-UNKNOWN", bundle.manifest_sha256),
            }

        return await asyncio.to_thread(read)

    async def record_governance(self, run_id: str, index: str, validation_sha: str) -> None:
        """Record the governance run and mark its index as validated. Reusing a run ID for other values raises."""

        async with self._connection() as connection:
            async with connection.transaction():
                records = await _fetch_all(connection, """
                    INSERT INTO edai2_rag_governance VALUES (%s, %s, %s)
                    ON CONFLICT (run_id) DO UPDATE SET run_id = EXCLUDED.run_id
                    WHERE edai2_rag_governance.index_version = EXCLUDED.index_version
                      AND edai2_rag_governance.validation_sha256 = EXCLUDED.validation_sha256
                    RETURNING run_id
                """, (run_id, index, validation_sha))
                if not records:
                    raise CandidateIndexError("Governance run already names a different validation")
                await connection.execute("""
                    UPDATE edai2_rag_candidate_version
                    SET validation_sha256 = %s, validated_at = CURRENT_TIMESTAMP
                    WHERE index_version = %s AND validation_sha256 IS NULL
                """, (validation_sha, index))

    async def publish_active_if_current(self, index: str, run_id: str, publish) -> dict:
        """Run publish while the active index is locked. Raise when another index or run is active."""

        async with self._connection() as connection:
            async with connection.transaction():
                rows = await _fetch_all(connection, """
                    SELECT index_version, activation_run_id FROM edai2_rag_active_alias WHERE alias_name = 'active' FOR SHARE
                """, None)
                if rows[0] != {"index_version": index, "activation_run_id": run_id}:
                    raise StaleActiveAliasError("The catalog retry names a superseded index")
                return await asyncio.to_thread(publish)

    async def activate(self, run_id: str, index: str, expected: str | None) -> None:
        """Make a governed index active if the expected one still is. Repeating a completed run changes nothing."""

        async with self._connection() as connection:
            async with connection.transaction():
                rows = await _fetch_all(connection, """
                    SELECT index_version, activation_run_id FROM edai2_rag_active_alias WHERE alias_name = 'active' FOR UPDATE
                """, None)
                current = rows[0]["index_version"]
                completed = await _fetch_all(connection, """
                    SELECT index_version, previous_index_version FROM edai2_rag_activation WHERE run_id = %s
                """, (run_id,))
                if completed and completed[0] == {"index_version": index, "previous_index_version": expected} and rows[0] == {"index_version": index, "activation_run_id": run_id}:
                    return
                if completed or current != expected:
                    raise StaleActiveAliasError(f"Active index expected {expected!r}; observed {current!r}")
                eligible = await _fetch_all(connection, """
                    SELECT COUNT(DISTINCT document_id) = 3 AS complete
                    FROM edai2_rag_candidate_feature WHERE index_version = %s
                    AND effective_from <= CURRENT_TIMESTAMP
                    AND (effective_to IS NULL OR CURRENT_TIMESTAMP < effective_to)
                """, (index,))
                governed = await _fetch_all(connection, """
                    SELECT 1 FROM edai2_rag_governance g
                    JOIN edai2_rag_candidate_version c USING (index_version)
                    WHERE g.run_id = %s AND g.index_version = %s AND c.validation_sha256 IS NOT NULL
                """, (run_id, index))
                if not governed or not eligible[0]["complete"]:
                    raise CandidateIndexError("Activation requires verified governance and three eligible documents")
                await connection.execute("INSERT INTO edai2_rag_activation VALUES (%s, %s, %s)", (run_id, index, expected))
                await connection.execute(
                    "UPDATE edai2_rag_active_alias SET index_version = %s, activation_run_id = %s, updated_at = CURRENT_TIMESTAMP WHERE alias_name = 'active'",
                    (index, run_id),
                )
