"""Contract regressions for the analyst corpus."""

import shutil
from pathlib import Path

import pytest

from vina_bim_shop.llm.indexing import SourceParseError


def test_operations_corpus_identity_is_portable_and_changes_with_source(tmp_path):
    from vina_bim_shop.llm.indexing import RagIndexPipeline, operations_index_version, parse_operations_sources

    root = Path("data/knowledge/operations")
    versions = parse_operations_sources(root)
    assert RagIndexPipeline().parse_candidate_sources([str(v.source_path) for v in versions]) == versions
    assert [v.document_id for v in versions] == [
        "customer-order-frequency-contract",
        "customer-order-frequency-runbook",
        "customer-order-frequency",
    ]
    first = operations_index_version(versions)
    clone = tmp_path / "operations"
    shutil.copytree(root, clone)
    assert operations_index_version(parse_operations_sources(clone)) == first

    runbook = clone / "customer-order-frequency-runbook.md"
    runbook.write_bytes(runbook.read_bytes().replace(b"version: 1.0.0", b"version: 1.0.1"))
    assert operations_index_version(parse_operations_sources(clone)) != first


def test_operations_requires_each_source(tmp_path):
    from vina_bim_shop.llm.indexing import parse_operations_sources

    with pytest.raises(SourceParseError, match="customer-order-frequency-runbook.md"):
        parse_operations_sources(tmp_path)


def test_rag_feast_services_define_chunk_keys_and_exclude_the_label():
    from vina_bim_shop.llm.adapters.feast_online import feature_objects
    from feast import FileSource
    from feast.types import Array, Float32

    _, _, chunks, customer, chunk_service, customer_service = feature_objects(
        FileSource(path="chunks.parquet", timestamp_field="observed_at"),
        FileSource(path="customers.parquet", timestamp_field="observed_at"),
    )
    assert chunks.join_keys == ["index_version", "chunk_id"]
    assert {f.name: f.dtype for f in chunks.features}["embedding"] == Array(Float32)
    assert customer.join_keys == ["id"]
    assert "label" not in {f.name for f in customer.features}
    assert chunk_service.name == "rag_chunk_lookup"
    assert customer_service.name == "customer_snapshot_lookup"


def test_activation_request_requires_both_candidate_and_explicit_prior():
    from vina_bim_shop.orchestration.rag_index_pipeline import operations_run_config

    base = {
        "source_root": "source",
        "section03_manifest": "manifest.json",
        "section03_manifest_sha256": "0" * 64,
        "handoff_root": "handoff",
        "evidence_root": "evidence",
        "promote": True,
        "expected_index_version": "rag-" + "a" * 64,
    }
    with pytest.raises(ValueError, match="expected_active_version"):
        operations_run_config(base)
    assert operations_run_config({**base, "expected_active_version": None}).promote


@pytest.mark.asyncio
async def test_operations_search_resolves_the_index_once_for_each_request():
    from vina_bim_shop.llm.contracts import SearchRequest
    from vina_bim_shop.llm.retrieval import FeastRetrievalService

    class Store:
        version = "first"

        async def active_version(self):
            return self.version

        async def candidate_complete(self, version):
            return True

        async def is_validated(self, version):
            return True

        async def search_verified_index(self, index, vector, **kwargs):
            assert index == self.version
            return []

    class Embedder:
        async def embed_query(self, query):
            return [1.0] + [0.0] * 383

    store = Store()
    service = FeastRetrievalService(feast=store, embedder=Embedder())
    request = SearchRequest(query="Find the runbook")
    assert (await service.search(request)).index_version == "first"
    store.version = "second"
    assert (await service.search(request)).index_version == "second"


@pytest.mark.asyncio
@pytest.mark.parametrize("corrupt", [False, True])
async def test_candidate_insert_binds_and_verifies_the_embedding_configuration(corrupt):
    from contextlib import asynccontextmanager

    from vina_bim_shop.llm.adapters.feast_postgres import CandidateIndexError, FeastPostgresAdapter
    from vina_bim_shop.llm.indexing import RagIndexPipeline, parse_operations_sources

    class Tokenizer:
        def __call__(self, text, **kwargs):
            return {"input_ids": [1], "offset_mapping": [(0, len(text))]}

    class Connection:
        def __init__(self):
            self.embeddings = []
            self.result = []

        @asynccontextmanager
        async def transaction(self):
            yield

        async def execute(self, sql, parameters=None):
            if parameters is not None:
                assert sql.count("%s") == len(parameters)
            self.result = []
            if "INSERT INTO edai2_rag_embedding" in sql:
                self.embeddings.append(parameters)
            if "FROM edai2_rag_candidate_feature" in sql:
                vector = ([0.0, 1.0] + [0.0] * 382) if corrupt else vectors[0]
                self.result = [
                    {"chunk_id": chunk.chunk_id, "content_sha256": chunk.content_sha256,
                     "embedding": vector, "content": chunk.content}
                    for chunk in chunks
                ]
            return self

        async def fetchall(self):
            return self.result

    connection = Connection()
    store = FeastPostgresAdapter(connection_factory=lambda: connection)
    pipeline = RagIndexPipeline(tokenizer=Tokenizer(), candidate_store=store)
    versions = parse_operations_sources("data/knowledge/operations")
    chunks = pipeline.chunk_candidate_sources(versions)
    vectors = [[1.0] + [0.0] * 383] * len(chunks)
    report = pipeline.build_candidate_report("rag-test", versions, chunks, vectors)
    report = report.model_copy(update={"embedding_config_sha256": "a" * 64})
    if corrupt:
        with pytest.raises(CandidateIndexError, match="persisted operations candidate"):
            await pipeline.persist_candidate(report, versions, chunks, vectors)
    else:
        await pipeline.persist_candidate(report, versions, chunks, vectors)
    assert len(connection.embeddings) == 3
    assert {item[-1] for item in connection.embeddings} == {"a" * 64}


def test_online_registry_connection_failure_is_a_dependency_error():
    from sqlalchemy.exc import OperationalError
    from vina_bim_shop.llm.adapters.feast_online import FeastOnline

    class FailedRegistry:
        def get_feature_service(self, name):
            raise OperationalError("registry query", {}, OSError("connection refused"))

        def get_online_features(self, **kwargs):
            raise AssertionError("The registry read must run first")

    online = FeastOnline.__new__(FeastOnline)
    online.store = FailedRegistry()
    with pytest.raises(ConnectionError, match="Feast online store"):
        online.customer("CUS-BDG-00000004", "a" * 64)


def test_analyst_chunk_contains_exact_source_text():
    from vina_bim_shop.llm.indexing import RagIndexPipeline, parse_operations_sources

    class Tokenizer:
        def __call__(self, text, **kwargs):
            return {"input_ids": [1], "offset_mapping": [(0, len(text))]}

        def encode(self, text, **kwargs):
            return [1]

        def decode(self, tokens, **kwargs):
            return "f _ customer _ order _ frequency _ 7d"

    source = next(
        doc for doc in parse_operations_sources("data/knowledge/operations")
        if doc.document_id == "customer-order-frequency"
    )
    chunk = RagIndexPipeline(tokenizer=Tokenizer()).chunk_candidate_sources([source])[0]
    assert "f_customer_order_frequency_7d" in chunk.content
    assert chunk.content in source.content
