# L02 — Mini-coursework pipelines

[Roadmap and status board](../README.md) · [Rubric map](../rubric-map.md) · [Evidence guide](../evidence-guide.md)

## Purpose and examples

Prove the existing e-commerce data platform actually generates the intended problems, handles them, and produces trustworthy feature data for the assistant.

Examples: “Where did duplicated and late orders go?” and “Which table defines customer order frequency, and can I trace it back to generated sources?”

## Expected output

A reproducible staged mini-coursework run with original measurements, native Spark/Flink/Airflow/DataHub/DBeaver evidence, and a documented customer-frequency feature/label contract for L03/L04.

## Inspect before interviewing

All repository paths below are relative to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission`. Inspect the actual implementation, not only old plans.

- `deliverables/01_data_generator.md`, `02_schema_design.md`, `03_data_generator_improvement.md`, `05_spark_batch.md`, `06_flink_streaming.md`, `08_airflow_gx_orchestration.md`, `09_datahub_governance.md`, `12_novel_ideas.md`, `13_mini_coursework_rubric_evidence.md`.
- `docker-compose.yml`, `compose/`, `Makefile`, `scripts/generate/`, `scripts/spark/`, `scripts/flink/`, `scripts/orchestration/`, `scripts/datahub/`, `scripts/analytics/`.
- `data/`, `evidence/01_data_generator/`, `evidence/02_schema_design/`, `evidence/final_integration/`, and Section 03 outputs. Inspect exact output identities before reusing or regenerating them.

**Rubric ownership:** M03–M46 (90 points) and E32–E34 (4 points). L07 owns the 10-point M02 documentation requirement. Capture instructions must use each row's actual proof requirements, not only unit tests.

**Reference reading:** under `C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops`: `docs/submission/rubic-(mini-coursework)/` and the main reference README's data-flow explanation.. Follow its evidence discipline and stated limitations; do not copy unrelated infrastructure.

## Dependencies and boundary

Requires L01's classification and baseline. Finish the feature/schema contract before L03/L04 depend on it. Run service groups in stages on approximately 32 GiB RAM; GCP is not a prerequisite. L02 can reuse trustworthy artifacts after revalidation instead of regenerating everything.

## Decisions for the grill-with-docs interview

- What is the smallest dataset that still visibly demonstrates skew, cardinality, schema evolution, duplicates, bursts, lateness, and genuine optimizations?
- Which existing Bronze/Silver/Gold stages are worth retaining? The rubric permits Bronze → Gold; explain any change before removing a working Silver consumer.
- What exact population, window, timestamps, ID and label meanings define customer order frequency and the later drift comparison?
- Which existing two novelty candidates can be proved without adding a new subsystem? How will before/after runs remain comparable?
- How will Airflow connections/variables, DataHub lineage/contracts, and actual feature outputs be observed using the existing local stack?

These are interview questions, not preselected implementation requirements. Present the actual alternatives and score consequences, recommend a feasible answer, and wait for the owner's decisions.

## Acceptance criteria

- [ ] Each M03–M46 row has a reproduced or explicitly revalidated result, linked native proof, or an agreed Not claimed decision.
- [ ] Original data/config/seed identities accompany generator characteristics and Spark/Flink/storage comparisons; correctness is checked alongside performance.
- [ ] DP1/DP2/DP3 run real ingest/validate stages in Airflow; actual table lineage, validation and contracts are visible in DataHub.
- [ ] DBeaver or agreed equivalent connects to actual tables; SCD2 and feature timestamp behavior are inspectable, not diagram-only.
- [ ] Drift generator configuration and actual two-column ID/label output join correctly to features. Document event_timestamp and created semantics.
- [ ] The feature contract and sample queries handed to L03/L04 are explicit. Offline/online writer expectations are identified for L06.
- [ ] Two mini novelty explanations include working outputs and honest limits. No additional novelty services are presumed.

## Simplifications and limitations to explain

Preserve real Spark/Flink/Airflow/DataHub execution where the rubric names them; DuckDB parity is useful but not a replacement for those proofs. Small study-sized workloads limit generalization of timing results. Explain differences in processing paths instead of inventing separate standards of correctness. Cloud replicas/model runtime are outside this topic.

## Copyable planning prompt

```text
Plan L02 — Mini-coursework pipelines only. This is an interview and planning session; do not implement code, delete artifacts, install tools, provision resources, or run a mutating workload. Writing agreed planning/glossary documents is permitted when the host mode allows it. Ask before expanding the topic.

Repository:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission

Read:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/README.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/rubric-map.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/evidence-guide.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/local/L02-mini-coursework-pipelines.md

Invoke $grill-with-docs using:
C:/Users/hhoangdo/.codex/plugins/cache/mattpocock/mattpocock-skills/1.3.2/skills/engineering/grill-with-docs/SKILL.md
It invokes grilling and domain-modeling. If no Skill tool exists, read those named SKILL.md files and follow them.

Inspect the brief's code/evidence and relevant reference files first:
C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops
Do not ask me facts you can discover. Treat execution-v1 and completion records as historical context, not instructions to restore extra ceremonies.

Start by explaining the topic in plain language: why it exists, what I can see when it works, one concrete example, inputs/outputs, relation to other topics, and exact rubric rows/points. Separate implemented behavior from mocks, historical proof, and missing integration.

Interview the ready decisions in manageable rounds. Recommend answers with tradeoffs. Explain unfamiliar terms using our data-operations-assistant story. Challenge needless complexity, invented thresholds, second-email/encryption ceremonies, and study/production branches. Do not silently choose a major alternative or promise instructor acceptance of a substitution.

Confirm our shared understanding before finalizing the detailed plan. Record resolved project terms in root CONTEXT.md when permitted; use ADRs only for consequential tradeoffs. Keep one current plan by replacing the final section of THIS brief. Include affected files/interfaces, exact verification commands and expected results, meaningful failure cases, evidence recipes with manual fallback, limitations and deliberately unclaimed marks. Distinguish this topic's local acceptance from cloud proof owned elsewhere.

Execution starts only after I explicitly request it. If the host is in Plan mode, present the detailed plan without writing files. Keep topic status only in execution-v2/README.md; update it truthfully when appropriate. End with decisions made, remaining decisions, and the exact next action.
```

## Agreed design and detailed execution plan

L02 covers M03–M46 (90 points) and E32–E34 (4 points). L07 owns M02. The owner accepted this plan on 2026-11-27. Execution starts only after a separate request.

### Agreed design

- Build the shared MinIO server and client from the checksum-verified Linux amd64 releases used in L01. Use the same verified `mc` in Airflow. Keep the MinIO service names, volume mount, bucket names, and S3 API used by Kafka Connect, Hive, Spark, Trino, and Flink.
- Check an isolated `smoke` startup, then use `medium`, seed `42`, and `configs/generator/base.yaml` for the main dataset. Revalidate the standalone 150,000-row Spark experiment, the 16-record Flink replay, and the storage comparisons on their own inputs. Rerun missing or inconclusive evidence under matched conditions.
- Keep Bronze source objects, cleaned Silver Iceberg tables, and canonical Gold Iceberg tables. Run DP1, DP2, and DP3 in Airflow with data checks after each write. Stop DP1 for a missing, unreadable, or mismatched required source. Preserve and quarantine identified malformed records and continue.
- Count valid placed orders, including failed payments, once per `order_id`. Compare the fixed customers known by the baseline day’s close and include zeros. Each observation uses seven UTC calendar days as known at that day’s close.
- Keep `ml_customer_label(id,label)` and join `id` to `feat_customer_unified.customer_id` within the same cutoff and manifest. Label one means a successful payment strictly after the cutoff and through the next seven days, with the payment record known by that horizon.
- Prove one SCD2 dimension with existing product-price events. Use the DuckDB/dbt parity check for M45 and one Flink alert queried in Pinot for M46. Give L03 and L04 the fresh verified medium bundle.

### Run identity and service stages

Use the repository root in PowerShell. Give each attempt a unique ID. Keep generated source and DuckDB files in `tmp/l02/<run-id>/`, and keep original run records and native screenshots in `evidence/L02/<run-id>/`. These directories keep the existing raw files, DuckDB snapshots, evidence, and in-progress work intact. Use the same revision and configuration within an experiment pair. Record Git HEAD and the tracked and untracked changes that affect the run, input and configuration SHA-256, seed, window, image IDs or digests, app/job IDs, and UTC timestamps. Record timestamp offsets for local captures.

```powershell
$runId = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$work = "tmp/l02/$runId"
$proof = "evidence/L02/$runId"
$config = 'configs/generator/base.yaml'
$python = '.venv/Scripts/python.exe'
New-Item -ItemType Directory -Path $work, "$proof/shots" -ErrorAction Stop
rtk proxy git status --short --branch
rtk proxy git rev-parse HEAD
Get-FileHash -Algorithm SHA256 -LiteralPath $config, 'data/gold/vina_bim_shop.duckdb',
  'evidence/03_data_generator_improvement/section03_manifest.json'
```

At each stage check `docker compose ps -a`, published ports, and `docker stats --no-stream`. Use named Compose projects `l02-smoke-<run-id>` and `l02-<run-id>`, with lowercase names. Set `COMPOSE_PROJECT_NAME` in the shell so helpers that call Compose use the same project. Resolve port collisions before starting either. Stage MinIO and smoke first, Airflow and Spark/Trino second, DataHub after the Spark capture, and Flink and Pinot last. Keep Kafka for the transition from Flink to Pinot. Stop this run’s unneeded services by name and preserve volumes. For example, stop the medium Spark worker, master, driver, and history server before bringing up DataHub if the Airflow proof and Spark captures are complete. Check available memory before adding the next group. A resource failure leaves the stage pending with its original logs.

The commands below marked **planned** depend on the stated interface edits. All other commands use existing entry points, with run-local inputs where specified. Use non-deleting commands and paths for this run. The volume-removing wrappers, generator `--clean`, Kafka resets, and Flink cleanroom flow require separate deletion authorization. The comparison runner currently resets topics and prefixes, the index runner removes an existing target file, and the Section 03 finalizer currently removes its consumed candidate pointer. Use new paths and the preservation behavior specified below.

### 1. Rebuild MinIO and prove persisted sources

**Files.** Add `infra/lakehouse/minio/Dockerfile` with `server` and `client` build targets and a shared verified `mc` stage. Update `compose/lakehouse.yml`, `infra/orchestration/airflow/Dockerfile`, `compose/orchestration.airflow.yml`, and image identity collection in `src/vina_bim_shop/lakehouse/evidence.py`. Resolve the Airflow image’s `mc` from the client target as a Compose build context. Preserve `infra/lakehouse/minio/create-buckets.sh` and its dependency on server readiness. Use loopback host bindings for the local API and console. Retain the historic tag names in the evidence record as provenance.

Use the [L01 recovery result](L01-baseline-cleanup-tools.md#minio-recovery-result) as the starting build input chain. The Alpine 3.23 base digest is `sha256:469c9ea410b9215eaee7976ba6c0639039b444be8e5d638f7abbada189971eb2`. Verify server `RELEASE.2025-04-22T22-12-26Z` against `53e2a2cb16c5366ea6fbbc479c19ddb4c6a0948273e752f740fb1fbf27bb817c` and client `RELEASE.2025-04-16T18-13-26Z` against `ac90da87a35641be5a0ac75d49de5161ddb47d629b5ba01261b0ae9e00aea15f`. Record the readiness-tool package version and image IDs. Require `minio --version` and `mc --version` to match the pins, including the client in the Airflow container. A checksum mismatch fails the build.

```powershell
$env:COMPOSE_PROJECT_NAME = "l02-smoke-$($runId.ToLowerInvariant())"
$env:COMPOSE_PROFILES = 'lakehouse,batch,orchestration'
rtk proxy docker compose config --images
rtk proxy docker compose build minio minio-init
rtk proxy docker compose up -d minio minio-init
rtk proxy docker compose ps -a minio minio-init
Invoke-WebRequest -Uri 'http://localhost:9000/minio/health/ready'
rtk proxy docker compose logs minio-init
```

Require HTTP 200, MinIO healthy, and initializer exit code 0. Check the five buckets `bronze`, `silver`, `gold`, `checkpoints`, `evidence` and object `checkpoints/spark-events/.keep`. The initializer listing plus the MinIO console must agree. Use the DP1 ingest and validation tasks from stage 2 against a separate smoke generator run to copy actual Parquet and JSONL. Require a copied `orders/part-000.parquet` and `commerce_events/events.jsonl` with matching source hashes and row counts, and a successful Spark Parquet/JSON read during the smoke check. Use `docker compose stop` for the services in the smoke project after capture.

Generate each source before landing it. For the medium run use these inputs and the new roots. For smoke use `--scale smoke` and replace `medium` with `smoke` in the two output roots. The existing CLI puts the Section 03 candidate under the supplied evidence root’s `section03` subdirectory.

```powershell
rtk proxy $python scripts/generate/run_generator.py --config $config --scale medium --mode full --seed 42 --raw-root "$work/medium/raw" --evidence-root "$proof/medium/generator"
$candidate = "$proof/medium/generator/section03/section03_candidate_manifest.json"
$active = "$proof/medium/generator/section03/section03_manifest.json"
rtk proxy $python scripts/generate/verify_section03_manifest.py --allow-runtime-pending --manifest $candidate
Get-FileHash -Algorithm SHA256 -LiteralPath $config, 'data/reference/taxonomy/taxonomy_snapshot.yaml', $candidate
```

Require 12,000 customers, 6,000 products, and 45,000 source order headers for medium, plus observed counts from the manifest for other files. Save hashes and format/row counts for the Parquet and topic JSONL files, with manifest and configuration. Use original generator CSV/JSON and read-only DuckDB queries against the actual files for city/category proportions, approximate distinct counts with exact denominators, null rates before and after the schema cutover, and repeat keys by `order_item_id` and `event_id`. Show baseline and burst records per fixed time bucket, event time versus source arrival delays, and duplicate extras before and after processing. Verify the report’s denominators and configured values against the medium source. Treat generator burst markers as generator evidence and verify actual Flink processing separately. Inspect the generated reports with `Get-Content -LiteralPath "$proof/medium/generator/run_manifest.json", "$proof/medium/generator/rubric_evidence_summary.md", "$proof/medium/generator/cardinality_summary.csv", "$proof/medium/generator/quality_report.md"`. Use the generated files for the queries when a report gives only a configured value.

**M03–M04.** Revalidate the Kafka Connect baseline Dockerfile at `079bf73:infra/kafka/connect/Dockerfile` and the current multi-stage recipe introduced at `a73b53e`. The historical same-engine build measured 1,549,476,393 bytes versus 1,540,697,383 bytes. Verify the plugin version `10.6.4` in both. If original image identities and native proof cannot be recovered, save the baseline Dockerfile from Git into `$work`, build that and the current recipe with `docker build --no-cache -f <Dockerfile> -t <unique-tag> infra/kafka/connect`, and collect both image IDs, sizes, and histories with `scripts/kafka/capture_connect_image_optimization.py --baseline-image l02/connect-baseline:$runId --optimized-image l02/connect-optimized:$runId --evidence-root "$proof/images"`. Use those same tags on the builds. Capture actual Compose startup and `docker image ls` with the size comparison. The recovered Dockerfile uses the same Confluent base release as the optimized one. Record the resolved base digest when comparing size.

### 2. Run DP1, DP2, and DP3 on one medium window

**Files and interfaces.** Use the existing six tasks in `infra/orchestration/airflow/dags/mini_coursework_pipeline.py`. Update `src/vina_bim_shop/orchestration/mini_coursework_pipeline.py`, `infra/orchestration/airflow/bootstrap/seed_coursework_metadata.py`, and `scripts/orchestration/run_section03_dp3.py` to consume the run-local candidate and stage root. Add the Airflow variable `vbs_section03_candidate_manifest` for the mounted repo-relative candidate path, and reuse `vbs_raw_root`, `vbs_bronze_bucket`, `vbs_spark_evidence_root` and the configured `vbs_feature_tables`. Keep the strict DAG conf’s three keys `generator_config_path`, `generator_scale`, and `section03_candidate_manifest_sha256`. Use Airflow Connections `vbs_minio`, `vbs_trino`, `vbs_kafka`, and `datahub_rest_default`. Load secrets from local settings outside evidence. Pass `VBS_RAW_ROOT` into both the Airflow bootstrap and Spark driver from the run shell. Allow `VBS_COURSEWORK_MANUAL_ONLY=1` to disable this DAG’s schedule in the proof project while preserving the normal default.

- **DP1.** Use the candidate backfill window in strict mode and land the persisted files under `bronze/batch/<dataset>/snapshot_date=<UTC start date>/` and `bronze/events/<topic>/ingest_date=<UTC start date>/`. These partition keys identify this bulk landing. The source timestamps determine which rows belong to the window. Preserve source bytes. Include the malformed snapshot specimen file in the Bronze quarantine inventory. Keep dead letter and malformed snapshot rows queryable as quarantined evidence. Compare required object keys, downloaded SHA-256 and parsed counts to the planned source inventory, plus required Parquet schemas and event envelopes. Keep duplicates and supported optional-field omissions in Bronze. Fail DP1 validation on an absent required dataset, an unreadable object, or a copy mismatch. Record both positive and negative validation results under the correct attempt IDs.
- **DP2.** Pass the same manifest-derived backfill window and config to `run_core_transform`. The current code uses the Airflow data interval for DP1/DP2 while strict DP3 uses the generator window. Align all three before the medium run. Use `VBS_RAW_ROOT` or the matching explicit root in Spark for the malformed snapshot input. Write Silver and core Gold to the run’s own metastore and buckets. In Trino check required Silver/Gold tables, entity keys, duplicate counts, schema evolution, quarantined records, and `fact_order` reconciliation with the parsed in-window source. Stop before DP3 on a failed core contract.
- **DP3.** Run `run_feature_compute` in strict mode against the same Silver/Gold state. Require the three `feat_` tables plus `ml_customer_label`, `ml_customer_purchase_training`, `agg_feature_health_daily`, and `feature_drift_alerts`. Keep the existing nonempty, uniqueness, timestamp, and feature-contract checks. A valid empty alert table passes when every PSI value is below the alert threshold. Fail on a bad manifest hash or cutoff, unexpected label IDs, fan-out, or source data beyond feature eligibility. Persist Spark app IDs, actual table queries, the six stage JSON files, GX reports, and the Airflow task-instance response.

**M41.** Add `iceberg.gold.dim_product_price_history` to the core Spark queries in `src/vina_bim_shop/lakehouse/spark/sql.py` and an equivalent dbt model under `infra/analytics/dbt/models/gold/`. Feed it from `silver.stg_catalog_events` and `price_changed` events with real `product_id`, `event_timestamp`, `old_price`, and `new_price`. Model the prior price from product creation when the event establishes it, and the new price from the event timestamp. Expose `product_id`, `price`, `valid_from_ts`, `valid_to_ts`, and `is_current`. Use a unique product-and-start key, half-open intervals, a null end for the current version, and one current row per covered product. Handle exact replays without extra versions. Reject inconsistent same-time price changes and leave prices outside known coverage unasserted. Update the core inventory, parity, and corresponding DataHub lineage. Show the two versions and an as-of price join against a fact timestamp with one match. Keep existing `dim_product`, customer, and related fact interfaces.

**Startup and trigger.** Build Spark before Airflow because the Airflow Dockerfile copies the Spark runtime. Set the run-local Airflow variables through bootstrap configuration or the Airflow CLI inside the scheduler. Use the same container paths and values in the Spark driver. Use strict conf for the smoke check as well, with the smoke candidate, `--scale smoke`, and paths under `$work/smoke/raw` and `$proof/smoke/`. This keeps the original generator event dates inside DP2’s window. For the negative smoke attempt, set `vbs_raw_root` to a separate copy that omits one required Parquet file and use a new run ID. Restore the variable after capturing the failure. For medium, use these planned commands after the stage-root flag is connected.

```powershell
$env:COMPOSE_PROJECT_NAME = "l02-$($runId.ToLowerInvariant())"
$env:COMPOSE_PROFILES = 'lakehouse,batch,orchestration'
$env:VBS_COURSEWORK_MANUAL_ONLY = '1'
$env:VBS_RAW_ROOT = "/workspace/$work/medium/raw"
rtk proxy docker compose build minio minio-init spark-master
rtk proxy docker compose build airflow-webserver
rtk proxy docker compose up -d trino-worker spark-worker spark-driver spark-history-server airflow-webserver airflow-scheduler gx-docs
rtk proxy docker compose ps -a
rtk proxy docker compose exec -T airflow-scheduler airflow variables set vbs_raw_root "/workspace/$work/medium/raw"
rtk proxy docker compose exec -T airflow-scheduler airflow variables set vbs_section03_candidate_manifest $candidate
rtk proxy docker compose exec -T airflow-scheduler airflow variables set vbs_spark_evidence_root "/workspace/$proof/stages"
rtk proxy $python scripts/orchestration/run_section03_dp3.py --strict --candidate-manifest $candidate --config $config --scale medium --run-id "l02-$runId" --stage-root "$proof/stages" --output-root "$proof/airflow" --timeout-seconds 2400
```

Supply `VBS_AIRFLOW_ADMIN_USERNAME` and `VBS_AIRFLOW_ADMIN_PASSWORD` securely. Suspend automatic scheduling in the isolated proof project through a manual-only DAG setting for the proof run and retain the ordinary schedule as the default. Confirm the selected run is manual on the Airflow screen. If the run stalls, check task logs and Spark driver/worker state first. Require six successful task states in order, matching run IDs and window, real Spark apps, and queryable output. A negative smoke run must retain its failure report and leave downstream tasks unrun or marked upstream failed.

### 3. Check parity, processing, and storage

**Strict Spark companion and DuckDB.** The existing strict Spark runner generates the evidence layout the finalizer expects. Reuse it as a separate full Spark application after taking Airflow’s native captures and preserving its stage outputs. Use the same persisted Bronze objects, config and window. Record its own application ID and verify matching Gold counts and keyed results. Add run-local `--raw-root`, `--duckdb-path` and `--executive-duckdb-path` to `scripts/spark/run_batch.py` and `src/vina_bim_shop/lakehouse/spark/runner.py`. Pass the raw root into `scripts/analytics/run_section03_dbt.py` as dbt `raw_root`, use a run-local DuckDB path in `infra/analytics/dbt/profiles.yml` when set, and pass that path to the parity checker. Export the executive copy to the explicit second path. Start each attempt with a fresh database because the existing dbt build resets Gold.

```powershell
rtk proxy $python scripts/spark/run_batch.py --mode backfill --generator-config $config --generator-scale medium --section03-manifest $candidate --evidence-root "$proof/spark" --raw-root "$work/medium/raw" --duckdb-path "$work/medium/coursework.duckdb" --executive-duckdb-path "$work/medium/executive.duckdb"
```

The planned command must produce the strict Spark `run_manifest.json`, job result, Trino checks and keyed parity reports, with zero mismatches for label, training, health and alerts across generator, dbt and Spark/Trino. Route run-specific raw and evidence paths into the Spark containers so they read the same input. Compare the original DuckDB and historical manifest hashes again.

**Spark M15–M20.** First check the four applications and original JSON in `evidence/05_spark_batch/optimization/`. When recapture is needed, use the existing four variants and the exact application names. The coursework experiment is deterministic from the generator config, uses 150,000 rows, and uses the same Spark version, worker resources and disabled AQE for the matched comparisons.

```powershell
foreach ($variant in @('skew-baseline','skew-optimized','high-cardinality-baseline','high-cardinality-optimized')) {
    $app = "vina-bim-shop-optimization-$variant"
    rtk proxy docker compose exec -T -e 'PYTHONPATH=/workspace/src' spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --deploy-mode client --name $app --conf spark.eventLog.enabled=true --conf spark.eventLog.dir=s3a://checkpoints/spark-events --conf spark.sql.adaptive.enabled=false /workspace/scripts/spark/run_optimization_experiments.py --config /workspace/configs/generator/base.yaml --scale coursework --variant $variant --evidence-root "/workspace/$proof/spark-optimization"
    if ($LASTEXITCODE -ne 0) { throw "Spark optimization failed for $variant" }
}
```

Require the same city totals, exact distinct results, recorded approximation error, and visible task/partition sizes. The high-cardinality historical run improved balance and took longer. Report the original timing scope and partition change separately. For M18/M19 use the actual medium DP2 app and reproduce an old/new optional-field example and duplicate order-item counts with one cleaned row per key. M20 requires the Airflow Spark invocation, application ID, and persisted output.

**Storage M26–M27.** Use the retained controlled Iceberg file-stat result if its app, tables and equal logical results revalidate. If needed, resume the stopped smoke Compose project after its native results have been saved. Its Bronze objects are already in place. Seed the compaction layout with the exact smoke window, then run `scripts/lakehouse/optimize_iceberg.py` in Spark. Require actual rewritten files, before/after file counts and byte sizes, equal row count and aggregate hash, and the same Trino query with two warmups and seven measured executions. Prefer the physical file-count CSV to the “rewritten files” column, which counts inputs processed. The historical `fact_order` example is 13 active files before and 7 after.

```powershell
$env:COMPOSE_PROJECT_NAME = "l02-smoke-$($runId.ToLowerInvariant())"
$env:COMPOSE_PROFILES = 'lakehouse,batch'
$smokeManifest = "$proof/smoke/generator/section03/section03_candidate_manifest.json"
$smokeWindow = (Get-Content -Raw -LiteralPath $smokeManifest | ConvertFrom-Json).windows
rtk proxy docker compose up -d trino-worker spark-worker spark-master
rtk proxy docker compose exec -T -e 'PYTHONPATH=/workspace/src' -e "VBS_RAW_ROOT=/workspace/$work/smoke/raw" spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --deploy-mode client /workspace/scripts/spark/job.py --mode backfill --start-ts $smokeWindow.start_ts --end-ts $smokeWindow.end_ts --generator-scale smoke --section03-manifest "/workspace/$smokeManifest" --layout-profile compaction-evidence --evidence-root "/workspace/$proof/iceberg/seed_batch"
rtk proxy docker compose exec -T -e 'PYTHONPATH=/workspace/src' spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 --deploy-mode client /workspace/scripts/lakehouse/optimize_iceberg.py --tables gold.fact_order gold.fact_order_item --evidence-root "/workspace/$proof/iceberg"
rtk proxy docker compose stop spark-worker spark-master trino-worker trino hive-metastore minio lakehouse-postgres
$env:COMPOSE_PROJECT_NAME = "l02-$($runId.ToLowerInvariant())"
rtk proxy $python scripts/analytics/benchmark_duckdb_index.py --source-db "$work/medium/coursework.duckdb" --benchmark-db "$work/medium/index-$runId.duckdb" --evidence-root "$proof/duckdb-index"
```

If the medium project occupies ports needed by the smoke compaction rerun, stop and resume it by name around the smoke stage, keeping its volumes. Run the index benchmark only with a new target path and no WAL at that path. Use the existing selective order-ID equality query and capture `EXPLAIN ANALYZE` with the actual scan operator for both arms by updating the existing benchmark if needed. Require an index execution signal and equal result hashes for the claim. If it still scans sequentially, document the outcome and test a matched selective lookup on a larger isolated input. Keep M27’s 2 points pending if the method has no demonstrated effect.

### 4. Publish the same run in DataHub and verify real database views

**DataHub M34–M39.** Use the pinned Compose DataHub and Airflow validation records. Change `src/vina_bim_shop/datahub_lineage/coursework_pipelines.py` and `gx_assertions.py` so the DP1 job has the actual persisted source inputs and the emitter takes the exact Airflow stage run root. The current default discovery of the latest successful run can pick older evidence. Publish types/readable schema from the source inventory or actual Trino output. Use a visible schema and linked run-specific quality assertions for each representative output `bronze.batch`, `iceberg.gold.fact_order` and `iceberg.gold.ml_customer_purchase_training`. Include Bronze events and the three feature table outputs in the actual lineage. Use DataHub’s Data Contract entity for the representative outputs when the pinned local instance exposes it. Verify the contract and its run results in the UI, and distinguish schema/quality assertions from a published Data Contract. [DataHub 1.6 Data Contract model](https://archive.docs.datahub.com/docs/1.6.0/generated/metamodel/entities/datacontract) If the entity cannot be shown, preserve the schema and assertion evidence and review the exact exposure of M35/M37/M39 (2 points each) before any substitution or omission.

```powershell
$env:COMPOSE_PROFILES = 'ingestion,lakehouse,governance'
rtk proxy docker compose up -d datahub-frontend
rtk proxy docker compose ps -a
rtk proxy $python scripts/datahub/capture_evidence.py --section03 --strict --gms-url http://localhost:8087 --frontend-url http://localhost:9002 --section03-manifest $candidate --airflow-capture "$proof/airflow" --output "$proof/datahub"
```

Make `scripts/datahub/capture_evidence.py` pass the validated `--airflow-capture` run identity and explicit source reports to the emitter in strict mode. Execute from the existing environment with the DataHub SDK. If the host venv lacks it, use `docker compose exec -T airflow-scheduler python /workspace/scripts/datahub/capture_evidence.py` with the same flags, internal GMS `http://datahub-gms:8080`, internal frontend `http://datahub-frontend:9002`, and `/workspace/` on input/output paths. Keep the Airflow scheduler up for that fallback. Check indexed DataFlow/DataJobs, actual input/output URNs, dataset schema, and recent assertion run IDs. Use the same output directories for the host and container paths. Native DataHub captures remain required when direct API verification passes.

**Database M40–M44 and E32–E34.** Use DBeaver connected to Trino `localhost:8080` and the run-local DuckDB file. Trino exposes canonical Iceberg Silver/Gold. MinIO shows canonical Bronze files. In DuckDB, materialize the dbt build and use its actual Bronze/Silver views and Gold tables for an all-zone DBeaver capture. Identify DuckDB as the parity database in the evidence. Show actual product-price history, `feat_` column names and values, naming prefixes, and physical fact/dimension keys. Include the generator config parameters and a visible joined ID/label result.

```sql
SHOW TABLES FROM iceberg.silver;
SHOW TABLES FROM iceberg.gold;
DESCRIBE iceberg.gold.feat_customer_unified;

SELECT product_id, price, valid_from_ts, valid_to_ts, is_current
FROM iceberg.gold.dim_product_price_history
WHERE product_id = (SELECT min(product_id) FROM iceberg.gold.dim_product_price_history)
ORDER BY valid_from_ts;

SELECT f.order_id, f.customer_id, d.customer_key, d.city
FROM iceberg.gold.fact_order AS f
JOIN iceberg.gold.dim_customer AS d ON f.customer_key = d.customer_key
ORDER BY f.order_id
LIMIT 10;

SELECT l.id, l.label, f.event_timestamp, f.created, f.f_customer_total_orders_90d
FROM iceberg.gold.ml_customer_label AS l
JOIN iceberg.gold.feat_customer_unified AS f ON l.id = f.customer_id
ORDER BY l.id
LIMIT 10;
```

For M45, run `SELECT count(*) AS orders, sum(official_paid_revenue) AS paid_revenue, sum(gross_merchandise_value) AS gmv FROM gold.fact_order` on the portable database and repeat against `iceberg.gold.fact_order` in Trino. Require equal values for the same window. In DuckDB use the equivalent `information_schema.tables` listing with schemas `bronze`, `silver`, and `gold`. For E34, run `DESCRIBE iceberg.gold.ml_customer_label` and inspect the actual label table and require exactly `id,label`, binary labels, unique non-null IDs, and 1:1 join counts with no unmatched cutoff-known customers. Show both label values. For M41, also query either side of the change timestamp and verify only one matching version at the boundary. For E32/E33, tie pre/post distributions, the applied seed and multiplier, and the fresh daily health query below to the same run. Report warning or alert status from observed PSI. The historical peak was about 0.12053, below the 0.15 alert threshold.

### 5. Isolate Flink and Pinot proof

**Flink M21–M25.** Revalidate `evidence/06_flink_streaming/optimization/` source replay hash, native captured job IDs and on-time/correction outputs. For recapture, give `scripts/flink/run_baseline_comparison.py` a `--fresh-state` option that checks both variant topics, consumer groups and object prefixes are unused, then skips deletion. Create fresh topics where absent. Use a fresh Compose project if state is already present. Add a `--hold-for-capture` option for the operator to capture the active job, then press Enter to allow cancellation. Sample timing and counts before the pause. Retain the existing 16-record replay bytes, phased publication order and parallelism one in both arms. Use the same terminal commands and runtime measures before interpreting a difference. The optimized arm deliberately changes watermark, allowed lateness and checkpointing.

```powershell
$env:COMPOSE_PROFILES = 'ingestion,lakehouse,streaming'
rtk proxy docker compose up -d flink-jobmanager flink-taskmanager
$replay = 'evidence/06_flink_streaming/optimization/replay.ndjson'
Get-FileHash -Algorithm SHA256 -LiteralPath $replay
foreach ($arm in @('baseline','optimized')) {
    rtk proxy $python scripts/flink/run_baseline_comparison.py --variant $arm --fresh-state --hold-for-capture --replay-path $replay --evidence-root "$proof/flink"
    if ($LASTEXITCODE -ne 0) { throw "Flink comparison failed for $arm" }
}
```

Require replay SHA-256 `43ff67a48371d20ca6793f62cb94a320632b90386a6a1febf92301bea588bbd7`, equal on-time aggregates, one late correction in the optimized output, one dedup count with no double-counted order, and the one-minute window in the job code and output. The replay is a correctness fixture. If M22’s 2-point burst proof lacks native evidence of handling, replay a bounded, timestamped batch from the medium stream with the same records and producer cadence on both profiles. Use Flink UI records in/out, backpressure or lag, and the burst output with IDs and actual sample counts. Preserve a genuine observation even if one arm is slower. Record the first native job state before the script cancels continuous jobs.

**M46.** In the medium project with streaming available, bootstrap the standard Kafka topics through `scripts/kafka/bootstrap_topics.py` and submit the normal ops job. Publish one deterministic smoke batch to the unused canonical source topics of this project. The comparison jobs use separate output topics. Keep Kafka running while Pinot consumes its derived topic. Start the named Pinot services after confirming the Flink result. Avoid the refresh script’s unrelated Trino reconciliation for this single-table proof.

```powershell
rtk proxy $python scripts/kafka/bootstrap_topics.py --bootstrap-server kafka:29092
rtk proxy docker compose exec -T flink-jobmanager /opt/flink/bin/flink run -d -m flink-jobmanager:8081 --jarfile /opt/flink/usrlib/flink-sql-connector-kafka-3.2.0-1.19.jar -py /workspace/scripts/flink/run_ops_alerts_job.py
rtk proxy $python scripts/flink/publish_smoke.py --bootstrap-servers localhost:9092 --evidence-root "$proof/pinot-input"
$env:COMPOSE_PROFILES = 'ingestion,serving'
rtk proxy docker compose up -d pinot-controller pinot-broker pinot-server
rtk proxy $python scripts/pinot/bootstrap.py --controller-url http://localhost:9003 --evidence-root "$proof/pinot"
```

Capture the Flink job ID, one alert row from `realtime_ops_alerts`, Pinot table configuration showing that Kafka source, segment state, and the same alert in Pinot Query Console. Use the actual `alert_id` from the Kafka output and query `SELECT alert_id, alert_type, severity, event_time FROM pinot_realtime_ops_alerts WHERE alert_id = '<captured alert_id>'`. Save the original broker response for the grouped query with this command.

```powershell
$pinotSql = 'SELECT alert_type, severity, count(*) FROM pinot_realtime_ops_alerts GROUP BY alert_type, severity ORDER BY count(*) DESC, alert_type LIMIT 20'
(Invoke-WebRequest -Uri http://localhost:8000/query/sql -Method Post -ContentType 'application/json' -Body (@{sql=$pinotSql} | ConvertTo-Json -Compress)).Content | Set-Content -LiteralPath "$proof/pinot/alerts-query.json" -Encoding utf8
```

Require a nonempty result with no errors or partial response. Stop the serving stage after capture.

### 6. Capture proof and finalize the local handoff

For each capture, use the identity and outputs from its stage above. Save native images under `$proof/shots` with the names below. Record the query or page URL, exact selection, original result path, run/app/job ID, capture timestamp and the visible fields each image proves. Use focused companion images where table values and run identity cannot both fit. If the browser or desktop capture tool cannot connect, the owner opens the same URL or DBeaver connection, selects the same run or query, and uses Win+Shift+S. Save to the same path and reopen at normal size. For a sign-in, the owner signs in without recording credentials. A failed workload needs a corrected run or a pending evidence row. Follow the RecSys-MLops mini examples for side-by-side engine results, run IDs and stated limits. [Processing examples](<C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops/docs/submission/rubic-(mini-coursework)/processing_jobs.md>) · [Schema examples](<C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops/docs/submission/rubic-(mini-coursework)/schema_design.md>)

| Rows | Native view, selection and visible result | Image filenames |
| --- | --- | --- |
| M03–M04 | PowerShell `docker compose ps -a` for the selected project and `docker image ls`/inspect for the matched Connect builds. Show the two sizes and Compose service state. | `01-compose.png`, `02-connect-images.png` |
| M05–M14 | PowerShell or the real DuckDB query results for persisted medium inputs. Show YAML settings, city/category shares, exact and approximate distinct counts, old/new field presence, duplicate rates, burst buckets and event/arrival times. In `http://localhost:9001` open `bronze` and the run’s Parquet and JSONL keys. | `03-generator-offline.png`, `04-generator-stream.png`, `05-bronze-objects.png` |
| M15–M20 | `http://localhost:18080`, Applications, select each named comparison app and its Stages/SQL detail. Show input/task sizes, job ID, and measured outcome. Pair with DP2 Spark stage logs and the old/new and dedup query output. | `06-spark-skew-baseline.png`, `07-spark-skew-optimized.png`, `08-spark-cardinality-baseline.png`, `09-spark-cardinality-optimized.png`, `10-spark-schema-dedup.png` |
| M21–M25 | `http://localhost:8086`, Jobs, select baseline and optimized app IDs, inspect Overview, operator metrics and Checkpoints while the jobs run. Show matching replay delivery, burst and late/dedup/window results. Capture the actual window code in `src/vina_bim_shop/flink/commerce_job.py` separately. | `11-flink-baseline.png`, `12-flink-optimized.png`, `13-flink-challenges.png`, `14-flink-window-code.png` |
| M26–M27 | Terminal or DBeaver on the isolated Iceberg and DuckDB runs. Show before/after file stats, invariant hash, scan operators, and comparable query measurements. Open the applied compaction and index code in the editor for companion captures. | `15-iceberg-files.png`, `16-duckdb-index.png`, `16a-storage-code.png` |
| M20, M28–M33 | `http://localhost:8082`, DAG `mini_coursework_pipeline`, select `l02-<run-id>`, expand all groups in Graph and Grid. Open DP1, DP2 and DP3 validate task logs and the DP2 and DP3 Spark app IDs. Pair with GX Data Docs at `http://localhost:8088` and negative DP1 run proof. | `17-airflow-graph.png`, `18-airflow-grid.png`, `19-airflow-validation.png`, `19a-airflow-negative.png` |
| M34–M39 | `http://localhost:9002`, search `mini_coursework_pipeline`, then select each DP task’s Lineage tab. On each representative dataset open Columns and Quality, selecting the matching assertion run and contract if present. Show actual entity URNs and output links. | `20-datahub-dp1-lineage.png`, `21-datahub-dp1-contract.png`, `22-datahub-dp2-lineage.png`, `23-datahub-dp2-contract.png`, `24-datahub-dp3-lineage.png`, `25-datahub-dp3-contract.png` |
| M40–M44 | DBeaver, expand the actual DuckDB Bronze/Silver/Gold and Trino Silver/Gold schemas. Run the feature timestamp, SCD2 and fact/dimension queries above. Open the DBeaver ER view from actual DuckDB keys or export its relationship view. | `26-dbeaver-zones.png`, `27-dbeaver-price-history.png`, `28-dbeaver-feature-times.png`, `29-dbeaver-relationships.png` |
| M45–M46 | DBeaver or terminal with matching order/revenue/GMV from DuckDB and Trino. Pinot Controller `http://localhost:9003`, select `pinot_realtime_ops_alerts_REALTIME` in Tables and open Query Console with the broker query. Pair with the source alert row and matching Pinot result. | `30-portable-parity.png`, `31-pinot-alert.png`, `31a-pinot-source.png` |
| E32–E34 | Editor on the exact generator YAML settings, then DBeaver on the strict medium `agg_feature_health_daily`, `ml_customer_label` and 1:1 training join. Keep label schema, run identity, feature timestamps and positive/negative values visible across the native images. | `32-section03-config.png`, `33-section03-health.png`, `34-section03-label-join.png` |

Keep an explained row-to-proof index in the coursework documentation under `docs/` during execution, linked from the README summary under L07’s final narrative ownership. This index is needed to connect required native images to original output and run identity. Preserve prior evidence. Reuse an old result only when its input identity, original output, readable UI and present code relevance check out. Mark an old result as historical if any of those fail. Keep topic status in the [roadmap](../README.md).

**Finalize.** Extend the finalizer with a planned `--keep-candidate` switch so this run preserves the candidate pointer. Keep the historical Section 03 directory and active manifest intact. Use the new medium manifest only when candidate and all three original runtime captures pass the strict gate. Run local Feast verification without activation.

```powershell
rtk proxy $python scripts/generate/finalize_section03_evidence.py --candidate-manifest $candidate --active-manifest $active --spark-root "$proof/spark" --airflow-root "$proof/airflow" --datahub-root "$proof/datahub" --keep-candidate
rtk proxy $python scripts/generate/verify_section03_manifest.py --strict --manifest $active
rtk proxy $python scripts/feast/load_section03.py --manifest $active --strict --verify-only
```

A config hash mismatch, unlisted or missing runtime artifact, label/feature mismatch, wrong Airflow run ID, incomplete native capture, or stale assertion stops acceptance. Keep the failed attempt and create a new attempt ID for a rerun. Finalizer verification checks artifact integrity, while the original runtime and native captures establish behavior. Use the current baseline bins, epsilon `1e-6`, warn at PSI `>=0.10` and alert at `>=0.15`. Require finite PSI, baseline PSI zero, constant cohort size, and exactly the observed alert days. Report source coverage separately from the logical daily window. Use a comparison example ending by April 30 if the actual dataset has the historical May 1 at `23:59Z` boundary.

### Feature contracts for L03, L04, and L06

**L03 operational knowledge.** Cite this brief, the fresh verified manifest path, its SHA-256 and config snapshot, last covered UTC date, and these query results. The monitored feature is a per-customer count of valid placed Gold orders in the seven-day window. Its position in Gold is as observations aggregated by day in `agg_feature_health_daily`. The fixed cohort is every customer present with a non-null `customer_id` and `created_ts` before midnight after the baseline day. Orders must belong to that cohort, have an event time inside the window, and have a `created_ts` before its end. Show that one unsuccessful payment can still belong to one placed order. Use the feature lookup query below for one actual customer in the release manifest.

**L04 analyst lookup and drift.** `feat_customer_unified` contains cutoff-safe 90-day order/revenue/category fields and the latest eligible 60-minute stream fields at that same cutoff. Its entity key is `customer_id`. In strict Section 03, `event_timestamp` is the logical feature cutoff and `created` is the deterministic cutoff used by this export. The pipeline’s actual wall-clock generation time lives in the run manifest. Underlying source timestamps still determine eligibility. Keep `label` in the training output, and expose feature-only context for analyst reads before the label horizon. The current PostgreSQL adapter includes `label` in the historical training-row response. L04 owns changing that response or using a feature-only read. The analyst queries below use Trino to check expected values. For a request outside the manifest’s published data, report unavailable. In L04, derive readiness and date limits from the selected manifest and address the current reader’s gap-day behavior for valid nonadjacent ranges. A customer ID can add context to a population response. PSI still describes the fixed population when the response includes a customer.

```sql
SELECT customer_id, event_timestamp, created, f_customer_total_orders_90d,
       f_customer_paid_revenue_90d, f_stream_order_placed_60m
FROM iceberg.gold.feat_customer_unified
WHERE customer_id = (SELECT min(customer_id) FROM iceberg.gold.feat_customer_unified)
ORDER BY event_timestamp DESC
LIMIT 1;

SELECT monitoring_date, baseline_date, customer_count, mean_value,
       psi_vs_baseline, drift_status
FROM iceberg.gold.agg_feature_health_daily
WHERE feature_name = 'f_customer_order_frequency_7d'
  AND monitoring_date BETWEEN DATE '2026-04-10' AND DATE '2026-04-30'
ORDER BY monitoring_date;
```

Use the verified run dates in the actual query if they differ. For the known historical date layout, the L04 request uses baseline `[2026-04-04T00:00:00Z, 2026-04-11T00:00:00Z)` and candidate `[2026-04-11T00:00:00Z, 2026-05-01T00:00:00Z)`. Expect the fixed cohort count, 20 candidate days, baseline and peak candidate means, the peak PSI and its date, and a status backed by the query. Include an unknown customer, missing day, direct boundary order, and just-late order in the handoff checks. The historical 11,966 cohort members and 11,996 training rows provide comparison values. Use the fresh manifest for expected counts of the new run.

**L06 stream writers.** Use `customer_feature_updates.v1` and `infra/kafka/schemas/customer_feature_updates-value.schema.json`. The update carries `event_id`, `manifest_sha256`, `id`, UTC `event_timestamp`, `feature_name`, numeric `feature_value`, and `source_version`. Use `id = customer_id` and the correct manifest identity. Keep labels in the offline training export. The offline writer group `edai2-feast-offline-writer-v1` must persist history for a point-in-time lookup. The online writer group `edai2-feast-online-writer-v1` must make the newest event-time value readable through Feast without reverting on older arrivals. Use the Kafka topic and both destination readbacks as evidence, then replay the same ID, interrupt after outbox persistence before sink acknowledgement, and exercise invalid input and out-of-order arrival. Advance a checkpoint only after an acknowledged write, an already acknowledged duplicate, or a durable dead-letter acknowledgement. For an acceptance fixture, take one customer ID from the fresh bundle and send `f_stream_order_placed_60m` values `1` and `2` at increasing UTC event times. Replay `1` after `2`. The offline point-in-time reads must return `1` for the first time and `2` for the second. The online read must stay at `2`. For release proof, use a real customer-keyed stream update and trace it through Kafka to both destinations. The current local Flink aggregates and Pinot alerts have different grains. The current `--serve` entry points idle and the writer can checkpoint an outbox replay before confirming the earlier write. L06 owns working adapters and recovery plus E39/E40 workflows, with actual deployed writes demonstrated in G03. L02 hands over fields, a fresh manifest and example readbacks from the local feature output. Bundle activation remains part of later deployment.

### Execution review and next action

Run focused regression checks after the interface edits and before workload acceptance.

```powershell
rtk proxy $python -m pytest -q tests/unit/test_lakehouse_bronze_contract.py tests/unit/test_airflow_coursework_metadata.py tests/unit/test_orchestration_runtime.py tests/unit/test_datahub_coursework_lineage.py tests/unit/test_section03_drift.py tests/unit/test_section03_dbt_contract.py tests/unit/test_section03_manifest_verifier.py tests/unit/test_spark_optimization_experiments.py tests/unit/test_flink_baseline_experiment.py tests/unit/test_duckdb_index_benchmark.py tests/integration/test_section03_finalizer.py tests/contract/llm/test_section03_contract.py
rtk proxy git diff --check
```

Require successful focused checks and readable native proof or a specific recorded blocker per affected row. No point omission is agreed. If actual DataHub contract proof cannot be collected, M35/M37/M39 are 2 points each. A missing burst result leaves M22’s 2 points pending, a missing optimization leaves the affected storage row’s 2 points pending, and each unproved novelty leaves 5 points pending. Review these with the owner before recording any omission or substitution. L02’s local handoff includes its new verified bundle path and hash, feature query samples, and the actual evidence index.

The November 27 execution used medium run `l02-20261127T042828Z` after the smoke and missing-payment checks. The matched DataHub run used the [resumed Airflow capture](../../../../evidence/L02/20261127T042828Z/airflow-resumed/run_manifest.json). The workstation stores Docker data on D:. Its medium Parquet and JSONL source artifacts are under `D:/Codex-L02-20261127T042828Z/medium/raw`. The workspace junction at `tmp/l02/20261127T042828Z/medium` exposes the same files. The [starting and final hashes](../../../../evidence/L02/20261127T042828Z/final-historical-input-hashes.json) match for the generator config, historical DuckDB snapshot and historical Section 03 manifest. [L02 evidence index](../../../../docs/l02-mini-coursework-evidence.md)

The medium [Trino handoff readback](../../../../evidence/L02/20261127T042828Z/medium/section03-handoff-trino.json) gives L03 and L04 the customer `CUS-BDG-00000004` at cutoff `2026-04-24T23:59:00Z`, with two orders in the 90-day feature, official paid revenue of 3,641,000, and zero recent stream orders. The training join shows this customer's label `0` and `CUS-BDG-00000030` with label `1`. The actual two-column table has 7,601 negatives and 4,395 positives. The feature lookup returns no row for `CUS-L02-UNKNOWN`. The daily comparison has no row for May 2.

For the April 10 baseline and the 20 candidate days through April 30, use the same 11,966 customers. Mean order frequency rose from 0.381915 to 0.572037 at the April 30 peak PSI of 0.120527. The status was warning. The zero-order count was 8,064 on April 10 and 7,490 on April 30. Source coverage extends through May 1 at 23:59 UTC. The April 30 seven-day window is `[2026-04-24T00:00:00Z, 2026-05-01T00:00:00Z)`. In the boundary check, a failed-payment order known at the exact start counted, an order at the exact end was excluded, and an order placed in the window but first known a millisecond after close was excluded. The actual source includes the failed-payment order `ORD-BDG-20260424-00004881`. [Fixed-cohort distributions](../../../../evidence/L02/20261127T042828Z/medium/frequency-distributions.json) · [Boundary cases](../../../../evidence/L02/20261127T042828Z/medium/window-boundary-trino.json)

For the local L03, L04 and L06 handoff, use the [verified medium Section 03 manifest](../../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json). Its SHA-256 is `3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53`. The [config snapshot](../../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/runs/bf81811aca0795fb7d1c04f34eea2511fc8a48ef07be26c7c9cdda247ba5d78b/config_snapshot.yaml) records seed 42, a 1.5 post-cutoff rate multiplier and the feature and label windows. The finalizer retained the candidate and accepted the original `spark`, `airflow-resumed` and `datahub` records. Feast `--strict --verify-only` read 11,996 training rows and 22 daily health rows. The L03 next action is to use this exact manifest and the recorded feature query to agree the analyst corpus. L04 and L06 use the same manifest identity with the contracts above. [Release hash and checks](../../../../docs/l02-mini-coursework-evidence.md#verified-section-03-handoff)
