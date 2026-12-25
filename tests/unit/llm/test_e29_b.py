"""Offline tests for the operations RAG runtime and index DAG using fakes only."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import types
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from e29_fakes import fresh_import, import_real


def _runtime():
    return import_real("vina_bim_shop.orchestration.operations_rag_runtime")


def _rag_orchestration():
    return import_real("vina_bim_shop.orchestration.rag_index_pipeline")


def _make_version(
    path: Path,
    *,
    content: str,
    document_id: str,
    category: str = "metric_definition",
    version: str = "1.0.0",
    source_sha256: str | None = None,
    effective_from: datetime = datetime(2025, 1, 1, tzinfo=UTC),
    effective_to: datetime | None = None,
):
    contracts = import_real("vina_bim_shop.llm.contracts")
    return contracts.KnowledgeDocumentVersion(
        source_path=path,
        source_sha256=(
            source_sha256
            if source_sha256 is not None
            else hashlib.sha256(content.encode("utf-8")).hexdigest()
        ),
        document_id=document_id,
        category=category,
        version=version,
        effective_from=effective_from,
        effective_to=effective_to,
        content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
    )


def _version_payload(
    path: Path,
    *,
    content: str,
    document_id: str,
    category: str = "metric_definition",
    version: str = "1.0.0",
    source_sha256: str | None = None,
    effective_from: str = "2025-01-01T00:00:00Z",
    effective_to: str | None = None,
) -> dict[str, object]:
    return {
        "source_path": str(path),
        "source_sha256": (
            source_sha256
            if source_sha256 is not None
            else hashlib.sha256(content.encode("utf-8")).hexdigest()
        ),
        "document_id": document_id,
        "category": category,
        "version": version,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "content": content,
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
    }


def _make_chunk(
    chunk_id: str,
    *,
    document_id: str,
    content: str,
    ordinal: int = 0,
    token_start: int = 0,
    token_end: int = 5,
    source_sha256: str = "a" * 64,
    category: str = "metric_definition",
    version: str = "1.0.0",
    effective_from: datetime = datetime(2025, 1, 1, tzinfo=UTC),
    effective_to: datetime | None = None,
):
    contracts = import_real("vina_bim_shop.llm.contracts")
    return contracts.KnowledgeChunk(
        chunk_id=chunk_id,
        source_sha256=source_sha256,
        document_id=document_id,
        category=category,
        version=version,
        effective_from=effective_from,
        effective_to=effective_to,
        ordinal=ordinal,
        token_start=token_start,
        token_end=token_end,
        content=content,
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        tokenizer_model="BAAI/bge-small-en-v1.5",
        tokenizer_revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    )


def _chunk_payload(
    chunk_id: str,
    *,
    document_id: str,
    content: str,
    ordinal: int = 0,
    token_start: int = 0,
    token_end: int = 5,
    source_sha256: str = "a" * 64,
    category: str = "metric_definition",
    version: str = "1.0.0",
    effective_from: str = "2025-01-01T00:00:00Z",
    effective_to: str | None = None,
) -> dict[str, object]:
    return {
        "chunk_id": chunk_id,
        "source_sha256": source_sha256,
        "document_id": document_id,
        "category": category,
        "version": version,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "ordinal": ordinal,
        "token_start": token_start,
        "token_end": token_end,
        "content": content,
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "tokenizer_model": "BAAI/bge-small-en-v1.5",
        "tokenizer_revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    }


def _report_payload(
    index_version: str,
    *,
    chunk_count: int = 2,
    embedding_config_sha256: str | None = "e" * 64,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "index_version": index_version,
        "candidate_label": "operations",
        "document_count": 3,
        "document_version_count": 3,
        "chunk_count": chunk_count,
        "embedding_dimension": 384,
        "source_sha256": {
            "customer-order-frequency.md": "1" * 64,
            "customer-order-frequency-contract.md": "2" * 64,
            "customer-order-frequency-runbook.md": "3" * 64,
        },
        "version_content_sha256": {
            "customer-order-frequency@1.0.0": "4" * 64,
            "customer-order-frequency-contract@1.0.0": "5" * 64,
            "customer-order-frequency-runbook@1.0.0": "6" * 64,
        },
        "chunk_content_sha256": {
            "c" * 64: "7" * 64,
            "d" * 64: "8" * 64,
        },
        "embedding_sha256": {
            "c" * 64: "9" * 64,
            "d" * 64: "0" * 64,
        },
        "embedding_model": "BAAI/bge-small-en-v1.5",
        "embedding_revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "tokenizer_model": "BAAI/bge-small-en-v1.5",
        "tokenizer_revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    }
    if embedding_config_sha256 is not None:
        payload["embedding_config_sha256"] = embedding_config_sha256
    return payload


def _run_config(
    tmp_path: Path,
    *,
    promote: bool = False,
    expected_index_version: str | None = None,
    expected_active_version: str | None = None,
):
    config_cls = _rag_orchestration().OperationsRunConfig
    return config_cls(
        source_root=tmp_path / "sources",
        section03_manifest=tmp_path / "manifest.json",
        section03_manifest_sha256="b" * 64,
        handoff_root=tmp_path / "handoffs",
        evidence_root=tmp_path / "evidence",
        promote=promote,
        expected_index_version=expected_index_version,
        expected_active_version=expected_active_version,
    )


def _standard_versions(root: Path, *, effective_to: datetime | None = None):
    files = (
        ("customer-order-frequency.md", "metric_definition", "Metric content\n"),
        ("customer-order-frequency-contract.md", "data_contract", "Contract content\n"),
        ("customer-order-frequency-runbook.md", "runbook", "Runbook content\n"),
    )
    versions = []
    for name, category, content in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
        versions.append(
            _make_version(
                path,
                content=content,
                document_id=name.removesuffix(".md"),
                category=category,
                effective_to=effective_to,
            )
        )
    return versions


def _standard_chunks():
    chunks = [
        _make_chunk("c" * 64, document_id="customer-order-frequency", content="First chunk", token_end=5),
        _make_chunk("d" * 64, document_id="customer-order-frequency-runbook", content="Second chunk", ordinal=1, token_start=5, token_end=9),
    ]
    payloads = [
        _chunk_payload("c" * 64, document_id="customer-order-frequency", content="First chunk", token_end=5),
        _chunk_payload("d" * 64, document_id="customer-order-frequency-runbook", content="Second chunk", ordinal=1, token_start=5, token_end=9),
    ]
    return chunks, payloads


# ---- _save ----------------------------------------------------------------


def test_save_writes_sorted_json_and_leaves_no_draft(tmp_path: Path) -> None:
    runtime = _runtime()
    target = tmp_path / "nested" / "deeper" / "report.json"
    runtime._save(
        target,
        {"z": 1, "a": "value", "when": datetime(2026, 1, 2, 3, 4, tzinfo=UTC)},
    )
    assert target.read_text(encoding="utf-8") == (
        '{\n  "a": "value",\n  "when": "2026-01-02 03:04:00+00:00",\n  "z": 1\n}\n'
    )
    assert [path.name for path in target.parent.iterdir()] == ["report.json"]


def test_save_reuses_existing_parent_and_replaces_previous_content(tmp_path: Path) -> None:
    runtime = _runtime()
    target = tmp_path / "report.json"
    target.write_bytes(b"old")
    runtime._save(target, {"b": 2, "a": 1})
    assert target.read_text(encoding="utf-8") == '{\n  "a": 1,\n  "b": 2\n}\n'
    assert [path.name for path in tmp_path.iterdir()] == ["report.json"]


# ---- _execute: parse_sources ---------------------------------------------


@pytest.mark.asyncio
async def test_execute_parse_sources_copies_sources_and_updates_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = _standard_versions(tmp_path / "sources")
    config = _run_config(tmp_path)
    model_files = {"model.bin": "a" * 64, "tokenizer.json": "b" * 64}
    expected_index = "rag-" + "1" * 64

    parse_calls = []
    verified_calls = []
    index_calls = []

    def fake_parse_operations_sources(source_root):
        parse_calls.append(source_root)
        return versions

    def fake_verified_model():
        verified_calls.append(())
        return Path("models/embedding"), model_files

    def fake_operations_index_version(version_list, *, model_files=None):
        index_calls.append((version_list, model_files))
        return expected_index

    monkeypatch.setattr(runtime, "parse_operations_sources", fake_parse_operations_sources)
    monkeypatch.setattr(runtime, "verified_model", fake_verified_model)
    monkeypatch.setattr(runtime, "operations_index_version", fake_operations_index_version)

    state = {}
    run_id = "run-parse-7"
    result = await runtime._execute("parse_sources", config, run_id, state)

    assert result == {
        "index_version": expected_index,
        "document_count": 3,
        "model_files": model_files,
    }
    assert parse_calls == [config.source_root]
    assert verified_calls == [()]
    assert index_calls == [(versions, model_files)]

    expected_versions = [
        _version_payload(
            version.source_path,
            content=version.content,
            document_id=version.document_id,
            category=version.category.value,
            version=version.version,
            source_sha256=version.source_sha256,
        )
        for version in versions
    ]
    assert set(state) == {"versions", "index_version", "model_files", "effective_at"}
    assert state["versions"] == expected_versions
    assert state["index_version"] == expected_index
    assert state["model_files"] == model_files
    assert isinstance(state["effective_at"], str)
    assert state["effective_at"].endswith("+00:00")
    effective_at = datetime.fromisoformat(state["effective_at"])
    assert effective_at.tzinfo is not None
    assert effective_at.utcoffset() == timedelta(0)
    assert abs((datetime.now(UTC) - effective_at).total_seconds()) < 5

    snapshot = config.evidence_root / "sources"
    assert [path.name for path in config.evidence_root.iterdir()] == ["sources"]
    assert sorted(path.name for path in snapshot.iterdir()) == [
        "customer-order-frequency-contract.md",
        "customer-order-frequency-runbook.md",
        "customer-order-frequency.md",
    ]
    for version in versions:
        assert (snapshot / version.source_path.name).read_bytes() == version.source_path.read_bytes()


@pytest.mark.asyncio
async def test_execute_parse_sources_rejects_modified_source_after_parsing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    path = tmp_path / "sources" / "customer-order-frequency.md"
    path.parent.mkdir()
    path.write_bytes(b"original bytes\n")
    version = _make_version(
        path,
        content="original bytes\n",
        document_id="customer-order-frequency",
        source_sha256="0" * 64,
    )
    config = _run_config(tmp_path)
    monkeypatch.setattr(runtime, "parse_operations_sources", lambda root: [version])
    monkeypatch.setattr(runtime, "verified_model", lambda: (Path("model"), {"m": "1" * 64}))
    monkeypatch.setattr(runtime, "operations_index_version", lambda versions, *, model_files=None: "rag-1")

    state = {}
    with pytest.raises(ValueError) as caught:
        await runtime._execute("parse_sources", config, "run-parse-8", state)
    assert str(caught.value) == f"Source changed during ingestion: {path}"
    assert state["index_version"] == "rag-1"
    destination = config.evidence_root / "sources" / path.name
    assert not destination.exists()


@pytest.mark.asyncio
async def test_execute_parse_sources_rejects_different_existing_evidence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    path = tmp_path / "sources" / "customer-order-frequency.md"
    path.parent.mkdir()
    path.write_bytes(b"expected bytes\n")
    version = _make_version(path, content="expected bytes\n", document_id="customer-order-frequency")
    config = _run_config(tmp_path)
    snapshot = config.evidence_root / "sources"
    snapshot.mkdir(parents=True)
    destination = snapshot / path.name
    destination.write_bytes(b"other bytes\n")
    monkeypatch.setattr(runtime, "parse_operations_sources", lambda root: [version])
    monkeypatch.setattr(runtime, "verified_model", lambda: (Path("model"), {"m": "1" * 64}))
    monkeypatch.setattr(runtime, "operations_index_version", lambda versions, *, model_files=None: "rag-1")

    with pytest.raises(ValueError) as caught:
        await runtime._execute("parse_sources", config, "run-parse-9", {})
    assert str(caught.value) == f"Evidence path contains a different source: {destination}"


@pytest.mark.asyncio
async def test_execute_parse_sources_reuses_identical_existing_evidence_when_promoted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = _standard_versions(tmp_path / "sources")
    expected_index = "rag-" + "2" * 64
    config = _run_config(
        tmp_path,
        promote=True,
        expected_index_version=expected_index,
        expected_active_version=None,
    )
    snapshot = config.evidence_root / "sources"
    snapshot.mkdir(parents=True)
    for version in versions:
        (snapshot / version.source_path.name).write_bytes(version.source_path.read_bytes())
    files = {"model.bin": "a" * 64}
    monkeypatch.setattr(runtime, "parse_operations_sources", lambda root: versions)
    monkeypatch.setattr(runtime, "verified_model", lambda: (Path("model"), files))
    monkeypatch.setattr(
        runtime,
        "operations_index_version",
        lambda version_list, *, model_files=None: expected_index,
    )

    state = {}
    result = await runtime._execute("parse_sources", config, "run-parse-10", state)
    assert result == {
        "index_version": expected_index,
        "document_count": 3,
        "model_files": files,
    }
    assert state["index_version"] == expected_index
    for version in versions:
        assert (snapshot / version.source_path.name).read_bytes() == version.source_path.read_bytes()


@pytest.mark.asyncio
async def test_execute_parse_sources_rejects_unapproved_promoted_index(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = _standard_versions(tmp_path / "sources")
    config = _run_config(
        tmp_path,
        promote=True,
        expected_index_version="rag-approved-other",
        expected_active_version=None,
    )
    monkeypatch.setattr(runtime, "parse_operations_sources", lambda root: versions)
    monkeypatch.setattr(runtime, "verified_model", lambda: (Path("model"), {"m": "1" * 64}))
    monkeypatch.setattr(
        runtime,
        "operations_index_version",
        lambda version_list, *, model_files=None: "rag-computed-other",
    )

    state = {}
    with pytest.raises(ValueError) as caught:
        await runtime._execute("parse_sources", config, "run-parse-11", state)
    assert str(caught.value) == "Computed index differs from the approved candidate"
    assert state == {}
    assert not (config.evidence_root / "sources").exists()


# ---- _execute: chunk / embed ---------------------------------------------


@pytest.mark.asyncio
async def test_execute_chunk_builds_chunks_from_saved_versions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = [
        _make_version(tmp_path / "a.md", content="A", document_id="doc-a"),
        _make_version(tmp_path / "b.md", content="B", document_id="doc-b"),
    ]
    chunks, chunk_payloads = _standard_chunks()
    files = {"model.bin": "a" * 64}
    index = "rag-chunk-7"
    state = {
        "versions": [
            _version_payload(
                version.source_path,
                content=version.content,
                document_id=version.document_id,
                category=version.category.value,
            )
            for version in versions
        ],
        "index_version": index,
        "model_files": files,
        "effective_at": "2025-01-01T00:00:00Z",
    }

    pipeline_calls = []
    chunk_calls = []

    class FakePipeline:
        def chunk_candidate_sources(self, received_versions):
            chunk_calls.append(received_versions)
            return chunks

    fake_pipeline = FakePipeline()
    pipeline_factory_calls = []

    def fake_operations_pipeline():
        pipeline_factory_calls.append(())
        return fake_pipeline, files

    monkeypatch.setattr(runtime, "operations_pipeline", fake_operations_pipeline)
    config = _run_config(tmp_path)
    result = await runtime._execute("chunk", config, "run-chunk-1", state)

    assert result == {"index_version": index, "chunk_count": 2}
    assert pipeline_factory_calls == [()]
    assert chunk_calls == [versions]
    assert state == {
        "versions": [
            _version_payload(
                version.source_path,
                content=version.content,
                document_id=version.document_id,
                category=version.category.value,
            )
            for version in versions
        ],
        "chunks": chunk_payloads,
        "index_version": index,
        "model_files": files,
        "effective_at": "2025-01-01T00:00:00Z",
    }


@pytest.mark.asyncio
async def test_execute_chunk_rejects_changed_tokenizer_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = [_make_version(tmp_path / "a.md", content="A", document_id="doc-a")]
    state = {
        "versions": [
            _version_payload(
                version.source_path,
                content=version.content,
                document_id=version.document_id,
                category=version.category.value,
            )
            for version in versions
        ],
        "index_version": "rag-chunk-8",
        "model_files": {"model.bin": "a" * 64},
        "effective_at": "2025-01-01T00:00:00Z",
    }
    chunk_calls = []

    class FakePipeline:
        def chunk_candidate_sources(self, received_versions):
            chunk_calls.append(received_versions)
            return []

    monkeypatch.setattr(runtime, "operations_pipeline", lambda: (FakePipeline(), {"model.bin": "b" * 64}))

    with pytest.raises(ValueError) as caught:
        await runtime._execute("chunk", _run_config(tmp_path), "run-chunk-2", state)
    assert str(caught.value) == "Tokenizer files changed after ingestion"
    assert chunk_calls == []


@pytest.mark.asyncio
async def test_execute_embed_embeds_saved_chunks_and_stores_vectors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = [_make_version(tmp_path / "a.md", content="A", document_id="doc-a")]
    chunks, chunk_payloads = _standard_chunks()
    files = {"model.bin": "a" * 64}
    index = "rag-embed-7"
    state = {
        "versions": [
            _version_payload(
                version.source_path,
                content=version.content,
                document_id=version.document_id,
                category=version.category.value,
            )
            for version in versions
        ],
        "chunks": chunk_payloads,
        "index_version": index,
        "model_files": files,
        "effective_at": "2025-01-01T00:00:00Z",
    }
    vectors = [[0.5, 0.25], [0.75]]
    embed_calls = []
    pipeline_factory_calls = []

    class FakePipeline:
        async def embed_candidate_chunks(self, received_chunks):
            embed_calls.append(received_chunks)
            return vectors

    fake_pipeline = FakePipeline()

    def fake_operations_pipeline():
        pipeline_factory_calls.append(())
        return fake_pipeline, files

    monkeypatch.setattr(runtime, "operations_pipeline", fake_operations_pipeline)
    result = await runtime._execute("embed", _run_config(tmp_path), "run-embed-1", state)

    assert result == {"index_version": index, "chunk_count": 2, "embedding_dimension": 384}
    assert pipeline_factory_calls == [()]
    assert embed_calls == [chunks]
    assert state["index_version"] == index
    assert state["chunks"] == chunk_payloads
    assert state["model_files"] == files
    assert state["vectors"] == vectors


@pytest.mark.asyncio
async def test_execute_embed_rejects_changed_model_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = [_make_version(tmp_path / "a.md", content="A", document_id="doc-a")]
    chunks, chunk_payloads = _standard_chunks()
    state = {
        "versions": [
            _version_payload(
                version.source_path,
                content=version.content,
                document_id=version.document_id,
                category=version.category.value,
            )
            for version in versions
        ],
        "chunks": chunk_payloads,
        "index_version": "rag-embed-8",
        "model_files": {"model.bin": "a" * 64},
        "effective_at": "2025-01-01T00:00:00Z",
    }
    embed_calls = []

    class FakePipeline:
        async def embed_candidate_chunks(self, received_chunks):
            embed_calls.append(received_chunks)
            return []

    monkeypatch.setattr(runtime, "operations_pipeline", lambda: (FakePipeline(), {"model.bin": "b" * 64}))

    with pytest.raises(ValueError) as caught:
        await runtime._execute("embed", _run_config(tmp_path), "run-embed-2", state)
    assert str(caught.value) == "Model files changed after chunking"
    assert embed_calls == []


# ---- _execute: postgres upsert -------------------------------------------


@pytest.mark.asyncio
async def test_execute_postgres_upsert_persists_report_with_embedding_config(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    versions = [
        _make_version(
            tmp_path / "source-copy" / name,
            content=content,
            document_id=name.removesuffix(".md"),
            category=category,
        )
        for name, category, content in (
            ("customer-order-frequency.md", "metric_definition", "Metric content\n"),
            ("customer-order-frequency-contract.md", "data_contract", "Contract content\n"),
            ("customer-order-frequency-runbook.md", "runbook", "Runbook content\n"),
        )
    ]
    chunks, chunk_payloads = _standard_chunks()
    files = {"model.bin": "a" * 64, "tokenizer.json": "b" * 64}
    index = "rag-pg-7"
    vectors = [[0.5, 0.25], [0.75]]
    state = {
        "versions": [
            _version_payload(
                version.source_path,
                content=version.content,
                document_id=version.document_id,
                category=version.category.value,
            )
            for version in versions
        ],
        "chunks": chunk_payloads,
        "index_version": index,
        "model_files": files,
        "effective_at": "2025-01-01T00:00:00Z",
        "vectors": vectors,
    }
    contracts = import_real("vina_bim_shop.llm.contracts")
    built_report = contracts.IndexBuildReport.model_validate(
        _report_payload(index, embedding_config_sha256=None)
    )
    expected_report_payload = _report_payload(index)
    expected_input_version_payloads = [
        _version_payload(
            version.source_path,
            content=version.content,
            document_id=version.document_id,
            category=version.category.value,
        )
        for version in versions
    ]

    store_calls = []
    class FakeStore:
        pass
    fake_store = FakeStore()

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return fake_store

    pipeline_calls = []
    persist_calls = []

    class FakePipeline:
        def __init__(self, *, candidate_store):
            pipeline_calls.append(("init", candidate_store))

        def build_candidate_report(self, report_index, report_versions, report_chunks, report_vectors):
            pipeline_calls.append(
                (
                    "build_candidate_report",
                    report_index,
                    [version.model_dump(mode="json") for version in report_versions],
                    report_chunks,
                    report_vectors,
                )
            )
            return built_report

        async def persist_candidate(self, report, persist_versions, persist_chunks, persist_vectors):
            persist_calls.append(
                (
                    report.model_dump(mode="json"),
                    [
                        None
                        if version.source_path is None
                        else version.source_path.as_posix()
                        for version in persist_versions
                    ],
                    persist_chunks,
                    persist_vectors,
                )
            )

    embedding_calls = []

    def fake_embedding_config_sha256(received_files):
        embedding_calls.append(received_files)
        return "e" * 64

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)
    monkeypatch.setattr(runtime, "RagIndexPipeline", FakePipeline)
    monkeypatch.setattr(runtime, "embedding_config_sha256", fake_embedding_config_sha256)

    result = await runtime._execute("postgres_upsert_candidate_and_pgvector_index", _run_config(tmp_path), "run-pg-1", state)

    assert result == {"index_version": index, "chunk_count": 2}
    assert store_calls == [("from_environment",)]
    assert pipeline_calls == [
        ("init", fake_store),
        ("build_candidate_report", index, expected_input_version_payloads, chunks, vectors),
    ]
    assert embedding_calls == [files]
    assert persist_calls == [
        (
            expected_report_payload,
            [
                "data/knowledge/operations/customer-order-frequency.md",
                "data/knowledge/operations/customer-order-frequency-contract.md",
                "data/knowledge/operations/customer-order-frequency-runbook.md",
            ],
            chunks,
            vectors,
        )
    ]
    assert "vectors" not in state
    assert state == {
        "versions": expected_input_version_payloads,
        "chunks": chunk_payloads,
        "index_version": index,
        "model_files": files,
        "effective_at": "2025-01-01T00:00:00Z",
        "report": expected_report_payload,
    }
    config = _run_config(tmp_path)
    saved = config.evidence_root / "build-report.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == expected_report_payload
    assert [path.name for path in config.evidence_root.iterdir()] == ["build-report.json"]


def _execution_fixture(
    tmp_path: Path,
    index_version: str,
    *,
    model_files: dict[str, str] | None = None,
    report_payload: dict[str, object] | None = None,
    include_vectors: bool = False,
):
    names = (
        ("customer-order-frequency.md", "metric_definition", "Metric content\n"),
        ("customer-order-frequency-contract.md", "data_contract", "Contract content\n"),
        ("customer-order-frequency-runbook.md", "runbook", "Runbook content\n"),
    )
    versions = [
        _make_version(
            tmp_path / "input-sources" / name,
            content=content,
            document_id=name.removesuffix(".md"),
            category=category,
        )
        for name, category, content in names
    ]
    version_payloads = [
        _version_payload(
            version.source_path,
            content=version.content,
            document_id=version.document_id,
            category=version.category.value,
        )
        for version in versions
    ]
    chunks, chunk_payloads = _standard_chunks()
    state: dict[str, object] = {
        "versions": version_payloads,
        "chunks": chunk_payloads,
        "index_version": index_version,
        "model_files": model_files if model_files is not None else {"model.bin": "a" * 64},
        "effective_at": "2025-01-01T00:00:00Z",
    }
    if report_payload is not None:
        state["report"] = report_payload
    if include_vectors:
        state["vectors"] = [[0.5, 0.25], [0.75]]
    return state, versions, version_payloads, chunks, chunk_payloads


# ---- _execute: publish_feast ---------------------------------------------


@pytest.mark.asyncio
async def test_execute_publish_feast_publishes_verified_bundle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-feast-7"
    report_payload = _report_payload(index)
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload=report_payload)
    original_state = json.loads(json.dumps(state))
    config = _run_config(tmp_path)
    bundle = object()
    verified_calls = []
    store_calls = []

    def fake_verified_bundle(path, expected_hash=None):
        verified_calls.append((path, expected_hash))
        return bundle

    class FakeStore:
        async def publish(self, index_version, received_bundle):
            store_calls.append(("publish", index_version, received_bundle))
            return {"chunk_count": 2, "customer_count": 4, "manifest_sha256": "m" * 64}

    fake_store = FakeStore()

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return fake_store

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)
    monkeypatch.setattr(runtime, "verified_bundle", fake_verified_bundle)

    result = await runtime._execute("publish_feast", config, "run-feast-1", state)

    assert result == {
        "index_version": index,
        "chunk_count": 2,
        "customer_count": 4,
        "manifest_sha256": "m" * 64,
    }
    assert verified_calls == [(config.section03_manifest, config.section03_manifest_sha256)]
    assert store_calls == [("from_environment",), ("publish", index, bundle)]
    assert state == original_state


@pytest.mark.asyncio
async def test_execute_rejects_invalid_report_before_later_stages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-bad-report"
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload={"index_version": index})
    config = _run_config(tmp_path)
    monkeypatch.setattr(
        runtime,
        "OperationsStore",
        type("Store", (), {"from_environment": classmethod(lambda cls: object())}),
    )

    with pytest.raises(ValidationError):
        await runtime._execute("publish_feast", config, "run-bad-1", state)


# ---- _execute: validate ---------------------------------------------------


def _setup_validate(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    index: str,
    matches: list[dict[str, object]],
    cases: list[dict[str, object]],
    customers: dict[str, object],
    report_payload: dict[str, object] | None = None,
    model_files: dict[str, str] | None = None,
    pipeline_files: dict[str, str] | None = None,
):
    runtime = _runtime()
    report_payload = report_payload if report_payload is not None else _report_payload(index)
    state, versions, version_payloads, chunks, chunk_payloads = _execution_fixture(
        tmp_path,
        index,
        model_files=model_files,
        report_payload=report_payload,
    )
    config = _run_config(tmp_path)
    store_calls = []
    bundle_calls = []
    pipeline_calls = []
    bundle = object()
    pipeline = object()
    files = pipeline_files if pipeline_files is not None else state["model_files"]

    class FakeStore:
        async def validate_release(self, report):
            store_calls.append(("validate_release", report))
            return list(matches)

        async def cases(self, index_version, embedder, effective_at):
            store_calls.append(("cases", index_version, embedder, effective_at))
            return cases

        async def customer_examples(self, received_bundle):
            store_calls.append(("customer_examples", received_bundle))
            return customers

    fake_store = FakeStore()

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return fake_store

    def fake_verified_bundle(path, expected_hash=None):
        bundle_calls.append((path, expected_hash))
        return bundle

    def fake_operations_pipeline():
        pipeline_calls.append(())
        return pipeline, files

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)
    monkeypatch.setattr(runtime, "verified_bundle", fake_verified_bundle)
    monkeypatch.setattr(runtime, "operations_pipeline", fake_operations_pipeline)

    return types.SimpleNamespace(
        runtime=runtime,
        state=state,
        config=config,
        report_payload=report_payload,
        matches=matches,
        cases=cases,
        customers=customers,
        store_calls=store_calls,
        bundle_calls=bundle_calls,
        pipeline_calls=pipeline_calls,
        bundle=bundle,
        pipeline=pipeline,
        files=files,
        version_payloads=version_payloads,
        chunk_payloads=chunk_payloads,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "timestamp",
    ["2026-04-24 23:59:00+00:00", "2026-04-24T23:59:00+00:00"],
)
async def test_execute_validate_saves_validation_and_updates_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, timestamp: str
) -> None:
    index = "rag-validate-7"
    run_id = "run-validate-7"
    cases = [
        {"request": {"query": "q1"}, "passed": True, "matches": []},
        {"request": {"query": "q2"}, "passed": True, "matches": [{"chunk_id": "m1"}]},
    ]
    customers = {
        "known": {
            "f_customer_total_orders_90d": 2,
            "event_timestamp": timestamp,
            "created": "2026-04-24T00:00:00Z",
        },
        "unknown": None,
    }
    matches = [{"chunk_id": "c" * 64}, {"chunk_id": "d" * 64}]
    ctx = _setup_validate(
        monkeypatch,
        tmp_path,
        index=index,
        matches=matches,
        cases=cases,
        customers=customers,
    )
    result = await ctx.runtime._execute("validate", ctx.config, run_id, ctx.state)

    checks = {"stored_identity": True, "feast_readback": True, "cited_search": True}
    validation = {
        "run_id": run_id,
        "index_version": index,
        "checks": checks,
        "cases": cases,
        "customers": customers,
        "embeddings": ctx.report_payload["embedding_sha256"],
    }
    validation_path = ctx.config.evidence_root / "validation.json"
    expected_validation_text = json.dumps(validation, sort_keys=True, indent=2) + "\n"
    expected_validation_bytes = expected_validation_text.replace(
        "\n", os.linesep
    ).encode("utf-8")
    assert validation_path.read_bytes() == expected_validation_bytes
    assert [path.name for path in ctx.config.evidence_root.iterdir()] == ["validation.json"]
    expected_hash = hashlib.sha256(expected_validation_bytes).hexdigest()
    assert result == {"index_version": index, "checks": checks}
    assert ctx.state == {
        "versions": ctx.version_payloads,
        "chunks": ctx.chunk_payloads,
        "index_version": index,
        "model_files": ctx.state["model_files"],
        "effective_at": "2025-01-01T00:00:00Z",
        "report": ctx.report_payload,
        "checks": checks,
        "validation_sha256": expected_hash,
    }
    assert ctx.store_calls == [
        ("from_environment",),
        (
            "validate_release",
            import_real("vina_bim_shop.llm.contracts").IndexBuildReport.model_validate(
                ctx.report_payload
            ),
        ),
        ("cases", index, ctx.pipeline, datetime(2025, 1, 1, 0, 0, tzinfo=UTC)),
        ("customer_examples", ctx.bundle),
    ]
    assert ctx.bundle_calls == [
        (ctx.config.section03_manifest, ctx.config.section03_manifest_sha256)
    ]
    assert ctx.pipeline_calls == [()]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario", "expected_checks"),
    [
        (
            "stored_identity",
            {"stored_identity": False, "feast_readback": True, "cited_search": True},
        ),
        (
            "value_wrong_unknown_none",
            {"stored_identity": True, "feast_readback": False, "cited_search": True},
        ),
        (
            "timestamp_invalid",
            {"stored_identity": True, "feast_readback": False, "cited_search": True},
        ),
        (
            "unknown_present",
            {"stored_identity": True, "feast_readback": False, "cited_search": True},
        ),
        (
            "cited_search",
            {"stored_identity": True, "feast_readback": True, "cited_search": False},
        ),
    ],
)
async def test_execute_validate_records_failed_checks_and_raises(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scenario: str,
    expected_checks: dict[str, bool],
) -> None:
    index = f"rag-validate-fail-{scenario}"
    run_id = f"run-validate-fail-{scenario}"
    report_payload = _report_payload(index)
    matches = [{"chunk_id": "c" * 64}, {"chunk_id": "d" * 64}]
    cases = [
        {"request": {"query": "q1"}, "passed": True, "matches": []},
        {"request": {"query": "q2"}, "passed": True, "matches": []},
    ]
    customers = {
        "known": {
            "f_customer_total_orders_90d": 2,
            "event_timestamp": "2026-04-24 23:59:00+00:00",
            "created": "2026-04-24T00:00:00Z",
        },
        "unknown": None,
    }
    if scenario == "stored_identity":
        matches = matches[:1]
    elif scenario == "value_wrong_unknown_none":
        customers["known"]["f_customer_total_orders_90d"] = 3
    elif scenario == "timestamp_invalid":
        customers["known"]["event_timestamp"] = "2026-04-24 23:59:00+01:00"
    elif scenario == "unknown_present":
        customers["unknown"] = {"id": "CUS-UNKNOWN", "value": 1}
    elif scenario == "cited_search":
        cases[1]["passed"] = False
    ctx = _setup_validate(
        monkeypatch,
        tmp_path,
        index=index,
        matches=matches,
        cases=cases,
        customers=customers,
        report_payload=report_payload,
    )
    state_before = json.loads(json.dumps(ctx.state))
    with pytest.raises(ValueError) as caught:
        await ctx.runtime._execute("validate", ctx.config, run_id, ctx.state)
    assert str(caught.value) == "Stored index, Feast readback, or cited search did not pass"

    validation = {
        "run_id": run_id,
        "index_version": index,
        "checks": expected_checks,
        "cases": cases,
        "customers": customers,
        "embeddings": report_payload["embedding_sha256"],
    }
    validation_path = ctx.config.evidence_root / "validation.json"
    assert json.loads(validation_path.read_text(encoding="utf-8")) == validation
    assert [path.name for path in ctx.config.evidence_root.iterdir()] == ["validation.json"]
    assert ctx.state == state_before
    assert ctx.store_calls == [
        ("from_environment",),
        (
            "validate_release",
            import_real("vina_bim_shop.llm.contracts").IndexBuildReport.model_validate(
                report_payload
            ),
        ),
        ("cases", index, ctx.pipeline, datetime(2025, 1, 1, 0, 0, tzinfo=UTC)),
        ("customer_examples", ctx.bundle),
    ]
    assert ctx.bundle_calls == [
        (ctx.config.section03_manifest, ctx.config.section03_manifest_sha256)
    ]


@pytest.mark.asyncio
async def test_execute_validate_rejects_changed_query_model_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    index = "rag-validate-model"
    report_payload = _report_payload(index)
    cases = [{"request": {"query": "q"}, "passed": True, "matches": []}]
    customers = {
        "known": {
            "f_customer_total_orders_90d": 2,
            "event_timestamp": "2026-04-24 23:59:00+00:00",
        },
        "unknown": None,
    }
    ctx = _setup_validate(
        monkeypatch,
        tmp_path,
        index=index,
        matches=[{"chunk_id": "c" * 64}, {"chunk_id": "d" * 64}],
        cases=cases,
        customers=customers,
        report_payload=report_payload,
        model_files={"model.bin": "a" * 64},
        pipeline_files={"model.bin": "b" * 64},
    )
    with pytest.raises(ValueError) as caught:
        await ctx.runtime._execute("validate", ctx.config, "run-validate-model", ctx.state)
    assert str(caught.value) == "Query model differs from the index build"
    assert ctx.store_calls == [
        ("from_environment",),
        (
            "validate_release",
            import_real("vina_bim_shop.llm.contracts").IndexBuildReport.model_validate(
                report_payload
            ),
        ),
    ]
    assert ctx.bundle_calls == [
        (ctx.config.section03_manifest, ctx.config.section03_manifest_sha256)
    ]
    assert ctx.pipeline_calls == [()]
    assert not (ctx.config.evidence_root / "validation.json").exists()


# ---- _execute: publish_candidate_governance ------------------------------


def _install_rag_module(monkeypatch: pytest.MonkeyPatch, read_candidate):
    rag = types.ModuleType("vina_bim_shop.datahub_lineage.rag")
    events = []

    def publish_candidate(gms, run_id, index, sources, checks):
        events.append(("publish_candidate", gms, run_id, index, sources, checks))

    def publish_active(gms, index, run_id):
        events.append(("publish_active", gms, index, run_id))
        return {
            "run_id": run_id,
            "index_version": index,
            "job": "urn:job",
            "lineage": {"ok": 1},
            "info": {"ok": 2},
        }

    rag.publish_candidate = publish_candidate
    rag.publish_active = publish_active
    rag.read_candidate = read_candidate
    monkeypatch.setitem(sys.modules, "vina_bim_shop.datahub_lineage.rag", rag)
    return events


@pytest.mark.asyncio
async def test_execute_governance_publishes_reads_back_and_records_governance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-governance-7"
    run_id = "run-governance-7"
    validation_sha = "f" * 64
    checks = {"stored_identity": True, "feast_readback": True, "cited_search": True}
    report_payload = _report_payload(index)
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload=report_payload)
    state["checks"] = checks
    state["validation_sha256"] = validation_sha
    config = _run_config(tmp_path)
    observed = {
        "status": "success",
        "run_id": run_id,
        "index_version": index,
        "assets": {"a": 1},
    }
    rag_calls = []

    def read_candidate(gms, read_run_id, read_index):
        rag_calls.append(("read_candidate", gms, read_run_id, read_index))
        return observed

    rag_events = _install_rag_module(monkeypatch, read_candidate)
    store_calls = []

    class FakeStore:
        async def record_governance(self, record_run_id, record_index, record_validation):
            store_calls.append(
                ("record_governance", record_run_id, record_index, record_validation)
            )

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return FakeStore()

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)
    monkeypatch.setenv("EDAI2_DATAHUB_GMS_URL", "http://gms.offline:8080")

    result = await runtime._execute("publish_candidate_governance", config, run_id, state)

    assert result == {"index_version": index, "datahub": "verified"}
    assert rag_events == [
        (
            "publish_candidate",
            "http://gms.offline:8080",
            run_id,
            index,
            report_payload["source_sha256"],
            checks,
        )
    ]
    assert rag_calls == [("read_candidate", "http://gms.offline:8080", run_id, index)]
    assert store_calls == [
        ("from_environment",),
        ("record_governance", run_id, index, validation_sha),
    ]
    candidate_path = config.evidence_root / "datahub" / "candidate.json"
    assert json.loads(candidate_path.read_text(encoding="utf-8")) == observed
    assert [path.name for path in config.evidence_root.iterdir()] == ["datahub"]
    assert [path.name for path in candidate_path.parent.iterdir()] == ["candidate.json"]


@pytest.mark.asyncio
async def test_execute_governance_retries_read_candidate_and_waits_two_seconds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-governance-8"
    run_id = "run-governance-8"
    report_payload = _report_payload(index)
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload=report_payload)
    state["checks"] = {"stored_identity": True, "feast_readback": True, "cited_search": True}
    state["validation_sha256"] = "e" * 64
    config = _run_config(tmp_path)
    observed = {
        "status": "success",
        "run_id": run_id,
        "index_version": index,
        "attempt": 3,
    }
    read_calls = []
    read_results = [RuntimeError("not ready"), RuntimeError("still not ready"), observed]

    def read_candidate(gms, read_run_id, read_index):
        read_calls.append(("read_candidate", gms, read_run_id, read_index))
        result = read_results.pop(0) if read_results else observed
        if isinstance(result, Exception):
            raise result
        return result

    rag_events = _install_rag_module(monkeypatch, read_candidate)
    sleep_calls = []

    async def fake_sleep(seconds):
        sleep_calls.append(seconds)

    store_calls = []

    class FakeStore:
        async def record_governance(self, record_run_id, record_index, record_validation):
            store_calls.append(
                ("record_governance", record_run_id, record_index, record_validation)
            )

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            return FakeStore()

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)
    monkeypatch.setattr(runtime.asyncio, "sleep", fake_sleep)
    monkeypatch.setenv("EDAI2_DATAHUB_GMS_URL", "http://gms.offline:8080")

    result = await runtime._execute("publish_candidate_governance", config, run_id, state)

    assert result == {"index_version": index, "datahub": "verified"}
    assert read_calls == [
        ("read_candidate", "http://gms.offline:8080", run_id, index),
        ("read_candidate", "http://gms.offline:8080", run_id, index),
        ("read_candidate", "http://gms.offline:8080", run_id, index),
    ]
    assert rag_events == [
        (
            "publish_candidate",
            "http://gms.offline:8080",
            run_id,
            index,
            report_payload["source_sha256"],
            state["checks"],
        )
    ]
    assert sleep_calls == [2, 2]
    assert store_calls == [("record_governance", run_id, index, "e" * 64)]
    candidate_path = config.evidence_root / "datahub" / "candidate.json"
    assert json.loads(candidate_path.read_text(encoding="utf-8")) == observed
    assert [path.name for path in config.evidence_root.iterdir()] == ["datahub"]
    assert [path.name for path in candidate_path.parent.iterdir()] == ["candidate.json"]


@pytest.mark.asyncio
async def test_execute_governance_gives_up_after_six_read_attempts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-governance-9"
    run_id = "run-governance-9"
    report_payload = _report_payload(index)
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload=report_payload)
    state["checks"] = {"stored_identity": True, "feast_readback": True, "cited_search": True}
    state["validation_sha256"] = "d" * 64
    config = _run_config(tmp_path)
    read_calls = []

    def read_candidate(gms, read_run_id, read_index):
        read_calls.append(("read_candidate", gms, read_run_id, read_index))
        raise RuntimeError("still missing")

    _install_rag_module(monkeypatch, read_candidate)
    sleep_calls = []

    async def fake_sleep(seconds):
        sleep_calls.append(seconds)

    store_calls = []

    class FakeStore:
        async def record_governance(self, record_run_id, record_index, record_validation):
            store_calls.append(
                ("record_governance", record_run_id, record_index, record_validation)
            )

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            return FakeStore()

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)
    monkeypatch.setattr(runtime.asyncio, "sleep", fake_sleep)
    monkeypatch.setenv("EDAI2_DATAHUB_GMS_URL", "http://gms.offline:8080")

    with pytest.raises(RuntimeError) as caught:
        await runtime._execute("publish_candidate_governance", config, run_id, state)
    assert str(caught.value) == "still missing"
    assert len(read_calls) == 6
    assert sleep_calls == [2, 2, 2, 2, 2]
    assert store_calls == []
    assert not (config.evidence_root / "datahub" / "candidate.json").exists()


# ---- _execute: promotion stages ------------------------------------------


@pytest.mark.asyncio
async def test_execute_promotion_not_requested_returns_without_touching_alias(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-promote-false"
    report_payload = _report_payload(index)
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload=report_payload)
    state_before = json.loads(json.dumps(state))
    config = _run_config(tmp_path, promote=False, expected_active_version="prior-active")
    store_calls = []

    class FakeStore:
        async def activate(self, *args):
            store_calls.append(("activate", args))

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return FakeStore()

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)

    result = await runtime._execute(
        "promote_compare_and_swap", config, "run-promote-false", state
    )
    assert result == {"index_version": index, "promotion": "not-requested"}
    assert store_calls == [("from_environment",)]
    assert state == state_before


@pytest.mark.asyncio
async def test_execute_promote_compare_and_swap_activates_expected_prior(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-promote-7"
    report_payload = _report_payload(index)
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload=report_payload)
    state_before = json.loads(json.dumps(state))
    config = _run_config(
        tmp_path,
        promote=True,
        expected_index_version=index,
        expected_active_version="prior-active-7",
    )
    store_calls = []

    class FakeStore:
        async def activate(self, run_id, index_version, expected):
            store_calls.append(("activate", run_id, index_version, expected))

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return FakeStore()

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)

    result = await runtime._execute(
        "promote_compare_and_swap", config, "run-promote-7", state
    )

    assert result == {
        "index_version": index,
        "previous_active_version": "prior-active-7",
    }
    assert store_calls == [
        ("from_environment",),
        ("activate", "run-promote-7", index, "prior-active-7"),
    ]
    assert state == state_before


@pytest.mark.asyncio
async def test_execute_emit_active_lineage_uses_publish_guard_and_writes_observed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    index = "rag-active-7"
    run_id = "run-active-7"
    report_payload = _report_payload(index)
    state, _, _, _, _ = _execution_fixture(tmp_path, index, report_payload=report_payload)
    state_before = json.loads(json.dumps(state))
    config = _run_config(
        tmp_path,
        promote=True,
        expected_index_version=index,
        expected_active_version="prior-active-7",
    )
    observed = {
        "run_id": run_id,
        "index_version": index,
        "job": "urn:job",
        "lineage": {"ok": 1},
        "info": {"ok": 2},
    }
    rag_calls = []
    rag = types.ModuleType("vina_bim_shop.datahub_lineage.rag")

    def publish_active(gms, active_index, active_run_id):
        rag_calls.append(("publish_active", gms, active_index, active_run_id))
        return observed

    rag.publish_active = publish_active
    monkeypatch.setitem(sys.modules, "vina_bim_shop.datahub_lineage.rag", rag)
    monkeypatch.setenv("EDAI2_DATAHUB_GMS_URL", "http://gms.active:9090")
    store_calls = []

    class FakeStore:
        async def publish_active_if_current(self, index_version, active_run_id, publish):
            store_calls.append(("publish_active_if_current", index_version, active_run_id))
            return publish()

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return FakeStore()

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)

    result = await runtime._execute(
        "emit_active_lineage_and_read_back", config, run_id, state
    )

    assert result == {"index_version": index, "active_lineage": "verified"}
    assert store_calls == [
        ("from_environment",),
        ("publish_active_if_current", index, run_id),
    ]
    assert rag_calls == [("publish_active", "http://gms.active:9090", index, run_id)]
    active_path = config.evidence_root / "datahub" / "active.json"
    assert json.loads(active_path.read_text(encoding="utf-8")) == observed
    assert [path.name for path in config.evidence_root.iterdir()] == ["datahub"]
    assert [path.name for path in active_path.parent.iterdir()] == ["active.json"]
    assert state == state_before


# ---- readback ------------------------------------------------------------


def _setup_readback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    index: str,
    rows: list[dict[str, object]],
    cases: list[dict[str, object]],
    customers: dict[str, object],
    active_index_version: str = "active-index-9",
    files: dict[str, str] | None = None,
):
    runtime = _runtime()
    manifest = tmp_path / "manifest.json"
    output = tmp_path / "nested" / "readback.json"
    bundle = types.SimpleNamespace(manifest_sha256="b" * 64)
    pipeline = object()
    actual_files = files if files is not None else {"model.bin": "5" * 64}
    verified_calls = []
    pipeline_calls = []
    store_calls = []

    class FakeStore:
        feast_repo = "feast-offline-repo"

        async def candidate_rows(self, index_version):
            store_calls.append(("candidate_rows", index_version))
            return [dict(row) for row in rows]

        async def check_online_rows(self, index_version, received_rows):
            store_calls.append(("check_online_rows", index_version, received_rows))
            return ["online"]

        async def active_version(self):
            store_calls.append(("active_version",))
            return active_index_version

        async def cases(self, index_version, embedder, effective_at):
            store_calls.append(("cases", index_version, embedder, effective_at))
            return cases

        async def customer_examples(self, received_bundle):
            store_calls.append(("customer_examples", received_bundle))
            return customers

    fake_store = FakeStore()

    class FakeOperationsStore:
        @classmethod
        def from_environment(cls):
            store_calls.append(("from_environment",))
            return fake_store

    def fake_verified_bundle(path, expected_hash=None):
        verified_calls.append((path, expected_hash))
        return bundle

    def fake_operations_pipeline():
        pipeline_calls.append(())
        return pipeline, actual_files

    monkeypatch.setattr(runtime, "OperationsStore", FakeOperationsStore)
    monkeypatch.setattr(runtime, "verified_bundle", fake_verified_bundle)
    monkeypatch.setattr(runtime, "operations_pipeline", fake_operations_pipeline)

    return types.SimpleNamespace(
        runtime=runtime,
        index=index,
        manifest=manifest,
        output=output,
        rows=rows,
        cases=cases,
        customers=customers,
        files=actual_files,
        bundle=bundle,
        pipeline=pipeline,
        verified_calls=verified_calls,
        pipeline_calls=pipeline_calls,
        store_calls=store_calls,
    )


@pytest.mark.asyncio
async def test_readback_saves_full_result_and_checks_explicit_utc_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    index = "rag-readback-7"
    rows = [
        {
            "chunk_id": "c" * 64,
            "content_sha256": "1" * 64,
            "embedding_sha256": "2" * 64,
            "content": "ignored",
            "ordinal": 9,
        },
        {
            "chunk_id": "d" * 64,
            "content_sha256": "3" * 64,
            "embedding_sha256": "4" * 64,
            "score": 0.5,
        },
    ]
    cases = [
        {"request": {"query": "q1"}, "passed": True, "matches": []},
        {"request": {"query": "q2"}, "passed": True, "matches": [{"chunk_id": "c" * 64}]},
    ]
    customers = {
        "known": {
            "f_customer_total_orders_90d": 2,
            "event_timestamp": "2026-04-24 23:59:00+00:00",
        },
        "unknown": None,
    }
    ctx = _setup_readback(
        monkeypatch,
        tmp_path,
        index=index,
        rows=rows,
        cases=cases,
        customers=customers,
    )
    effective_at = "2026-04-24T23:59:00+00:00"
    result = await ctx.runtime.readback(index, ctx.manifest, effective_at, ctx.output)

    expected = {
        "index_version": index,
        "active_index_version": "active-index-9",
        "section03_manifest_sha256": "b" * 64,
        "feast_repo": "feast-offline-repo",
        "embedding_files": {"model.bin": "5" * 64},
        "cases": cases,
        "customers": customers,
        "chunks": [
            {
                "chunk_id": "c" * 64,
                "content_sha256": "1" * 64,
                "embedding_sha256": "2" * 64,
            },
            {
                "chunk_id": "d" * 64,
                "content_sha256": "3" * 64,
                "embedding_sha256": "4" * 64,
            },
        ],
    }
    assert result == expected
    assert json.loads(ctx.output.read_text(encoding="utf-8")) == expected
    assert ctx.verified_calls == [(ctx.manifest, None)]
    assert ctx.pipeline_calls == [()]
    assert ctx.store_calls == [
        ("from_environment",),
        ("candidate_rows", index),
        ("check_online_rows", index, rows),
        ("active_version",),
        ("cases", index, ctx.pipeline, datetime(2026, 4, 24, 23, 59, tzinfo=UTC)),
        ("customer_examples", ctx.bundle),
    ]


@pytest.mark.asyncio
async def test_readback_rejects_empty_candidate_rows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    index = "rag-readback-empty"
    ctx = _setup_readback(
        monkeypatch,
        tmp_path,
        index=index,
        rows=[],
        cases=[],
        customers={"known": {}, "unknown": None},
    )
    with pytest.raises(ValueError) as caught:
        await ctx.runtime.readback(
            index, ctx.manifest, "2026-04-24T23:59:00+00:00", ctx.output
        )
    assert str(caught.value) == "Unknown candidate index"
    assert ctx.store_calls == [
        ("from_environment",),
        ("candidate_rows", index),
    ]
    assert not ctx.output.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "effective_at",
    ["2026-04-24T23:59:00+02:00", "2026-04-24T23:59:00"],
)
async def test_readback_requires_utc_effective_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, effective_at: str
) -> None:
    index = "rag-readback-tz"
    rows = [
        {
            "chunk_id": "c" * 64,
            "content_sha256": "1" * 64,
            "embedding_sha256": "2" * 64,
        }
    ]
    ctx = _setup_readback(
        monkeypatch,
        tmp_path,
        index=index,
        rows=rows,
        cases=[],
        customers={"known": {}, "unknown": None},
    )
    with pytest.raises(ValueError) as caught:
        await ctx.runtime.readback(index, ctx.manifest, effective_at, ctx.output)
    assert str(caught.value) == "The readback time must be UTC"
    assert ctx.store_calls == [
        ("from_environment",),
        ("candidate_rows", index),
        ("check_online_rows", index, rows),
    ]
    assert not ctx.output.exists()


@pytest.mark.asyncio
async def test_readback_defaults_to_current_utc_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    index = "rag-readback-now"
    rows = [
        {
            "chunk_id": "c" * 64,
            "content_sha256": "1" * 64,
            "embedding_sha256": "2" * 64,
        }
    ]
    cases = [{"request": {"query": "q"}, "passed": True, "matches": []}]
    customers = {"known": {}, "unknown": None}
    ctx = _setup_readback(
        monkeypatch,
        tmp_path,
        index=index,
        rows=rows,
        cases=cases,
        customers=customers,
        files={"model.bin": "6" * 64},
    )
    result = await ctx.runtime.readback(index, ctx.manifest, None, ctx.output)
    expected = {
        "index_version": index,
        "active_index_version": "active-index-9",
        "section03_manifest_sha256": "b" * 64,
        "feast_repo": "feast-offline-repo",
        "embedding_files": {"model.bin": "6" * 64},
        "cases": cases,
        "customers": customers,
        "chunks": [
            {
                "chunk_id": "c" * 64,
                "content_sha256": "1" * 64,
                "embedding_sha256": "2" * 64,
            }
        ],
    }
    assert result == expected
    assert json.loads(ctx.output.read_text(encoding="utf-8")) == expected
    assert ctx.store_calls[0] == ("from_environment",)
    assert ctx.store_calls[1] == ("candidate_rows", index)
    assert ctx.store_calls[2][0] == "check_online_rows"
    assert ctx.store_calls[3] == ("active_version",)
    recorded_clock = ctx.store_calls[4][3]
    assert isinstance(recorded_clock, datetime)
    assert recorded_clock.tzinfo is timezone.utc
    assert recorded_clock.utcoffset() == timedelta(0)
    assert abs((datetime.now(UTC) - recorded_clock).total_seconds()) < 5
    assert ctx.store_calls[5] == ("customer_examples", ctx.bundle)


# ---- run_stage -----------------------------------------------------------


class _FakeTi:
    def __init__(self, observed, *, try_number: int = 1) -> None:
        self.observed = observed
        self.try_number = try_number
        self.xcom_pull_calls = []

    def xcom_pull(self, *, task_ids, key):
        self.xcom_pull_calls.append((task_ids, key))
        return self.observed


class _FakeDagRun:
    def __init__(self, conf, run_id: str) -> None:
        self.conf = conf
        self.run_id = run_id


def _patch_run_config(monkeypatch: pytest.MonkeyPatch, config):
    rag_module = _rag_orchestration()
    calls = []

    def fake_operations_run_config(conf):
        calls.append(conf)
        return config

    monkeypatch.setattr(rag_module, "operations_run_config", fake_operations_run_config)
    return calls


def test_run_stage_parse_saves_state_evidence_and_prints_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    runtime = _runtime()
    config = _run_config(tmp_path)
    dag_conf = {"source_root": "cfg-source", "promote": False}
    run_id = "manual__parse-1"
    config_calls = _patch_run_config(monkeypatch, config)
    execute_calls = []
    result = {"count": 3, "when": datetime(2026, 1, 2, 3, 4, tzinfo=UTC)}

    async def fake_execute(stage, stage_config, stage_run_id, state):
        execute_calls.append((stage, stage_config, stage_run_id, dict(state)))
        state["result_stage"] = stage
        state["updated"] = True
        return result

    monkeypatch.setattr(runtime, "_execute", fake_execute)
    ti = _FakeTi(observed={"handoff": "not-used"})
    run = _FakeDagRun(dag_conf, run_id)
    runtime_result = runtime.run_stage("parse_sources", dag_run=run, ti=ti)

    run_key = hashlib.sha256(run_id.encode()).hexdigest()
    written = config.handoff_root / run_key / "parse_sources.json"
    evidence = config.evidence_root / "airflow" / "parse_sources.json"
    assert runtime_result == {"handoff": str(written)}
    assert config_calls == [dag_conf]
    assert execute_calls == [("parse_sources", config, run_id, {})]
    assert ti.xcom_pull_calls == []
    assert json.loads(written.read_bytes().decode("utf-8")) == {
        "result_stage": "parse_sources",
        "updated": True,
    }
    assert json.loads(evidence.read_bytes().decode("utf-8")) == {
        "run_id": run_id,
        "count": 3,
        "when": "2026-01-02 03:04:00+00:00",
    }
    assert [path.name for path in config.evidence_root.iterdir()] == ["airflow"]
    assert [path.name for path in evidence.parent.iterdir()] == ["parse_sources.json"]
    assert capsys.readouterr().out == (
        '{"run_id": "manual__parse-1", "count": 3, '
        '"when": "2026-01-02 03:04:00+00:00"}\n'
    )


def test_run_stage_later_stage_reads_predecessor_handoff_and_records_new_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    runtime = _runtime()
    config = _run_config(tmp_path)
    dag_conf = {"source_root": "cfg-source", "promote": False}
    run_id = "manual__embed-7"
    stage = "embed"
    predecessor = "chunk"
    config_calls = _patch_run_config(monkeypatch, config)
    run_key = hashlib.sha256(run_id.encode()).hexdigest()
    handoff_dir = config.handoff_root / run_key
    previous = handoff_dir / f"{predecessor}.json"
    initial_state = {"index_version": "rag-prev-7", "counter": 5, "note": "Tổng"}
    previous.parent.mkdir(parents=True)
    previous.write_text(json.dumps(initial_state, ensure_ascii=False), encoding="utf-8")

    execute_calls = []
    result = {"count": 2, "when": datetime(2026, 2, 3, 4, 5, tzinfo=UTC)}

    async def fake_execute(stage_arg, stage_config, stage_run_id, state):
        execute_calls.append((stage_arg, stage_config, stage_run_id, dict(state)))
        state["result_stage"] = stage_arg
        state["updated"] = True
        return result

    monkeypatch.setattr(runtime, "_execute", fake_execute)
    ti = _FakeTi(observed={"handoff": str(previous), "extra": "ignored"})
    run = _FakeDagRun(dag_conf, run_id)
    runtime_result = runtime.run_stage(stage, dag_run=run, ti=ti)

    written = handoff_dir / "embed.json"
    evidence = config.evidence_root / "airflow" / "embed.json"
    assert runtime_result == {"handoff": str(written)}
    assert config_calls == [dag_conf]
    assert execute_calls == [(stage, config, run_id, initial_state)]
    assert ti.xcom_pull_calls == [(predecessor, "return_value")]
    assert json.loads(written.read_bytes().decode("utf-8")) == {
        "index_version": "rag-prev-7",
        "counter": 5,
        "note": "Tổng",
        "result_stage": "embed",
        "updated": True,
    }
    assert json.loads(evidence.read_bytes().decode("utf-8")) == {
        "run_id": run_id,
        "count": 2,
        "when": "2026-02-03 04:05:00+00:00",
    }
    assert [path.name for path in config.evidence_root.iterdir()] == ["airflow"]
    assert [path.name for path in evidence.parent.iterdir()] == ["embed.json"]
    assert capsys.readouterr().out == (
        '{"run_id": "manual__embed-7", "count": 2, '
        '"when": "2026-02-03 04:05:00+00:00"}\n'
    )


def test_run_stage_rejects_missing_xcom_handoff(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    config = _run_config(tmp_path)
    dag_conf = {"source_root": "cfg-source", "promote": False}
    run_id = "manual__chunk-missing"
    config_calls = _patch_run_config(monkeypatch, config)
    execute_calls = []

    async def fake_execute(stage, stage_config, stage_run_id, state):
        execute_calls.append((stage, state))
        return {}

    monkeypatch.setattr(runtime, "_execute", fake_execute)
    ti = _FakeTi(observed=None)
    run = _FakeDagRun(dag_conf, run_id)
    with pytest.raises(RuntimeError) as caught:
        runtime.run_stage("chunk", dag_run=run, ti=ti)
    assert str(caught.value) == f"Missing stage handoff for parse_sources in {run_id}"
    assert config_calls == [dag_conf]
    assert execute_calls == []
    assert ti.xcom_pull_calls == [("parse_sources", "return_value")]


def test_run_stage_rejects_wrong_xcom_handoff_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime = _runtime()
    config = _run_config(tmp_path)
    dag_conf = {"source_root": "cfg-source", "promote": False}
    run_id = "manual__chunk-wrong"
    _patch_run_config(monkeypatch, config)
    run_key = hashlib.sha256(run_id.encode()).hexdigest()
    previous = config.handoff_root / run_key / "parse_sources.json"
    previous.parent.mkdir(parents=True)
    previous.write_text(json.dumps({"index_version": "rag-prev-9"}), encoding="utf-8")
    execute_calls = []

    async def fake_execute(stage, stage_config, stage_run_id, state):
        execute_calls.append((stage, state))
        return {}

    monkeypatch.setattr(runtime, "_execute", fake_execute)
    ti = _FakeTi(observed={"handoff": str(previous) + "-different"})
    run = _FakeDagRun(dag_conf, run_id)
    with pytest.raises(RuntimeError) as caught:
        runtime.run_stage("chunk", dag_run=run, ti=ti)
    assert str(caught.value) == f"Missing stage handoff for parse_sources in {run_id}"
    assert execute_calls == []
    assert ti.xcom_pull_calls == [("parse_sources", "return_value")]


def test_run_stage_saves_failure_record_when_execution_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    runtime = _runtime()
    config = _run_config(tmp_path)
    dag_conf = {"source_root": "cfg-source", "promote": False}
    run_id = "manual__validate-fail"
    stage = "validate"
    predecessor = "publish_feast"
    _patch_run_config(monkeypatch, config)
    run_key = hashlib.sha256(run_id.encode()).hexdigest()
    handoff_dir = config.handoff_root / run_key
    previous = handoff_dir / f"{predecessor}.json"
    initial_state = {"index_version": "rag-failure-33", "marker": True}
    previous.parent.mkdir(parents=True)
    previous.write_text(json.dumps(initial_state), encoding="utf-8")

    class HandoffFailure(RuntimeError):
        pass

    error = HandoffFailure("stage exploded")
    execute_calls = []

    async def fake_execute(stage_arg, stage_config, stage_run_id, state):
        execute_calls.append((stage_arg, stage_config, stage_run_id, dict(state)))
        raise error

    monkeypatch.setattr(runtime, "_execute", fake_execute)
    ti = _FakeTi(observed={"handoff": str(previous)}, try_number=4)
    run = _FakeDagRun(dag_conf, run_id)
    with pytest.raises(HandoffFailure) as caught:
        runtime.run_stage(stage, dag_run=run, ti=ti)
    assert caught.value is error
    assert execute_calls == [(stage, config, run_id, initial_state)]
    assert ti.xcom_pull_calls == [(predecessor, "return_value")]
    failure_path = config.evidence_root / "airflow" / "validate-failure-4.json"
    assert json.loads(failure_path.read_bytes().decode("utf-8")) == {
        "run_id": run_id,
        "stage": "validate",
        "index_version": "rag-failure-33",
        "error_type": "HandoffFailure",
    }
    assert not (handoff_dir / "validate.json").exists()
    assert not (config.evidence_root / "airflow" / "validate.json").exists()
    assert [path.name for path in config.evidence_root.iterdir()] == ["airflow"]
    assert [path.name for path in failure_path.parent.iterdir()] == ["validate-failure-4.json"]
    assert capsys.readouterr().out == ""


# ---- operations_run_config -----------------------------------------------


def test_operations_run_config_defaults_to_no_promotion() -> None:
    rag = _rag_orchestration()
    digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    base = {
        "source_root": "source-root",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": digest,
        "handoff_root": "handoff-root",
        "evidence_root": "evidence-root",
    }
    config = rag.operations_run_config(base)
    expected = rag.OperationsRunConfig(
        source_root=Path("source-root"),
        section03_manifest=Path("manifest.json"),
        section03_manifest_sha256=digest,
        handoff_root=Path("handoff-root"),
        evidence_root=Path("evidence-root"),
        promote=False,
        expected_index_version=None,
        expected_active_version=None,
    )
    assert config == expected

    ignored = rag.operations_run_config(
        {**base, "expected_index_version": 123, "expected_active_version": 456}
    )
    assert ignored == expected


def test_operations_run_config_accepts_activation_with_prior_and_null_prior() -> None:
    rag = _rag_orchestration()
    digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    base = {
        "source_root": "source-root",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": digest,
        "handoff_root": "handoff-root",
        "evidence_root": "evidence-root",
        "promote": True,
        "expected_index_version": "rag-approved-1",
    }
    expected_with_prior = rag.OperationsRunConfig(
        source_root=Path("source-root"),
        section03_manifest=Path("manifest.json"),
        section03_manifest_sha256=digest,
        handoff_root=Path("handoff-root"),
        evidence_root=Path("evidence-root"),
        promote=True,
        expected_index_version="rag-approved-1",
        expected_active_version="prior-active-2",
    )
    assert (
        rag.operations_run_config({**base, "expected_active_version": "prior-active-2"})
        == expected_with_prior
    )

    expected_with_null_prior = rag.OperationsRunConfig(
        source_root=Path("source-root"),
        section03_manifest=Path("manifest.json"),
        section03_manifest_sha256=digest,
        handoff_root=Path("handoff-root"),
        evidence_root=Path("evidence-root"),
        promote=True,
        expected_index_version="rag-approved-1",
        expected_active_version=None,
    )
    assert (
        rag.operations_run_config({**base, "expected_active_version": None})
        == expected_with_null_prior
    )


def test_operations_run_config_requires_each_non_empty_string_field() -> None:
    rag = _rag_orchestration()
    digest = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    base = {
        "source_root": "source-root",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": digest,
        "handoff_root": "handoff-root",
        "evidence_root": "evidence-root",
    }
    messages = {
        "source_root": "L03 requires source_root",
        "section03_manifest": "L03 requires section03_manifest",
        "section03_manifest_sha256": "L03 requires section03_manifest_sha256",
        "handoff_root": "L03 requires handoff_root",
        "evidence_root": "L03 requires evidence_root",
    }
    for field, message in messages.items():
        missing = dict(base)
        del missing[field]
        for conf in (missing, {**base, field: ""}, {**base, field: 123}):
            with pytest.raises(ValueError) as caught:
                rag.operations_run_config(conf)
            assert str(caught.value) == message


def test_operations_run_config_rejects_invalid_manifest_digest() -> None:
    rag = _rag_orchestration()
    base = {
        "source_root": "source-root",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": "a" * 64,
        "handoff_root": "handoff-root",
        "evidence_root": "evidence-root",
    }
    for digest in ("0" * 63, "0" * 65, "X" * 64, "g" * 64, "A" * 64):
        with pytest.raises(ValueError) as caught:
            rag.operations_run_config({**base, "section03_manifest_sha256": digest})
        assert str(caught.value) == "section03_manifest_sha256 must be a lowercase SHA-256"


def test_operations_run_config_rejects_non_boolean_promote() -> None:
    rag = _rag_orchestration()
    base = {
        "source_root": "source-root",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": "a" * 64,
        "handoff_root": "handoff-root",
        "evidence_root": "evidence-root",
    }
    for promote in ("true", 1, None):
        with pytest.raises(ValueError) as caught:
            rag.operations_run_config({**base, "promote": promote})
        assert str(caught.value) == "promote must be a boolean"


def test_operations_run_config_requires_expected_index_version_for_activation() -> None:
    rag = _rag_orchestration()
    base = {
        "source_root": "source-root",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": "a" * 64,
        "handoff_root": "handoff-root",
        "evidence_root": "evidence-root",
        "promote": True,
        "expected_active_version": "prior-active",
    }
    for extra in (
        {},
        {"expected_index_version": None},
        {"expected_index_version": ""},
        {"expected_index_version": 123},
    ):
        with pytest.raises(ValueError) as caught:
            rag.operations_run_config({**base, **extra})
        assert str(caught.value) == "activation requires expected_index_version"


def test_operations_run_config_requires_explicit_valid_expected_active_version() -> None:
    rag = _rag_orchestration()
    base = {
        "source_root": "source-root",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": "a" * 64,
        "handoff_root": "handoff-root",
        "evidence_root": "evidence-root",
        "promote": True,
        "expected_index_version": "rag-approved",
    }
    message = "activation requires expected_active_version, including null for an empty pointer"
    for conf in (base, {**base, "expected_active_version": 123}):
        with pytest.raises(ValueError) as caught:
            rag.operations_run_config(conf)
        assert str(caught.value) == message


# ---- Airflow DAG _run ----------------------------------------------------


def _load_dag(monkeypatch: pytest.MonkeyPatch):
    class FakeDAG:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    class FakePythonOperator:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def __rshift__(self, other):
            return other

    airflow = types.ModuleType("airflow")
    airflow.DAG = FakeDAG
    operators = types.ModuleType("airflow.operators")
    python_operators = types.ModuleType("airflow.operators.python")
    python_operators.PythonOperator = FakePythonOperator
    monkeypatch.setitem(sys.modules, "airflow", airflow)
    monkeypatch.setitem(sys.modules, "airflow.operators", operators)
    monkeypatch.setitem(sys.modules, "airflow.operators.python", python_operators)
    import_real("infra")
    return fresh_import(monkeypatch, "infra.orchestration.airflow.dags.rag_index_pipeline")


def test_dag_run_uses_rag_index_stage_when_pipeline_is_supplied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dag_module = _load_dag(monkeypatch)
    events = []
    pipeline = object()
    dag_run = object()
    task_instance = object()

    def fake_rag_stage(stage, **context):
        events.append(("rag_index_stage", stage, context))
        return {"branch": "rag_index_stage", "stage": stage}

    def fake_runtime_stage(stage, **context):
        events.append(("runtime_stage", stage, context))
        return {"branch": "runtime_stage", "stage": stage}

    monkeypatch.setattr(dag_module, "run_rag_index_stage", fake_rag_stage)
    monkeypatch.setattr(dag_module, "run_stage", fake_runtime_stage)
    context = {
        "dag_run": dag_run,
        "ti": task_instance,
        "rag_index_pipeline": pipeline,
        "extra": "value",
    }
    result = dag_module._run("chunk", **context)
    assert result == {"branch": "rag_index_stage", "stage": "chunk"}
    assert events == [("rag_index_stage", "chunk", context)]


def test_dag_run_uses_runtime_stage_when_pipeline_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dag_module = _load_dag(monkeypatch)
    events = []
    dag_run = object()
    task_instance = object()

    def fake_rag_stage(stage, **context):
        events.append(("rag_index_stage", stage, context))
        return {"branch": "rag_index_stage", "stage": stage}

    def fake_runtime_stage(stage, **context):
        events.append(("runtime_stage", stage, context))
        return {"branch": "runtime_stage", "stage": stage}

    monkeypatch.setattr(dag_module, "run_rag_index_stage", fake_rag_stage)
    monkeypatch.setattr(dag_module, "run_stage", fake_runtime_stage)
    context = {
        "dag_run": dag_run,
        "ti": task_instance,
        "extra": "value",
    }
    result = dag_module._run("parse_sources", **context)
    assert result == {"branch": "runtime_stage", "stage": "parse_sources"}
    assert events == [("runtime_stage", "parse_sources", context)]
