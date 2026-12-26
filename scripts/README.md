# Script Inventory

This directory contains command-line entry points for the local coursework platform.
Official commands stay on `main` because README, deliverables, tests, Airflow/runtime
launchers, or reproducible evidence flows still reference them.

Do not move or delete a script from `main` unless its README, deliverable, test, DAG,
and runtime references have been removed or replaced in the same change.

## Convenience Make Targets

The repository also ships a root [Makefile](../Makefile) that provides a `make + verb` shortcut for the most common commands. It delegates to the official scripts below and to `scripts/ctl.py` for the Docker Compose lifecycle. The compose wrapper expands documented profile bundles and prebuilds shared images where needed, while the classification tables in this README remain the source of truth for which scripts are official.

| Make target | Underlying script or command |
| --- | --- |
| `make install` | `uv sync` |
| `make generate` | `scripts/generate/run_generator.py` (with `SCALE`, `MODE`, `SEED` variables) |
| `make generate-section03` | `scripts/generate/run_generator.py --config configs/generator/base.yaml` (with `SCALE` and `SEED`) |
| `make build-section03-dbt` | `scripts/analytics/run_section03_dbt.py --config configs/generator/base.yaml --scale SCALE` |
| `make test-section03` | `tests/unit/test_section03_drift.py` and `tests/integration/test_section03_generator.py` |
| `make build-dbt` | `uv run dbt build --project-dir infra/analytics/dbt --profiles-dir infra/analytics/dbt` |
| `make test` | `uv run pytest` |
| `make finalize` | `scripts/qa/finalize_sections_01_02.py` |
| `make reset` | `scripts/qa/reset_all.py` (forwards `RESET_FLAGS=...`) |
| `make up-<profile>` / `make down-<profile>` | `scripts/ctl.py compose up <profile>` / `scripts/ctl.py compose down <profile>` for `ingestion`, `lakehouse`, `batch`, `streaming`, `serving`, `orchestration`, `governance`, and `all`; dependent profiles expand to the documented staged bundles. |

Run `make help` at any time to print the full catalog.

## Classification Policy

| Class | Meaning |
| --- | --- |
| `official-main` | Supported command or runtime entry point required by official docs, tests, DAG/runtime launchers, or evidence generation. |
| `develop-only candidate` | Debug, manual, duplicate, screenshot, or destructive helper with no current official references; queued for a later `develop` move. |
| `needs-review` | Documented or tested today, but risky/destructive enough that a human should decide before it moves or becomes fully official. |

## Official Main Scripts

| Script | Why it stays on `main` |
| --- | --- |
| `scripts/analytics/benchmark_duckdb_index.py` | Runs the isolated DuckDB ART-index benchmark without mutating the canonical dbt database. |
| `scripts/analytics/run_section03_dbt.py` | Derives Section 03 dbt variables from the validated generator configuration and builds the required Gold graph. |
| `scripts/datahub/capture_evidence.py` | Referenced by the DataHub governance deliverable for official governance evidence. |
| `scripts/datahub/restore_search_indices.py` | Restores DataHub search indices and verifies representative datasets are indexed after recovery. |
| `scripts/datahub/restore_search_indices.py` | Replays persisted DataHub metadata through GMS to restore indexed-search evidence after a governed runtime recovery. |
| `scripts/feast/load_section03.py` | Strict Section 03 verification and activation command required by the drift workload contract. |
| `scripts/feast/run_offline_writer.py` | Feast offline-writer workload command mapped by the Topic 19 CI change map. |
| `scripts/feast/run_online_writer.py` | Feast online-writer workload command mapped by the Topic 19 CI change map. |
| `scripts/flink/capture_evidence.py` | Referenced by the Flink deliverable for streaming evidence capture. |
| `scripts/flink/publish_smoke.py` | Referenced by the Flink deliverable for deterministic streaming smoke events. |
| `scripts/flink/run_baseline_comparison.py` | Runs the isolated baseline or optimized Flink comparison variant and captures its evidence contract. |
| `scripts/flink/run_commerce_metrics_job.py` | Flink job entry point referenced by deliverables, tests, and `infra/flink/bin/submit-jobs.sh`. |
| `scripts/flink/run_ops_alerts_job.py` | Flink job entry point referenced by deliverables, tests, and `infra/flink/bin/submit-jobs.sh`. |
| `scripts/generate/run_generator.py` | Official Section 01 generator entry point referenced by README, deliverables, and integration tests. |
| `scripts/generate/finalize_section03_evidence.py` | Finalizer entry point that imports verified runtime captures and atomically promotes the Section 03 manifest. |
| `scripts/generate/verify_section03_manifest.py` | Independently verifies the Section 03 candidate manifest, artifact hashes, schemas, and runtime-pending contract. |
| `scripts/kafka/bootstrap_topics.py` | Kafka topic bootstrap command referenced by the Kafka ingestion deliverable. |
| `scripts/kafka/capture_connect_image_optimization.py` | Captures the Kafka Connect image-size optimization evidence package. |
| `scripts/kafka/capture_evidence.py` | Kafka evidence command referenced by the Kafka ingestion deliverable. |
| `scripts/kafka/consumer_smoke.py` | Kafka smoke consumer referenced by the Kafka ingestion deliverable. |
| `scripts/kafka/producer_smoke.py` | Kafka smoke producer referenced by the Kafka ingestion deliverable. |
| `scripts/kafka/register_bronze_sink.py` | Bronze Kafka Connect sink command referenced by deliverables and unit tests. |
| `scripts/kafka/register_schemas.py` | Schema Registry command referenced by the Kafka ingestion deliverable. |
| `scripts/llm/benchmark_inference.py` | Controlled inference benchmark command for the Topic 19 workload evidence contract. |
| `scripts/llm/build_index.py` | RAG-index workload command declared by the EDAI2 Helm workload contract. |
| `scripts/llm/publish_agents.py` | Agent Registry publication command exercised by the registry contract tests. |
| `scripts/llm/run_evaluation.py` | Local evaluation command verified by the Topic 15 quality suite. |
| `scripts/llm/smoke_drift.py` | Drift-agent smoke command for the EDAI2 service contract. |
| `scripts/llm/render_release.py` | Renders one release into a folder and checks it before any install. |
| `scripts/llm/smoke_release.py` | Release smoke command for the Topic 19 workload evidence contract. |
| `scripts/lakehouse/capture_bronze_evidence.py` | Bronze landing evidence command referenced by deliverables and unit tests. |
| `scripts/lakehouse/capture_evidence.py` | Lakehouse evidence command referenced by the lakehouse deliverable. |
| `scripts/lakehouse/land_bronze_batch.py` | Bronze batch landing command referenced by deliverables and unit tests. |
| `scripts/lakehouse/optimize_iceberg.py` | Captures approved Iceberg compaction and Trino benchmark evidence. |
| `scripts/lakehouse/smoke_sql.py` | Lakehouse SQL smoke command referenced by the lakehouse deliverable. |
| `scripts/orchestration/run_section03_dp3.py` | Section 03 Airflow/DP3 capture wrapper referenced by the orchestration and finalization contracts. |
| `scripts/pinot/bootstrap.py` | Pinot serving bootstrap command referenced by deliverables and unit tests. |
| `scripts/pinot/query_examples.py` | Pinot query example command referenced by the Pinot serving deliverable. |
| `scripts/pinot/refresh_evidence.py` | Official Pinot evidence refresh command referenced by README-adjacent deliverables, tests, and Flink verification notes. |
| `scripts/qa/finalize_sections_01_02.py` | Final Section 01/02 package command referenced by README and tests. |
| `scripts/qa/generate_section02_evidence.py` | Section 02 evidence command referenced by the schema deliverable and tests. |
| `scripts/qa/capture_novel_ideas.py` | Validates the two ordered novel-idea gates and writes their machine-readable evidence package. |
| `scripts/qa/capture_edai2_evidence.py` | Captures the Topic 20 observability evidence package and required UI anchors. |
| `scripts/qa/audit_public_documentation.py` | AST-audits the declared deployable public API and writes hash-bound coverage evidence. |
| `scripts/qa/build_mini_coursework_rubric_manifest.py` | Builds and verifies the fail-closed, row-ordered Mini-Coursework rubric manifest. |
| `scripts/qa/summarize_runlog.py` | Produces compact markdown summaries from long platform run logs for post-run review. |
| `scripts/qa/verify_edai2_mutation_score.py` | Verifies the authored Topic 15 mutation-score threshold. |
| `scripts/qa/verify_edai2_test_scope.py` | Verifies changed EDAI2 production code is covered by the approved test scope. |
| `scripts/spark/driver_service.py` | Runs client-mode PySpark commands inside the socket-free `spark-driver` Compose service through its internal `/health` and serialized `/run` endpoints. |
| `scripts/spark/export_executive_mart.py` | Executive mart export command referenced by README, deliverables, and tests. |
| `scripts/spark/job.py` | Spark submit compatibility entry point referenced by `src/vina_bim_shop/lakehouse/spark/runner.py` and tests. |
| `scripts/spark/run_batch.py` | Official Spark batch command referenced by deliverables and tests. |
| `scripts/spark/run_optimization_experiments.py` | Runs one controlled Spark skew or high-cardinality experiment variant for the Section 05 evidence package without invoking the canonical batch path. |
| `scripts/spark/submit_remote.py` | Forwards Airflow Spark arguments to the internal driver service with a bounded timeout and returns success only when the remote submission finishes successfully. |

## Develop-Only Candidates

These files are not currently referenced by official docs, tests, DAGs, or runtime launchers.
Keep them in this branch for now, but treat them as queued for a later `develop` move.

| Script | Why it is a `develop-only candidate` |
| --- | --- |
| `scripts/kafka/cleanup_kafka.py` | Destructive Kafka reset helper; superseded by the documented project-level reset flow for official use. |
| `scripts/lakehouse/cleanup_lakehouse.py` | Destructive lakehouse service/evidence cleanup helper with no official references. |
| `scripts/pinot/capture_evidence.py` | Duplicate/manual Pinot evidence wrapper; official Pinot evidence refresh uses `scripts/pinot/refresh_evidence.py`. |
| `scripts/gke/manage_profile.py` | Topic 17 dry-run profile renderer retained for later GKE profile operations. |
| `scripts/qa/upload_bronze.sh` | Manual shell helper for copying local raw files into MinIO; official landing uses `scripts/lakehouse/land_bronze_batch.py`. |
| `scripts/spark/capture_evidence.py` | Duplicate/manual Spark evidence wrapper; official batch evidence is produced through `scripts/spark/run_batch.py`. |

## Needs Review

These scripts remain in place because they are referenced, but they are not ordinary
official run commands.

| Script | Risk to resolve before moving or normalizing |
| --- | --- |
| `scripts/flink/cleanroom_verify.py` | Referenced by Flink and Pinot deliverables and tests, but performs clean-room reset, Docker service removal, volume removal, and image/build-cache pruning. |
| `scripts/gke/capture_persistence_fingerprint.py` | Compares stored data before and after the nodes stop. |
| `scripts/gke/prefetch_models.py` | Uploads the packed model archives to the release bucket and checks them. |
| `scripts/gke/teardown.py` | Scales both node pools to zero, stops the Jenkins VM, and records the result. |
| `scripts/gke/topic24_capacity.py` | Adds up what each workload asks for. The capacity tests use it. |
| `scripts/gke/topic24_postrender.py` | Adapts the Substrate and Agent Registry charts during the install. |
| `scripts/kind/run_l06_local.ps1` | Runs the local agent runtime in kind, one phase at a time. |
| `scripts/kind/verify_l06_local.py` | Checks the local agent runtime with one real question. |
| `scripts/llm/agent_snapshots.py` | Gives each agent a new snapshot after its settings change. |
| `scripts/llm/check_release_inputs.py` | Checks the file that tells the L05 test runners how to reach a release. |
| `scripts/llm/live_benchmarks.py` | Runs the live prefix cache and worker start-up tests, then restores the release. |
| `scripts/llm/trace_readback.py` | Serves what one chat question really used, read from its trace. The A/B tests need it. |
| `scripts/llm/check_model_runtime.py` | Checks that one model server picks the right tool for six fixed questions. |
| `scripts/llm/check_release.py` | Checks one deployed release and restores the version before it when the check fails. |
| `scripts/llm/live_runner.py` | Runs commands against one named cluster for the live scripts. |
| `scripts/llm/operational_evaluation.py` | Checks API answers against the fixed L05 cases. |
| `scripts/llm/operational_experiments.py` | Runs the L05 A/B experiments and reads their traces. |
| `scripts/llm/pack_models.py` | Packs the pinned models into the archives that the cluster downloads. |
| `scripts/qa/check_ui_manifest_links.py` | Checks that the files named in the UI evidence list exist. |
| `scripts/qa/check_ui_manifest_secrets.py` | Searches the UI evidence list for secret values. |
| `scripts/qa/render_topic32_diagrams.py` | Renders the two producer diagrams from their sources. |
| `scripts/qa/seal_evidence_bundle.py` | Records the hash of each file in an evidence bundle. |
| `scripts/qa/verify_evidence_bundle.py` | Checks an evidence bundle against its recorded hashes. |
| `scripts/gke/check_budget.py` | GKE external preflight and budget gate; it needs explicit cloud credentials and targets before use. |
| `scripts/gke/fill_secrets.py` | Gives each empty Secret Manager entry a random first value without showing it. |
| `scripts/gke/install_release.sh` | Installs one phase of a rendered release on the named cluster. |
| `scripts/kind/preflight_edai2_lean.py` | Dedicated Kind smoke-cluster preflight; it validates the bounded local cluster before creation. |
| `scripts/qa/reset_all.py` | Referenced by README as the local reset command, but intentionally stops services, removes Docker volumes, and can clean gitignored local data. |

## Follow-Up

Official evidence helpers in `src/vina_bim_shop/*/evidence.py` and orchestration
runtime helpers now generate machine-verifiable artifacts only. Committed
`evidence/**/screenshots/` files remain historical review artifacts, but UI
screenshot capture/manual browser helpers should live on `develop` rather than in
the official `main` runtime path.
