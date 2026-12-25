"""Offline tests for the DataHub lineage RAG publish and readback behaviour using fakes."""

from __future__ import annotations

import hashlib
import sys
from types import SimpleNamespace

import pytest

from e29_fakes import install_datahub

GMS = "http://gms.example:8080"
RUN_ID = "run-2026-12-25"
ACTIVE_RUN_ID = "run-active-9"
NOW_MS = 1766000000000
INDEX = "cand_7"

FLOW_URN = "urn:li:dataFlow:(airflow,rag_index_pipeline,vina-bim-shop-local)"
PROMOTE_JOB_URN = (
    "urn:li:dataJob:(urn:li:dataFlow:(airflow,rag_index_pipeline,vina-bim-shop-local),"
    "promote_compare_and_swap)"
)
SOURCE_URN = (
    "urn:li:dataset:(urn:li:dataPlatform:file,"
    "vina_bim_shop.operational_knowledge.cand_7,PROD)"
)
CHUNKS_URN = (
    "urn:li:dataset:(urn:li:dataPlatform:postgres,"
    "vina_bim_shop.rag_chunks.cand_7,PROD)"
)
VECTORS_URN = (
    "urn:li:dataset:(urn:li:dataPlatform:postgres,"
    "vina_bim_shop.rag_embeddings.cand_7,PROD)"
)
FEAST_URN = (
    "urn:li:dataset:(urn:li:dataPlatform:feast,"
    "vina_bim_shop.rag_chunk_lookup.cand_7,PROD)"
)
JOB_PARSE_URN = (
    "urn:li:dataJob:(urn:li:dataFlow:(airflow,rag_index_pipeline,"
    "vina-bim-shop-local),parse_sources__cand_7)"
)
JOB_CHUNK_URN = (
    "urn:li:dataJob:(urn:li:dataFlow:(airflow,rag_index_pipeline,"
    "vina-bim-shop-local),chunk__cand_7)"
)
JOB_UPSERT_URN = (
    "urn:li:dataJob:(urn:li:dataFlow:(airflow,rag_index_pipeline,"
    "vina-bim-shop-local),postgres_upsert_candidate_and_pgvector_index__cand_7)"
)
JOB_FEAST_URN = (
    "urn:li:dataJob:(urn:li:dataFlow:(airflow,rag_index_pipeline,"
    "vina-bim-shop-local),publish_feast__cand_7)"
)
ASSERTION_STORED_IDENTITY_URN = "urn:li:assertion:l03-cand_7-stored_identity"
ASSERTION_FEAST_READBACK_URN = "urn:li:assertion:l03-cand_7-feast_readback"
ASSERTION_CITED_SEARCH_URN = "urn:li:assertion:l03-cand_7-cited_search"
CONTRACT_URN = "urn:li:dataContract:l03-cand_7"

EXPECTED_ASSERTIONS_QUERY = """
query RAGAssertions($urn: String!) {
  assertion(urn: $urn) {
    urn
    runEvents(limit: 100) {
      runEvents { runId asserteeUrn result { type } }
    }
  }
}
"""


def _aspect(class_name: str, **fields):
    return {"_class": class_name, **fields}


def _sources() -> dict[str, str]:
    return {
        "operational_knowledge": hashlib.sha256(b"operational knowledge rev 3").hexdigest(),
        "sop_manual": hashlib.sha256(b"sop manual rev 5").hexdigest(),
        "supplier_catalog": hashlib.sha256(b"supplier catalog rev 7").hexdigest(),
    }


def _checks() -> dict[str, bool]:
    return {
        "stored_identity": True,
        "feast_readback": True,
        "cited_search": True,
    }


def _expected_assets() -> dict:
    return {
        "source": SOURCE_URN,
        "chunks": CHUNKS_URN,
        "vectors": VECTORS_URN,
        "feast": FEAST_URN,
        "edges": {
            CHUNKS_URN: [SOURCE_URN],
            VECTORS_URN: [CHUNKS_URN],
            FEAST_URN: [CHUNKS_URN, VECTORS_URN],
        },
        "jobs": {
            "parse_sources": ([SOURCE_URN], []),
            "chunk": ([SOURCE_URN], [CHUNKS_URN]),
            "postgres_upsert_candidate_and_pgvector_index": ([CHUNKS_URN], [VECTORS_URN]),
            "publish_feast": ([CHUNKS_URN, VECTORS_URN], [FEAST_URN]),
        },
        "assertions": {
            "stored_identity": ASSERTION_STORED_IDENTITY_URN,
            "feast_readback": ASSERTION_FEAST_READBACK_URN,
            "cited_search": ASSERTION_CITED_SEARCH_URN,
        },
        "contract": CONTRACT_URN,
    }


def _job_io(input_datasets: list[str], output_datasets: list[str]) -> dict:
    return _aspect(
        "DataJobInputOutputClass",
        inputDatasets=input_datasets,
        outputDatasets=output_datasets,
    )


def _lineage_aspect(parents: list[str]) -> dict:
    return _aspect(
        "UpstreamLineageClass",
        upstreams=[
            _aspect(
                "UpstreamClass",
                dataset=parent,
                type="TRANSFORMED",
                auditStamp=_aspect(
                    "AuditStampClass",
                    time=NOW_MS,
                    actor="urn:li:corpuser:data_engineer",
                ),
            )
            for parent in parents
        ],
    )


def _expected_candidate_schema_aspect() -> dict:
    raw_schema = (
        '{"fields": {"category": "string", "chunk_id": "string", "content": "string", '
        '"content_sha256": "string", "document_id": "string", '
        '"effective_from": "string (UTC ISO 8601)", '
        '"effective_to": "string (UTC ISO 8601)", "embedding": "array<float32>", '
        '"index_version": "string", "source_path": "string", "version": "string"}, '
        '"name": "rag_chunk_lookup"}'
    )
    field_specs = (
        ("index_version", "string"),
        ("chunk_id", "string"),
        ("document_id", "string"),
        ("version", "string"),
        ("category", "string"),
        ("source_path", "string"),
        ("content", "string"),
        ("content_sha256", "string"),
        ("effective_from", "string (UTC ISO 8601)"),
        ("effective_to", "string (UTC ISO 8601)"),
        ("embedding", "array<float32>"),
    )
    return _aspect(
        "SchemaMetadataClass",
        schemaName="rag_chunk_lookup",
        platform="urn:li:dataPlatform:feast",
        version=0,
        hash=hashlib.sha256(raw_schema.encode("utf-8")).hexdigest(),
        platformSchema=_aspect("OtherSchemaClass", rawSchema=raw_schema),
        fields=[
            {
                "_class": "SchemaFieldClass",
                "fieldPath": name,
                "type": {
                    "_class": "SchemaFieldDataTypeClass",
                    "type": {"_class": "StringTypeClass"},
                },
                "nativeDataType": native,
                "nullable": True,
            }
            for name, native in field_specs
        ],
    )


def _assertion_info(assertion_type: str, dataset_urn: str) -> dict:
    return _aspect(
        "AssertionInfoClass",
        type="DATASET",
        datasetAssertion=_aspect(
            "DatasetAssertionInfoClass",
            dataset=dataset_urn,
            scope="DATASET_ROWS",
            fields=[],
            operator="_NATIVE_",
            nativeType=assertion_type,
        ),
    )


def _assertion_run_event(
    assertion_urn: str,
    dataset_urn: str,
    *,
    success: bool,
    run_id: str = RUN_ID,
) -> dict:
    return _aspect(
        "AssertionRunEventClass",
        timestampMillis=NOW_MS,
        asserteeUrn=dataset_urn,
        runId=run_id,
        assertionUrn=assertion_urn,
        status="COMPLETE",
        result=_aspect(
            "AssertionResultClass",
            type="SUCCESS" if success else "FAILURE",
            nativeResults={"success": "True" if success else "False"},
        ),
    )


def _contract_properties(dataset_urn: str, assertions: list[str]) -> dict:
    return _aspect(
        "DataContractPropertiesClass",
        entity=dataset_urn,
        dataQuality=[
            _aspect("DataQualityContractClass", assertion=assertion)
            for assertion in assertions
        ],
    )


def _expected_candidate_emitted(sources: dict[str, str]) -> list:
    a = _expected_assets()
    job_urns = {
        "parse_sources": JOB_PARSE_URN,
        "chunk": JOB_CHUNK_URN,
        "postgres_upsert_candidate_and_pgvector_index": JOB_UPSERT_URN,
        "publish_feast": JOB_FEAST_URN,
    }
    emitted = [
        (
            FLOW_URN,
            _aspect(
                "DataFlowInfoClass",
                name="rag_index_pipeline",
                description="Operational knowledge, embeddings, and Feast",
                env="PROD",
            ),
        )
    ]
    for stage in (
        "parse_sources",
        "chunk",
        "postgres_upsert_candidate_and_pgvector_index",
        "publish_feast",
    ):
        inputs, outputs = a["jobs"][stage]
        emitted.append(
            (
                job_urns[stage],
                _aspect(
                    "DataJobInfoClass",
                    name=stage,
                    description="Airflow run-2026-12-25, index cand_7",
                    flowUrn=FLOW_URN,
                    type="BATCH_SCHEDULED",
                    env="PROD",
                ),
            )
        )
        emitted.append((job_urns[stage], _job_io(inputs, outputs)))
    for output in (CHUNKS_URN, VECTORS_URN, FEAST_URN):
        emitted.append((output, _lineage_aspect(a["edges"][output])))
    emitted.append(
        (
            SOURCE_URN,
            _aspect(
                "DatasetPropertiesClass",
                name="Operational knowledge sources",
                customProperties=sources,
            ),
        )
    )
    emitted.append((FEAST_URN, _expected_candidate_schema_aspect()))
    for name, urn in a["assertions"].items():
        emitted.append((urn, _assertion_info(name, FEAST_URN)))
        emitted.append((urn, _assertion_run_event(urn, FEAST_URN, success=True)))
    emitted.append(
        (
            CONTRACT_URN,
            _contract_properties(FEAST_URN, list(a["assertions"].values())),
        )
    )
    emitted.append((CONTRACT_URN, _aspect("StatusClass", removed=False)))
    emitted.append(
        (CONTRACT_URN, _aspect("DataContractStatusClass", state="ACTIVE"))
    )
    return emitted


def _assertion_payload(assertion_urn: str) -> dict:
    return {
        "data": {
            "assertion": {
                "urn": assertion_urn,
                "runEvents": {
                    "runEvents": [
                        {
                            "runId": RUN_ID,
                            "asserteeUrn": FEAST_URN,
                            "result": {"type": "SUCCESS"},
                        }
                    ]
                },
            }
        }
    }


def _expected_read_result(sources: dict[str, str]) -> dict:
    return {
        "status": "success",
        "run_id": RUN_ID,
        "index_version": INDEX,
        "assets": _expected_assets(),
        "flow": _aspect(
            "DataFlowInfoClass",
            name="rag_index_pipeline",
            description="Operational knowledge, embeddings, and Feast",
            env="PROD",
        ),
        "sources": sources,
        "jobs": {
            "parse_sources": {
                "urn": JOB_PARSE_URN,
                "aspect": _job_io([SOURCE_URN], []),
            },
            "chunk": {
                "urn": JOB_CHUNK_URN,
                "aspect": _job_io([SOURCE_URN], [CHUNKS_URN]),
            },
            "postgres_upsert_candidate_and_pgvector_index": {
                "urn": JOB_UPSERT_URN,
                "aspect": _job_io([CHUNKS_URN], [VECTORS_URN]),
            },
            "publish_feast": {
                "urn": JOB_FEAST_URN,
                "aspect": _job_io([CHUNKS_URN, VECTORS_URN], [FEAST_URN]),
            },
        },
        "lineage": {
            CHUNKS_URN: _lineage_aspect([SOURCE_URN]),
            VECTORS_URN: _lineage_aspect([CHUNKS_URN]),
            FEAST_URN: _lineage_aspect([CHUNKS_URN, VECTORS_URN]),
        },
        "schema": _expected_candidate_schema_aspect(),
        "contract": _contract_properties(
            FEAST_URN,
            [
                ASSERTION_STORED_IDENTITY_URN,
                ASSERTION_FEAST_READBACK_URN,
                ASSERTION_CITED_SEARCH_URN,
            ],
        ),
        "contract_status": _aspect("DataContractStatusClass", state="ACTIVE"),
        "assertions": {
            "stored_identity": _assertion_payload(ASSERTION_STORED_IDENTITY_URN),
            "feast_readback": _assertion_payload(ASSERTION_FEAST_READBACK_URN),
            "cited_search": _assertion_payload(ASSERTION_CITED_SEARCH_URN),
        },
    }


def _published(monkeypatch, *, checks: dict | None = None):
    hub, emitter_mod, rag_mod = install_datahub(monkeypatch)
    monkeypatch.setattr(emitter_mod, "_now_ms", lambda: NOW_MS)
    sources = _sources()
    chosen_checks = _checks() if checks is None else checks
    rag_mod.publish_candidate(GMS, RUN_ID, INDEX, sources, chosen_checks)
    return hub, emitter_mod, rag_mod, sources


def test_assets_builds_exact_rag_graph_and_contract(monkeypatch) -> None:
    _, _, rag_mod = install_datahub(monkeypatch)

    assert rag_mod._assets(INDEX) == _expected_assets()


def test_candidate_job_urn_uses_the_rag_dag_stage_and_index(monkeypatch) -> None:
    _, _, rag_mod = install_datahub(monkeypatch)

    assert rag_mod._candidate_job("parse_sources", INDEX) == JOB_PARSE_URN
    assert rag_mod._candidate_job("chunk", INDEX) == JOB_CHUNK_URN
    assert (
        rag_mod._candidate_job("postgres_upsert_candidate_and_pgvector_index", INDEX)
        == JOB_UPSERT_URN
    )
    assert rag_mod._candidate_job("publish_feast", INDEX) == JOB_FEAST_URN


def test_publish_candidate_emits_complete_lineage_assertions_and_contract(
    monkeypatch,
) -> None:
    hub, emitter_mod, rag_mod = install_datahub(monkeypatch)
    monkeypatch.setattr(emitter_mod, "_now_ms", lambda: NOW_MS)
    sources = _sources()
    checks = {
        "cited_search": True,
        "stored_identity": True,
        "feast_readback": True,
    }

    rag_mod.publish_candidate(GMS, RUN_ID, INDEX, sources, checks)

    assert hub.servers == [GMS]
    assert hub.emitted() == _expected_candidate_emitted(sources)


def test_publish_candidate_rejects_missing_check_key(monkeypatch) -> None:
    hub, emitter_mod, rag_mod = install_datahub(monkeypatch)
    monkeypatch.setattr(emitter_mod, "_now_ms", lambda: NOW_MS)

    with pytest.raises(ValueError) as caught:
        rag_mod.publish_candidate(
            GMS,
            RUN_ID,
            INDEX,
            _sources(),
            {"stored_identity": True, "feast_readback": True},
        )

    assert str(caught.value) == "RAG assertions require three actual check results"
    assert hub.emitted() == []
    assert hub.servers == []


def test_publish_candidate_rejects_extra_check_key(monkeypatch) -> None:
    hub, emitter_mod, rag_mod = install_datahub(monkeypatch)
    monkeypatch.setattr(emitter_mod, "_now_ms", lambda: NOW_MS)

    with pytest.raises(ValueError) as caught:
        rag_mod.publish_candidate(
            GMS,
            RUN_ID,
            INDEX,
            _sources(),
            {
                "stored_identity": True,
                "feast_readback": True,
                "cited_search": True,
                "extra_check": True,
            },
        )

    assert str(caught.value) == "RAG assertions require three actual check results"
    assert hub.emitted() == []


def test_publish_candidate_rejects_non_bool_check_value(monkeypatch) -> None:
    hub, emitter_mod, rag_mod = install_datahub(monkeypatch)
    monkeypatch.setattr(emitter_mod, "_now_ms", lambda: NOW_MS)

    with pytest.raises(ValueError) as caught:
        rag_mod.publish_candidate(
            GMS,
            RUN_ID,
            INDEX,
            _sources(),
            {"stored_identity": True, "feast_readback": 1, "cited_search": True},
        )

    assert str(caught.value) == "RAG assertions require three actual check results"
    assert hub.emitted() == []


def test_emit_dataset_properties_emits_exact_properties(monkeypatch) -> None:
    hub, emitter_mod, _ = install_datahub(monkeypatch)
    lineage = emitter_mod.DataHubLineageEmitter(GMS)

    lineage.emit_dataset_properties(
        "urn:li:dataset:(urn:li:dataPlatform:file,vina_bim_shop.sop_manual.cand_7,PROD)",
        "SOP manuals",
        {"format": "markdown", "owner": "operations", "freshness": "daily"},
    )

    assert hub.servers == [GMS]
    assert hub.emitted() == [
        (
            "urn:li:dataset:(urn:li:dataPlatform:file,"
            "vina_bim_shop.sop_manual.cand_7,PROD)",
            {
                "_class": "DatasetPropertiesClass",
                "name": "SOP manuals",
                "customProperties": {
                    "format": "markdown",
                    "owner": "operations",
                    "freshness": "daily",
                },
            },
        )
    ]


def test_emit_schema_maps_native_types_and_emits_exact_schema(monkeypatch) -> None:
    hub, emitter_mod, _ = install_datahub(monkeypatch)
    lineage = emitter_mod.DataHubLineageEmitter(GMS)
    entity_urn = (
        "urn:li:dataset:(urn:li:dataPlatform:postgres,"
        "vina_bim_shop.orders.cand_7,PROD)"
    )
    native_types = {
        "zeta_amount": "decimal(10, 2)",
        "flag_active": "boolean",
        "event_day": "date",
        "event_ts": "timestamp",
        "counter": "bigint",
        "quantity": "integer",
        "score": "double",
        "ratio": "real",
        "small_count": "smallint",
        "tiny_flag": "tinyint",
        "label_text": "varchar(40)",
        "plain_text": "text",
    }
    raw_schema = (
        '{"fields": {"counter": "bigint", "event_day": "date", '
        '"event_ts": "timestamp", "flag_active": "boolean", '
        '"label_text": "varchar(40)", "plain_text": "text", '
        '"quantity": "integer", "ratio": "real", "score": "double", '
        '"small_count": "smallint", "tiny_flag": "tinyint", '
        '"zeta_amount": "decimal(10, 2)"}, "name": "order_schema"}'
    )
    field_specs = (
        ("zeta_amount", "decimal(10, 2)", "NumberTypeClass"),
        ("flag_active", "boolean", "BooleanTypeClass"),
        ("event_day", "date", "DateTypeClass"),
        ("event_ts", "timestamp", "TimeTypeClass"),
        ("counter", "bigint", "NumberTypeClass"),
        ("quantity", "integer", "NumberTypeClass"),
        ("score", "double", "NumberTypeClass"),
        ("ratio", "real", "NumberTypeClass"),
        ("small_count", "smallint", "NumberTypeClass"),
        ("tiny_flag", "tinyint", "NumberTypeClass"),
        ("label_text", "varchar(40)", "StringTypeClass"),
        ("plain_text", "text", "StringTypeClass"),
    )

    lineage.emit_schema(
        entity_urn=entity_urn,
        platform_urn="urn:li:dataPlatform:postgres",
        schema_name="order_schema",
        native_types=native_types,
    )

    assert hub.servers == [GMS]
    assert hub.emitted() == [
        (
            entity_urn,
            {
                "_class": "SchemaMetadataClass",
                "schemaName": "order_schema",
                "platform": "urn:li:dataPlatform:postgres",
                "version": 0,
                "hash": hashlib.sha256(raw_schema.encode("utf-8")).hexdigest(),
                "platformSchema": {
                    "_class": "OtherSchemaClass",
                    "rawSchema": raw_schema,
                },
                "fields": [
                    {
                        "_class": "SchemaFieldClass",
                        "fieldPath": name,
                        "type": {
                            "_class": "SchemaFieldDataTypeClass",
                            "type": {"_class": type_name},
                        },
                        "nativeDataType": native,
                        "nullable": True,
                    }
                    for name, native, type_name in field_specs
                ],
            },
        )
    ]


def test_emit_data_contract_emits_properties_status_and_active_state(
    monkeypatch,
) -> None:
    hub, emitter_mod, _ = install_datahub(monkeypatch)
    lineage = emitter_mod.DataHubLineageEmitter(GMS)

    lineage.emit_data_contract(
        urn="urn:li:dataContract:l03-cand_7",
        dataset_urn=FEAST_URN,
        quality_assertions=[
            ASSERTION_STORED_IDENTITY_URN,
            ASSERTION_CITED_SEARCH_URN,
        ],
    )

    assert hub.servers == [GMS]
    assert hub.emitted() == [
        (
            "urn:li:dataContract:l03-cand_7",
            {
                "_class": "DataContractPropertiesClass",
                "entity": FEAST_URN,
                "dataQuality": [
                    {
                        "_class": "DataQualityContractClass",
                        "assertion": ASSERTION_STORED_IDENTITY_URN,
                    },
                    {
                        "_class": "DataQualityContractClass",
                        "assertion": ASSERTION_CITED_SEARCH_URN,
                    },
                ],
            },
        ),
        (
            "urn:li:dataContract:l03-cand_7",
            {"_class": "StatusClass", "removed": False},
        ),
        (
            "urn:li:dataContract:l03-cand_7",
            {"_class": "DataContractStatusClass", "state": "ACTIVE"},
        ),
    ]


def test_read_candidate_returns_full_verified_result_and_calls_graphql(
    monkeypatch,
) -> None:
    hub, _, rag_mod, sources = _published(monkeypatch)
    calls: list[dict] = []
    responses: list = []

    class FakeResponse:
        def __init__(self, body: dict) -> None:
            self.body = body
            self.raise_calls = 0

        def raise_for_status(self) -> None:
            self.raise_calls += 1

        def json(self) -> dict:
            return self.body

    def fake_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        urn = json["variables"]["urn"]
        response = FakeResponse(_assertion_payload(urn))
        responses.append(response)
        calls.append({"url": url, "json": json, "timeout": timeout})
        return response

    import requests

    monkeypatch.setattr(requests, "post", fake_post)

    result = rag_mod.read_candidate(GMS + "/", RUN_ID, INDEX)

    assert hub.servers == [GMS, GMS + "/"]
    assert calls == [
        {
            "url": GMS + "/api/graphql",
            "json": {
                "query": EXPECTED_ASSERTIONS_QUERY,
                "variables": {"urn": ASSERTION_STORED_IDENTITY_URN},
            },
            "timeout": 10,
        },
        {
            "url": GMS + "/api/graphql",
            "json": {
                "query": EXPECTED_ASSERTIONS_QUERY,
                "variables": {"urn": ASSERTION_FEAST_READBACK_URN},
            },
            "timeout": 10,
        },
        {
            "url": GMS + "/api/graphql",
            "json": {
                "query": EXPECTED_ASSERTIONS_QUERY,
                "variables": {"urn": ASSERTION_CITED_SEARCH_URN},
            },
            "timeout": 10,
        },
    ]
    assert [response.raise_calls for response in responses] == [1, 1, 1]
    assert result == _expected_read_result(sources)


def test_read_candidate_graphql_preserves_non_slash_suffix_while_trimming_slashes(
    monkeypatch,
) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    calls: list[dict] = []
    server = "http://gms.example:8080/proxy-X/"

    class FakeResponse:
        def __init__(self, body: dict) -> None:
            self.body = body

        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return self.body

    def fake_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        urn = json["variables"]["urn"]
        calls.append({"url": url, "json": json, "timeout": timeout})
        return FakeResponse(_assertion_payload(urn))

    import requests

    monkeypatch.setattr(requests, "post", fake_post)

    result = rag_mod.read_candidate(server, RUN_ID, INDEX)

    assert hub.servers == [GMS, server]
    assert [call["url"] for call in calls] == [
        "http://gms.example:8080/proxy-X/api/graphql",
        "http://gms.example:8080/proxy-X/api/graphql",
        "http://gms.example:8080/proxy-X/api/graphql",
    ]
    assert result["status"] == "success"


@pytest.mark.parametrize(
    "case",
    (
        "wrong_run",
        "wrong_dataset",
        "failed_result",
        "null_result",
        "null_data",
        "null_assertion",
        "null_run_events",
    ),
)
def test_read_candidate_rejects_failed_graphql_assertion_evidence(
    monkeypatch, case: str
) -> None:
    _, _, rag_mod, _ = _published(monkeypatch)
    calls: list[dict] = []
    responses: list = []

    class FakeResponse:
        def __init__(self, body: dict) -> None:
            self.body = body
            self.raise_calls = 0

        def raise_for_status(self) -> None:
            self.raise_calls += 1

        def json(self) -> dict:
            return self.body

    def fake_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        urn = json["variables"]["urn"]
        if case == "wrong_run":
            body = {
                "data": {
                    "assertion": {
                        "urn": urn,
                        "runEvents": {
                            "runEvents": [
                                {
                                    "runId": "other-run",
                                    "asserteeUrn": FEAST_URN,
                                    "result": {"type": "SUCCESS"},
                                }
                            ]
                        },
                    }
                }
            }
        elif case == "wrong_dataset":
            body = {
                "data": {
                    "assertion": {
                        "urn": urn,
                        "runEvents": {
                            "runEvents": [
                                {
                                    "runId": RUN_ID,
                                    "asserteeUrn": CHUNKS_URN,
                                    "result": {"type": "SUCCESS"},
                                }
                            ]
                        },
                    }
                }
            }
        elif case == "failed_result":
            body = {
                "data": {
                    "assertion": {
                        "urn": urn,
                        "runEvents": {
                            "runEvents": [
                                {
                                    "runId": RUN_ID,
                                    "asserteeUrn": FEAST_URN,
                                    "result": {"type": "FAILURE"},
                                }
                            ]
                        },
                    }
                }
            }
        elif case == "null_result":
            body = {
                "data": {
                    "assertion": {
                        "urn": urn,
                        "runEvents": {
                            "runEvents": [
                                {
                                    "runId": RUN_ID,
                                    "asserteeUrn": FEAST_URN,
                                    "result": None,
                                }
                            ]
                        },
                    }
                }
            }
        elif case == "null_data":
            body = {"data": None}
        elif case == "null_assertion":
            body = {"data": {"assertion": None}}
        else:
            body = {
                "data": {
                    "assertion": {
                        "urn": urn,
                        "runEvents": None,
                    }
                }
            }
        response = FakeResponse(body)
        responses.append(response)
        calls.append({"url": url, "json": json, "timeout": timeout})
        return response

    import requests

    monkeypatch.setattr(requests, "post", fake_post)

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == (
        "DataHub assertion stored_identity has no passing result for run-2026-12-25"
    )
    assert len(calls) == 1
    assert calls[0] == {
        "url": GMS + "/api/graphql",
        "json": {
            "query": EXPECTED_ASSERTIONS_QUERY,
            "variables": {"urn": ASSERTION_STORED_IDENTITY_URN},
        },
        "timeout": 10,
    }
    assert [response.raise_calls for response in responses] == [1]


@pytest.mark.parametrize(
    "entity_urn, aspect_class_name",
    (
        (FLOW_URN, "DataFlowInfoClass"),
        (SOURCE_URN, "DatasetPropertiesClass"),
        (JOB_PARSE_URN, "DataJobInputOutputClass"),
        (JOB_CHUNK_URN, "DataJobInputOutputClass"),
        (JOB_UPSERT_URN, "DataJobInputOutputClass"),
        (JOB_FEAST_URN, "DataJobInputOutputClass"),
        (CHUNKS_URN, "UpstreamLineageClass"),
        (VECTORS_URN, "UpstreamLineageClass"),
        (FEAST_URN, "UpstreamLineageClass"),
        (FEAST_URN, "SchemaMetadataClass"),
        (CONTRACT_URN, "DataContractPropertiesClass"),
        (CONTRACT_URN, "DataContractStatusClass"),
    ),
)
def test_read_candidate_reports_missing_aspect_with_exact_error(
    monkeypatch, entity_urn: str, aspect_class_name: str
) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    del hub.aspects[(entity_urn, aspect_class_name)]

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == (
        f"DataHub aspect {aspect_class_name} is missing for {entity_urn}"
    )


def test_read_candidate_rejects_missing_source_digest_map(monkeypatch) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    hub.aspects[(SOURCE_URN, "DatasetPropertiesClass")].customProperties = None

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == "DataHub source digests are incomplete"


@pytest.mark.parametrize("count", (2, 4))
def test_read_candidate_rejects_wrong_source_digest_count(
    monkeypatch, count: int
) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    hub.aspects[(SOURCE_URN, "DatasetPropertiesClass")].customProperties = {
        f"doc_{number}": hashlib.sha256(f"doc_{number}".encode("utf-8")).hexdigest()
        for number in range(count)
    }

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == "DataHub source digests are incomplete"


@pytest.mark.parametrize("length", (63, 65))
def test_read_candidate_rejects_source_digest_of_wrong_length(
    monkeypatch, length: int
) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    hub.aspects[(SOURCE_URN, "DatasetPropertiesClass")].customProperties = {
        "operational_knowledge": hashlib.sha256(b"valid digest").hexdigest(),
        "sop_manual": hashlib.sha256(b"another digest").hexdigest(),
        "supplier_catalog": "a" * length,
    }

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == "DataHub source digests are incomplete"


@pytest.mark.parametrize(
    "field_name",
    ("inputDatasets", "outputDatasets"),
)
def test_read_candidate_rejects_job_lineage_mismatch(
    monkeypatch, field_name: str
) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    aspect = hub.aspects[(JOB_CHUNK_URN, "DataJobInputOutputClass")]
    if field_name == "inputDatasets":
        aspect.inputDatasets = [
            "urn:li:dataset:(urn:li:dataPlatform:file,vina_bim_shop.wrong.cand_7,PROD)"
        ]
    else:
        aspect.outputDatasets = [
            "urn:li:dataset:(urn:li:dataPlatform:postgres,"
            "vina_bim_shop.wrong_chunks.cand_7,PROD)"
        ]

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == "DataHub job lineage differs for chunk"


def test_read_candidate_rejects_dataset_lineage_mismatch(monkeypatch) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    aspect = hub.aspects[(FEAST_URN, "UpstreamLineageClass")]
    aspect.upstreams = aspect.upstreams[:1]

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == (
        f"DataHub dataset lineage differs for {FEAST_URN}"
    )


def test_read_candidate_rejects_feast_schema_mismatch(monkeypatch) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    schema = hub.aspects[(FEAST_URN, "SchemaMetadataClass")]
    schema.fields[0].nativeDataType = "boolean"

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == "DataHub Feast schema differs"


@pytest.mark.parametrize(
    "case",
    ("entity", "status", "data_quality", "data_quality_none"),
)
def test_read_candidate_rejects_contract_mismatch(monkeypatch, case: str) -> None:
    hub, _, rag_mod, _ = _published(monkeypatch)
    contract = hub.aspects[(CONTRACT_URN, "DataContractPropertiesClass")]
    status = hub.aspects[(CONTRACT_URN, "DataContractStatusClass")]
    if case == "entity":
        contract.entity = (
            "urn:li:dataset:(urn:li:dataPlatform:feast,"
            "vina_bim_shop.other_lookup.cand_7,PROD)"
        )
    elif case == "status":
        status.state = "INACTIVE"
    elif case == "data_quality":
        contract.dataQuality = contract.dataQuality[:1]
    else:
        contract.dataQuality = None

    with pytest.raises(RuntimeError) as caught:
        rag_mod.read_candidate(GMS, RUN_ID, INDEX)

    assert str(caught.value) == "DataHub RAG contract differs"


def test_publish_active_emits_and_returns_exact_active_job(monkeypatch) -> None:
    hub, _, rag_mod = install_datahub(monkeypatch)

    result = rag_mod.publish_active(GMS, INDEX, ACTIVE_RUN_ID)

    info = _aspect(
        "DataJobInfoClass",
        name="promote_compare_and_swap",
        description="Active index cand_7, Airflow run-active-9",
        flowUrn=FLOW_URN,
        type="BATCH_SCHEDULED",
        env="PROD",
    )
    lineage = _job_io([FEAST_URN], [])
    assert hub.servers == [GMS, GMS]
    assert hub.emitted() == [
        (PROMOTE_JOB_URN, info),
        (PROMOTE_JOB_URN, lineage),
    ]
    assert result == {
        "run_id": ACTIVE_RUN_ID,
        "index_version": INDEX,
        "job": PROMOTE_JOB_URN,
        "lineage": _job_io([FEAST_URN], []),
        "info": _aspect(
            "DataJobInfoClass",
            name="promote_compare_and_swap",
            description="Active index cand_7, Airflow run-active-9",
            flowUrn=FLOW_URN,
            type="BATCH_SCHEDULED",
            env="PROD",
        ),
    }


@pytest.mark.parametrize(
    "failure",
    ("missing_lineage", "wrong_lineage", "missing_info", "wrong_description"),
)
def test_publish_active_rejects_different_readback(
    monkeypatch, failure: str
) -> None:
    _, _, rag_mod = install_datahub(monkeypatch)
    graph_module = sys.modules["datahub.ingestion.graph.client"]

    class FakeGraph:
        def __init__(self, *, config) -> None:
            self.config = config

        def get_aspect(self, *, entity_urn: str, aspect_type):
            assert entity_urn == PROMOTE_JOB_URN
            if aspect_type.__name__ == "DataJobInputOutputClass":
                if failure == "missing_lineage":
                    return None
                inputs = (
                    ["urn:li:dataset:(urn:li:dataPlatform:feast,other,PROD)"]
                    if failure == "wrong_lineage"
                    else [FEAST_URN]
                )
                return SimpleNamespace(
                    inputDatasets=inputs,
                    to_obj=lambda: {"inputDatasets": inputs},
                )
            if aspect_type.__name__ == "DataJobInfoClass":
                if failure == "missing_info":
                    return None
                description = (
                    "Active index stale, Airflow old-run"
                    if failure == "wrong_description"
                    else "Active index cand_7, Airflow run-active-9"
                )
                return SimpleNamespace(
                    description=description,
                    to_obj=lambda: {"description": description},
                )
            raise AssertionError(aspect_type)

    monkeypatch.setattr(graph_module, "DataHubGraph", FakeGraph)

    with pytest.raises(RuntimeError) as caught:
        rag_mod.publish_active(GMS, INDEX, ACTIVE_RUN_ID)

    assert str(caught.value) == "DataHub active index readback differs"
