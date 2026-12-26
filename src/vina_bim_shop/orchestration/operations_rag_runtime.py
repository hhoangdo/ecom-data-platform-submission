"""Run each analyst index stage with its own production dependencies."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from vina_bim_shop.llm.contracts import IndexBuildReport, KnowledgeChunk, KnowledgeDocumentVersion
from vina_bim_shop.llm.indexing import RagIndexPipeline, operations_index_version, parse_operations_sources
from vina_bim_shop.llm.adapters.operations_rag import (
    OperationsStore, embedding_config_sha256, operations_pipeline, verified_bundle, verified_model,
)


OPERATIONS_STAGES = (
    "parse_sources", "chunk", "embed", "postgres_upsert_candidate_and_pgvector_index",
    "publish_feast", "validate", "publish_candidate_governance",
    "promote_compare_and_swap", "emit_active_lineage_and_read_back",
)


def _save(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(payload, sort_keys=True, indent=2, default=str) + "\n", encoding="utf-8")
    draft.replace(path)


def run_stage(stage: str, **context) -> dict:
    """Run one stage from the previous stage's saved state and return the path of the new state file.

    On an error, save a failure record with the error type and raise the error again.
    """
    from .rag_index_pipeline import operations_run_config

    run = context["dag_run"]
    config = operations_run_config(run.conf)
    run_id = run.run_id
    run_key = hashlib.sha256(run_id.encode()).hexdigest()
    handoff = config.handoff_root / run_key
    ti = context["ti"]
    position = OPERATIONS_STAGES.index(stage)
    if position == 0:
        state = {}
    else:
        predecessor = OPERATIONS_STAGES[position - 1]
        previous = handoff / f"{predecessor}.json"
        observed = ti.xcom_pull(task_ids=predecessor, key="return_value")
        if not observed or observed.get("handoff") != str(previous):
            raise RuntimeError(f"Missing stage handoff for {predecessor} in {run_id}")
        state = json.loads(previous.read_text(encoding="utf-8"))

    try:
        result = asyncio.run(_execute(stage, config, run_id, state))
    except Exception as error:
        _save(config.evidence_root / "airflow" / f"{stage}-failure-{ti.try_number}.json", {
            "run_id": run_id, "stage": stage, "index_version": state.get("index_version"),
            "error_type": type(error).__name__,
        })
        raise
    written = handoff / f"{stage}.json"
    _save(written, state)
    _save(config.evidence_root / "airflow" / f"{stage}.json", {"run_id": run_id, **result})
    print(json.dumps({"run_id": run_id, **result}, default=str))
    return {"handoff": str(written)}


async def _execute(stage: str, config, run_id: str, state: dict) -> dict:
    if stage == "parse_sources":
        versions = parse_operations_sources(config.source_root)
        _, files = verified_model()
        index = operations_index_version(versions, model_files=files)
        if config.promote and config.expected_index_version != index:
            raise ValueError("Computed index differs from the approved candidate")
        state.update(
            versions=[v.model_dump(mode="json") for v in versions], index_version=index,
            model_files=files, effective_at=datetime.now(UTC).isoformat(),
        )
        snapshot = config.evidence_root / "sources"
        snapshot.mkdir(parents=True, exist_ok=True)
        for version in versions:
            raw = version.source_path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != version.source_sha256:
                raise ValueError(f"Source changed during ingestion: {version.source_path}")
            destination = snapshot / version.source_path.name
            if destination.exists():
                if destination.read_bytes() != raw:
                    raise ValueError(f"Evidence path contains a different source: {destination}")
            else:
                destination.write_bytes(raw)
        return {"index_version": index, "document_count": len(versions), "model_files": files}

    index = state["index_version"]
    versions = [KnowledgeDocumentVersion.model_validate_json(json.dumps(v)) for v in state["versions"]]
    if stage == "chunk":
        pipeline, files = operations_pipeline()
        if files != state["model_files"]:
            raise ValueError("Tokenizer files changed after ingestion")
        chunks = pipeline.chunk_candidate_sources(versions)
        state["chunks"] = [c.model_dump(mode="json") for c in chunks]
        return {"index_version": index, "chunk_count": len(chunks)}

    chunks = [KnowledgeChunk.model_validate_json(json.dumps(c)) for c in state["chunks"]]
    if stage == "embed":
        pipeline, files = operations_pipeline()
        if files != state["model_files"]:
            raise ValueError("Model files changed after chunking")
        vectors = await pipeline.embed_candidate_chunks(chunks)
        state["vectors"] = vectors
        return {"index_version": index, "chunk_count": len(chunks), "embedding_dimension": 384}

    store = OperationsStore.from_environment()
    if stage == "postgres_upsert_candidate_and_pgvector_index":
        pipeline = RagIndexPipeline(candidate_store=store)
        vectors = state.pop("vectors")
        report = pipeline.build_candidate_report(index, versions, chunks, vectors)
        # Embedder identity is independent of the corpus, so shared chunks can reuse the same vector.
        report = report.model_copy(update={"embedding_config_sha256": embedding_config_sha256(state["model_files"])})
        for version in versions:
            version.source_path = Path("data/knowledge/operations") / version.source_path.name
        await pipeline.persist_candidate(report, versions, chunks, vectors)
        state["report"] = report.model_dump(mode="json")
        _save(config.evidence_root / "build-report.json", state["report"])
        return {"index_version": index, "chunk_count": len(chunks)}

    report = IndexBuildReport.model_validate(state["report"])
    if stage == "publish_feast":
        bundle = verified_bundle(config.section03_manifest, config.section03_manifest_sha256)
        return {"index_version": index, **await store.publish(index, bundle)}

    if stage == "validate":
        bundle = verified_bundle(config.section03_manifest, config.section03_manifest_sha256)
        matches = await store.validate_release(report)
        pipeline, files = operations_pipeline()
        if files != state["model_files"]:
            raise ValueError("Query model differs from the index build")
        cases = await store.cases(index, pipeline, datetime.fromisoformat(state["effective_at"]))
        customers = await store.customer_examples(bundle)
        known = customers["known"] or {}
        checks = {
            "stored_identity": len(matches) == report.chunk_count,
            "feast_readback": known.get("f_customer_total_orders_90d") == 2
            and str(known.get("event_timestamp")) in {"2026-04-24 23:59:00+00:00", "2026-04-24T23:59:00+00:00"}
            and customers["unknown"] is None,
            "cited_search": all(case["passed"] for case in cases),
        }
        validation = {
            "run_id": run_id, "index_version": index, "checks": checks, "cases": cases,
            "customers": customers, "embeddings": report.embedding_sha256,
        }
        _save(config.evidence_root / "validation.json", validation)
        if not all(checks.values()):
            raise ValueError("Stored index, Feast readback, or cited search did not pass")
        state["checks"] = checks
        state["validation_sha256"] = hashlib.sha256((config.evidence_root / "validation.json").read_bytes()).hexdigest()
        return {"index_version": index, "checks": checks}

    if stage == "publish_candidate_governance":
        from vina_bim_shop.datahub_lineage.rag import publish_candidate, read_candidate

        gms = os.environ["EDAI2_DATAHUB_GMS_URL"]
        publish_candidate(gms, run_id, index, report.source_sha256, state["checks"])
        for attempt in range(6):
            try:
                observed = read_candidate(gms, run_id, index)
                break
            except RuntimeError:
                if attempt == 5:
                    raise
                await asyncio.sleep(2)
        _save(config.evidence_root / "datahub" / "candidate.json", observed)
        await store.record_governance(run_id, index, state["validation_sha256"])
        return {"index_version": index, "datahub": "verified"}

    if not config.promote:
        return {"index_version": index, "promotion": "not-requested"}
    if stage == "promote_compare_and_swap":
        await store.activate(run_id, index, config.expected_active_version)
        return {"index_version": index, "previous_active_version": config.expected_active_version}

    from vina_bim_shop.datahub_lineage.rag import publish_active

    observed = await store.publish_active_if_current(
        index, run_id, lambda: publish_active(os.environ["EDAI2_DATAHUB_GMS_URL"], index, run_id),
    )
    _save(config.evidence_root / "datahub" / "active.json", observed)
    return {"index_version": index, "active_lineage": "verified"}

async def readback(index: str, manifest: Path, effective_at: str | None, output: Path) -> dict:
    """Check a stored index against Feast, run the search cases and save the result; raise if it is unknown."""
    bundle = verified_bundle(manifest)
    store = OperationsStore.from_environment()
    pipeline, files = operations_pipeline()
    rows = await store.candidate_rows(index)
    if not rows:
        raise ValueError("Unknown candidate index")
    await store.check_online_rows(index, rows)
    clock = datetime.fromisoformat(effective_at) if effective_at else datetime.now(UTC)
    if clock.utcoffset() != UTC.utcoffset(clock):
        raise ValueError("The readback time must be UTC")
    result = {
        "index_version": index, "active_index_version": await store.active_version(),
        "section03_manifest_sha256": bundle.manifest_sha256,
        "feast_repo": store.feast_repo, "embedding_files": files,
        "cases": await store.cases(index, pipeline, clock),
        "customers": await store.customer_examples(bundle),
        "chunks": [{
            "chunk_id": row["chunk_id"], "content_sha256": row["content_sha256"],
            "embedding_sha256": row["embedding_sha256"],
        } for row in rows],
    }
    _save(output, result)
    return result
