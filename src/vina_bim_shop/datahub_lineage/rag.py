"""Publish and verify DataHub metadata for a real analyst index run."""

from __future__ import annotations

from .emitter import DataHubLineageEmitter, datajob_urn

DAG = "rag_index_pipeline"
CHECKS = ("stored_identity", "feast_readback", "cited_search")
SCHEMA = {
    "index_version": "string", "chunk_id": "string", "document_id": "string",
    "version": "string", "category": "string", "source_path": "string", "content": "string",
    "content_sha256": "string", "effective_from": "string (UTC ISO 8601)", "effective_to": "string (UTC ISO 8601)",
    "embedding": "array<float32>",
}
ASSERTIONS_QUERY = """
query RAGAssertions($urn: String!) {
  assertion(urn: $urn) {
    urn
    runEvents(limit: 100) {
      runEvents { runId asserteeUrn result { type } }
    }
  }
}
"""


def _assets(index: str) -> dict:
    def dataset(platform: str, name: str) -> str:
        """Return the dataset URN of a RAG asset; the index version is part of the name."""
        return f"urn:li:dataset:(urn:li:dataPlatform:{platform},vina_bim_shop.{name}.{index},PROD)"

    source = dataset("file", "operational_knowledge")
    chunks = dataset("postgres", "rag_chunks")
    vectors = dataset("postgres", "rag_embeddings")
    feast = dataset("feast", "rag_chunk_lookup")
    return {
        "source": source, "chunks": chunks, "vectors": vectors, "feast": feast,
        "edges": {chunks: [source], vectors: [chunks], feast: [chunks, vectors]},
        "jobs": {
            "parse_sources": ([source], []),
            "chunk": ([source], [chunks]),
            "postgres_upsert_candidate_and_pgvector_index": ([chunks], [vectors]),
            "publish_feast": ([chunks, vectors], [feast]),
        },
        "assertions": {name: f"urn:li:assertion:l03-{index}-{name}" for name in CHECKS},
        "contract": f"urn:li:dataContract:l03-{index}",
    }


def _candidate_job(stage: str, index: str) -> str:
    return datajob_urn(DAG, f"{stage}__{index}")


def publish_candidate(gms_url: str, run_id: str, index: str, sources: dict, checks: dict) -> None:
    """Send lineage, schema, assertions and contract of a candidate index; needs all three check results."""
    if set(checks) != set(CHECKS) or any(not isinstance(value, bool) for value in checks.values()):
        raise ValueError("RAG assertions require three actual check results")
    emitter = DataHubLineageEmitter(gms_url)
    assets = _assets(index)
    flow = datajob_urn(DAG)
    emitter.emit_dataflow(entity_urn=flow, name=DAG, description="Operational knowledge, embeddings, and Feast")
    for stage, (inputs, outputs) in assets["jobs"].items():
        emitter.emit_datajob(
            entity_urn=_candidate_job(stage, index), flow_urn=flow, name=stage,
            description=f"Airflow {run_id}, index {index}", input_urns=inputs, output_urns=outputs,
        )
    for output, upstream in assets["edges"].items():
        emitter.emit_upstream_lineage(output, upstream)
    emitter.emit_dataset_properties(
        assets["source"], "Operational knowledge sources", sources,
    )
    emitter.emit_schema(
        entity_urn=assets["feast"], platform_urn="urn:li:dataPlatform:feast",
        schema_name="rag_chunk_lookup", native_types=SCHEMA,
    )
    for name, urn in assets["assertions"].items():
        emitter.emit_assertion(urn, assets["feast"], name, checks[name], run_id=run_id)
    emitter.emit_data_contract(
        urn=assets["contract"], dataset_urn=assets["feast"], quality_assertions=list(assets["assertions"].values()),
    )


def read_candidate(gms_url: str, run_id: str, index: str) -> dict:
    """Read the candidate metadata back from DataHub; raise when any part is missing, differs or did not pass."""
    import requests
    from datahub.ingestion.graph.client import DatahubClientConfig, DataHubGraph
    from datahub.metadata.schema_classes import (
        DataContractPropertiesClass, DataContractStatusClass, DataJobInputOutputClass,
        DataFlowInfoClass, DatasetPropertiesClass, SchemaMetadataClass, UpstreamLineageClass,
    )

    assets = _assets(index)
    graph = DataHubGraph(config=DatahubClientConfig(server=gms_url))

    def require(urn: str, aspect_type):
        """Return one aspect of an entity, or raise when DataHub does not have it."""
        aspect = graph.get_aspect(entity_urn=urn, aspect_type=aspect_type)
        if aspect is None:
            raise RuntimeError(f"DataHub aspect {aspect_type.__name__} is missing for {urn}")
        return aspect

    flow = require(datajob_urn(DAG), DataFlowInfoClass)
    sources = require(assets["source"], DatasetPropertiesClass)
    digests = sources.customProperties or {}
    if len(digests) != 3 or any(len(digest) != 64 for digest in digests.values()):
        raise RuntimeError("DataHub source digests are incomplete")
    jobs = {}
    for stage, (inputs, outputs) in assets["jobs"].items():
        aspect = require(_candidate_job(stage, index), DataJobInputOutputClass)
        if set(aspect.inputDatasets) != set(inputs) or set(aspect.outputDatasets) != set(outputs):
            raise RuntimeError(f"DataHub job lineage differs for {stage}")
        jobs[stage] = {"urn": _candidate_job(stage, index), "aspect": aspect.to_obj()}
    edges = {}
    for output, upstream in assets["edges"].items():
        aspect = require(output, UpstreamLineageClass)
        if {row.dataset for row in aspect.upstreams} != set(upstream):
            raise RuntimeError(f"DataHub dataset lineage differs for {output}")
        edges[output] = aspect.to_obj()
    schema = require(assets["feast"], SchemaMetadataClass)
    if {field.fieldPath: field.nativeDataType for field in schema.fields} != SCHEMA:
        raise RuntimeError("DataHub Feast schema differs")
    contract = require(assets["contract"], DataContractPropertiesClass)
    status = require(assets["contract"], DataContractStatusClass)
    if contract.entity != assets["feast"] or status.state != "ACTIVE" or {
        row.assertion for row in contract.dataQuality or []
    } != set(assets["assertions"].values()):
        raise RuntimeError("DataHub RAG contract differs")
    events = {}
    for name, urn in assets["assertions"].items():
        response = requests.post(
            gms_url.rstrip("/") + "/api/graphql",
            json={"query": ASSERTIONS_QUERY, "variables": {"urn": urn}}, timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
        assertion = (payload.get("data") or {}).get("assertion") or {}
        rows = (assertion.get("runEvents") or {}).get("runEvents") or []
        if not any(
            row["runId"] == run_id and row["asserteeUrn"] == assets["feast"]
            and (row["result"] or {}).get("type") == "SUCCESS" for row in rows
        ):
            raise RuntimeError(f"DataHub assertion {name} has no passing result for {run_id}")
        events[name] = payload
    return {
        "status": "success", "run_id": run_id, "index_version": index, "assets": assets,
        "flow": flow.to_obj(), "sources": digests, "jobs": jobs, "lineage": edges, "schema": schema.to_obj(), "contract": contract.to_obj(),
        "contract_status": status.to_obj(), "assertions": events,
    }


def publish_active(gms_url: str, index: str, run_id: str) -> dict:
    """Record the active index on the promotion job, then read it back and raise if it differs."""
    from datahub.ingestion.graph.client import DatahubClientConfig, DataHubGraph
    from datahub.metadata.schema_classes import DataJobInfoClass, DataJobInputOutputClass

    assets = _assets(index)
    job = datajob_urn(DAG, "promote_compare_and_swap")
    DataHubLineageEmitter(gms_url).emit_datajob(
        entity_urn=job, flow_urn=datajob_urn(DAG), name="promote_compare_and_swap",
        description=f"Active index {index}, Airflow {run_id}", input_urns=[assets["feast"]], output_urns=[],
    )
    graph = DataHubGraph(config=DatahubClientConfig(server=gms_url))
    result = graph.get_aspect(entity_urn=job, aspect_type=DataJobInputOutputClass)
    info = graph.get_aspect(entity_urn=job, aspect_type=DataJobInfoClass)
    if result is None or result.inputDatasets != [assets["feast"]] or info is None or (
        info.description != f"Active index {index}, Airflow {run_id}"
    ):
        raise RuntimeError("DataHub active index readback differs")
    return {"run_id": run_id, "index_version": index, "job": job, "lineage": result.to_obj(), "info": info.to_obj()}
