"""Publish saved Great Expectations results to DataHub as assertions and data contracts."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from vina_bim_shop.datahub_lineage.emitter import DataHubLineageEmitter, ice_urn
from vina_bim_shop.datahub_lineage.coursework_pipelines import (
    ASSERTION_TARGETS,
    COURSEWORK_SCHEMA_TARGETS,
    coursework_assertion_specs,
)

GX_ARTIFACTS_GLOB = "evidence/08_airflow_gx/runs/hourly_batch_lakehouse/**/quality/*.json"
REPO_ROOT = Path(__file__).resolve().parents[3]
COURSEWORK_PIPELINE_ROOT = REPO_ROOT / "evidence" / "08_airflow_gx" / "coursework_pipeline"


def _find_gx_quality_artifacts() -> list[Path]:
    matches = sorted(REPO_ROOT.glob("evidence/08_airflow_gx/runs/*/quality/*.json"))
    matches += sorted(REPO_ROOT.glob("evidence/05_spark_batch/gx/*.json"))
    return matches


def _load_gx_results(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _latest_successful_coursework_run() -> Path | None:
    manifests = sorted(
        COURSEWORK_PIPELINE_ROOT.glob("*/run_manifest.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for manifest_path in manifests:
        data = _load_gx_results(manifest_path)
        stages = data.get("stages", []) if data else []
        if len(stages) == 6 and all(stage.get("state") == "success" for stage in stages):
            return manifest_path.parent
    return None


def _run_timestamp_ms(run_id: str, *, run_root: Path | None = None) -> int:
    compact = re.search(r"(\d{8}T\d{6}Z)", run_id)
    if compact:
        return int(datetime.strptime(compact.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp() * 1000)
    iso = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.\d+)?([+-]\d{2}:\d{2}|Z)", run_id)
    if iso:
        return int(datetime.fromisoformat(f"{iso.group(1)}{'+00:00' if iso.group(2) == 'Z' else iso.group(2)}").timestamp() * 1000)
    if run_root is not None:
        for artifact_name in ("dp3_validate.json", "dp2_validate.json", "dp1_validate.json"):
            try:
                artifact = json.loads((run_root / artifact_name).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            candidate = artifact.get("feature_cutoff_ts") or (artifact.get("window") or {}).get("end_ts")
            if not isinstance(candidate, str):
                continue
            timestamp = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            return int(timestamp.timestamp() * 1000)
    raise ValueError(f"Could not derive a deterministic timestamp from coursework run ID {run_id!r}")


def emit_coursework_assertions_to_datahub(
    gms_url: str = "http://datahub-gms:8080",
    *,
    stage_root: Path | None = None,
    expected_run_id: str | None = None,
) -> dict[str, Any]:
    """Send schemas and assertions for one run, by default the latest successful one, and return a status.

    Contracts are sent and read back only when `expected_run_id` is given. Most errors return `failed`.
    """
    if expected_run_id is None:
        run_root = _latest_successful_coursework_run()
    else:
        if expected_run_id in {"", ".", ".."} or "/" in expected_run_id or "\\" in expected_run_id:
            raise ValueError("Coursework run ID must be one path component")
        run_root = (stage_root or COURSEWORK_PIPELINE_ROOT) / expected_run_id
    if run_root is None:
        return {"status": "failed", "reason": "No successful six-stage coursework pipeline run found"}

    contracts: dict[str, dict[str, Any]] = {}
    try:
        specs = coursework_assertion_specs(run_root, expected_run_id=expected_run_id)
        emitter = DataHubLineageEmitter(gms_url)
        for dataset_urn, field_names in COURSEWORK_SCHEMA_TARGETS.items():
            platform_urn = "urn:li:dataPlatform:s3" if ":s3," in dataset_urn else "urn:li:dataPlatform:iceberg"
            schema_name = dataset_urn.split(",")[1].removeprefix("vina_bim_shop.")
            native_types = dict.fromkeys(field_names, "string")
            if expected_run_id is not None and platform_urn == "urn:li:dataPlatform:iceberg":
                from vina_bim_shop.lakehouse.spark.trino import execute_trino_query

                description = execute_trino_query(f"describe iceberg.gold.{schema_name}")
                actual_types = {row[0]: row[1] for row in description["rows"]}
                native_types = {field: actual_types[field] for field in field_names}
            emitter.emit_schema(
                entity_urn=dataset_urn,
                platform_urn=platform_urn,
                schema_name=schema_name,
                native_types=native_types,
            )
        for spec in specs:
            emitter.emit_assertion(
                assertion_urn=f"urn:li:assertion:{spec['assertion_id']}",
                dataset_urn=str(spec["dataset_urn"]),
                assertion_type=str(spec["assertion_type"]),
                success=bool(spec["success"]),
                column=str(spec["column"]),
                run_id=str(spec["run_id"]),
                timestamp_ms=_run_timestamp_ms(str(spec["run_id"]), run_root=run_root),
            )
        if expected_run_id is not None:
            from datahub.ingestion.graph.client import DatahubClientConfig, DataHubGraph
            from datahub.metadata.schema_classes import DataContractPropertiesClass, DataContractStatusClass

            graph = DataHubGraph(config=DatahubClientConfig(server=gms_url))
            for job_id, target in ASSERTION_TARGETS.items():
                dataset_urn = target["representative_output"]
                assertion_urns = [
                    f"urn:li:assertion:{spec['assertion_id']}"
                    for spec in specs if spec["dataset_urn"] == dataset_urn
                ]
                contract_urn = f"urn:li:dataContract:coursework_{job_id}"
                emitter.emit_data_contract(
                    urn=contract_urn, dataset_urn=dataset_urn, quality_assertions=assertion_urns,
                )
                properties = graph.get_aspect(entity_urn=contract_urn, aspect_type=DataContractPropertiesClass)
                status = graph.get_aspect(entity_urn=contract_urn, aspect_type=DataContractStatusClass)
                if (
                    properties is None
                    or properties.entity != dataset_urn
                    or {item.assertion for item in properties.dataQuality or []} != set(assertion_urns)
                    or status is None
                    or status.state != "ACTIVE"
                ):
                    raise RuntimeError(f"Published DataHub contract could not be verified: {contract_urn}")
                contracts[job_id] = {"urn": contract_urn, "dataset": dataset_urn, "assertions": assertion_urns}
    except Exception as exc:
        return {"status": "failed", "reason": str(exc), "source_run_root": str(run_root)}

    return {
        "status": "success",
        "source_run_id": str(specs[0]["run_id"]),
        "source_run_root": str(run_root),
        "assertions_emitted": len(specs),
        "contracts": contracts,
        "assertion_urns": [f"urn:li:assertion:{spec['assertion_id']}" for spec in specs],
    }


def emit_gx_assertions_to_datahub(gms_url: str = "http://datahub-gms:8080") -> dict[str, Any]:
    """Send an assertion for each result in the saved GX reports; return counts and errors by file.

    An assertion that fails to send is skipped, so only the count shows the loss.
    """
    emitter = DataHubLineageEmitter(gms_url)
    artifacts = _find_gx_quality_artifacts()
    results: dict[str, Any] = {"files_found": len(artifacts), "assertions_emitted": 0}

    for path in artifacts:
        try:
            data = _load_gx_results(path)
            if not data:
                continue
            _emit_from_gx_data(emitter, data, results, path.name)
        except Exception as exc:
            results[f"error_{path.name}"] = str(exc)

    return results


def _emit_from_gx_data(
    emitter: DataHubLineageEmitter,
    data: dict[str, Any],
    results: dict[str, Any],
    source_name: str,
) -> None:
    for table_name, validation_results in data.get("validations", {}).items():
        dataset_urn = ice_urn(table_name)
        if not validation_results:
            continue
        for idx, result in enumerate(validation_results):
            if not isinstance(result, dict):
                continue
            expectation_info = result.get("expectation_config", {})
            exp_type = expectation_info.get("expectation_type", "unknown")
            if isinstance(exp_type, dict):
                exp_type = exp_type.get("expectation_type", "unknown")
            col = expectation_info.get("kwargs", {}).get("column", "")
            success = result.get("success", False)
            assertion_urn = f"urn:li:assertion:gx_{table_name}.{exp_type}.{col}.{idx}"
            try:
                emitter.emit_assertion(
                    assertion_urn=assertion_urn,
                    dataset_urn=dataset_urn,
                    assertion_type=exp_type,
                    success=success,
                    column=col,
                )
                results["assertions_emitted"] += 1
            except Exception:
                pass
        try:
            emitter.emit_tag(dataset_urn, "quality_gate")
        except Exception:
            pass
