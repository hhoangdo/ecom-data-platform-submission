# L03 — RAG knowledge lifecycle

[Roadmap and status board](../README.md) · [Rubric map](../rubric-map.md) · [Evidence guide](../evidence-guide.md)

## Purpose and examples

Make the assistant retrieve the actual definitions and operational knowledge needed to interpret the same data that the drift tool measures.

Examples: “What does customer order frequency count, and what time window does it use?” and “Which contract/runbook should I consult when this feature distribution changes?”

## Expected output

A small versioned metric/contract/runbook corpus; a real text → chunk → embedding → Feast pipeline; persisted queryable data and actual validation/lineage. The topic replaces the old unrelated policy-support story without rewriting the whole platform.

## Inspect before interviewing

All repository paths below are relative to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission`. Inspect the actual implementation, not only old plans.

- `src/vina_bim_shop/llm/indexing.py`, `retrieval.py`, `ports.py`, `adapters/`, `scripts/llm/build_index.py` and current document sources.
- `infra/feast/`, `infra/feast-registry/`, `infra/orchestration/airflow/`, `infra/governance/` and relevant RAG/index configuration.
- `evidence/04_2_llm_design/completion/28-rag-inference-benchmarks.md` and the actual 17-chunk historical smoke result. Recheck candidate persistence and the DataHub test-double/dry-run paths.
- L02's agreed customer-feature, ID and timestamp contracts.

**Rubric ownership:** E08–E09 (4 points). Contributes actual Feast user/chunk data to E10/E22/E23, but L04 owns API/agent behavior and G03 owns final cloud interaction proof.

**Reference reading:** under `C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops`: `docs/submission/rubric-final-coursework-(final-llm)/rag.md`, `agent_pull_data.md`, and original `benchmark_proof/` retrieval results.. Follow its evidence discipline and stated limitations; do not copy unrelated infrastructure.

## Dependencies and boundary

Requires L01 and L02's data/feature contract. L04 consumes this topic's stable retrieval contract. A small real local integration must not require public HTTPS if loopback is an agreed local address. Deployment of the canonical index on GCP belongs to G02/G03.

## Decisions for the grill-with-docs interview

- Which metric definitions, data contracts, troubleshooting procedures and limitation notes belong in the smallest useful corpus? What replaces the old policy documents?
- How will document identity/version, chunk identity, embedding model and feature-store records remain traceable through re-indexing?
- How do user-feature lookup and chunk lookup use Feast and the actual backing stores? Which paths currently bypass them?
- What existing candidate persistence/validation/promotion mechanism is genuinely needed, and which ceremony can be removed?
- What should happen for missing/stale documents, empty retrieval and failed metadata emission? Choose observable behavior without inventing arbitrary quality thresholds.

These are interview questions, not preselected implementation requirements. Present the actual alternatives and score consequences, recommend a feasible answer, and wait for the owner's decisions.

## Acceptance criteria

- [ ] Corpus definitions agree with L02's data, including customer-frequency window/population/timestamps; example questions have source answers.
- [ ] Real Airflow tasks perform text ingestion, chunking, embedding and Feast persistence; the result survives the agreed process restart.
- [ ] Actual chunk/vector retrieval works through the agreed store; mocks or the old smoke index are not relabelled canonical.
- [ ] Real DataHub entities show the pipeline's lineage, validation and contract; an in-memory test adapter alone is insufficient.
- [ ] Repeat indexing has a meaningful agreed invariant and failure cases have original results. L05 owns formal property-test reporting.
- [ ] Hand L04 actual lookup IDs, schema, examples and failure semantics; hand G02 the reproducible corpus/index/configuration identities.
- [ ] Local proof and pending cloud execution are separately identified; unmeasured retrieval quality remains explicitly unclaimed.

## Simplifications and limitations to explain

Start with a small corpus tied to real implementation facts. Do not invent a large document approval workflow, unsupported “canonical 60-case” gate, or public-ingress requirement solely because v1 mentioned it. Any evaluation threshold must be justified and agreed in L05. Citations explain data definitions; they do not establish why a distribution changed.

## Copyable planning prompt

```text
Plan L03 — RAG knowledge lifecycle only. This is an interview and planning session; do not implement code, delete artifacts, install tools, provision resources, or run a mutating workload. Writing agreed planning/glossary documents is permitted when the host mode allows it. Ask before expanding the topic.

Repository:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission

Read:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/README.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/rubric-map.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/evidence-guide.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/local/L03-rag-knowledge-lifecycle.md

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

The analyst can ask "What counts as customer order frequency, and which runbook should I consult when it changes?" The local proof is an Airflow run with actual stores, a Feast read of the exact cited passages and one L02 customer snapshot, and DataHub readback for the same run. E08 and E09 are worth 2 points each. G03 collects canonical cloud proof.

Use the existing checkout and preserve its uncommitted work. Regenerate neither the historical Section 03 manifest nor the verified L02 handoff. Implementation, mutating workloads, service installation, artifact deletion, activation of either an index or a bundle, and cloud actions each require a separate explicit request. Commands in this plan are recipes for authorized execution. Use the [roadmap](../README.md) for topic status.

### Current paths and gaps

- The manual [Airflow DAG](../../../../infra/orchestration/airflow/dags/rag_index_pipeline.py) has real stage functions and a run-scoped JSON handoff. Normal task context constructs a pipeline with no candidate store or catalog. The local [build CLI](../../../../scripts/llm/build_index.py) uses cached BGE for a dry run without storage writes. Its older cloud trigger expects HTTPS and obsolete corpus and evaluation counts. Use the native Airflow trigger for the local run.
- The [PostgreSQL adapter](../../../../src/vina_bim_shop/llm/adapters/feast_postgres.py) stores candidate rows and ranks vectors. Its Feast registration returns a name. The Feast-named search and chunk reload query SQL directly. The existing Section 03 snapshot reader selects the training label. The [RAG Feast repo](../../../../infra/feast/) describes a SQL registry, PostgreSQL offline store, and Redis-compatible online store. Its feature declarations are dictionaries. The [bootstrap registry](../../../../infra/feast-registry/README.md) has one entity and zero feature views.
- The [RAG catalog adapter](../../../../src/vina_bim_shop/llm/adapters/datahub.py) uses injected callbacks and remembers active emission in process memory. The [L02 emitter](../../../../src/vina_bim_shop/datahub_lineage/emitter.py) already publishes real metadata. Reuse its SDK and readback patterns. The [17-chunk smoke run](../../../../evidence/04_2_llm_design/rag/t27_smoke_index.json) supported [one historical returns answer](../../../../evidence/04_2_llm_design/observability/topic27_live.json). Keep it as smoke evidence.

### 1. Define and version the three sources

Use the [verified L02 manifest](../../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json). Its SHA-256 is `3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53`. Its bundle ID is `b4462598d25182718c436150463b389fca58909f5745b81afb34f4f75384492d`. Resolve the [config snapshot](../../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/runs/b4462598d25182718c436150463b389fca58909f5745b81afb34f4f75384492d/config_snapshot.yaml) and artifacts through that manifest. The earlier finalizer candidate is a different identity. Verify the supplied manifest in place and use a separate load target for the local lookup. [L02 verification record](../../../../docs/l02-mini-coursework-evidence.md#verified-section-03-handoff)

| Proposed file under `data/knowledge/operations/` | Stable ID and source facts |
| --- | --- |
| `customer-order-frequency.md` | `customer-order-frequency`. Count valid placed Gold orders once per order ID and customer in seven UTC calendar days. Customers need a non-null ID and a creation time before midnight after the baseline day. Keep zero-order customers in that fixed cohort. An order needs a placement time in the window and a creation time before the window ends. Eligible failed-payment orders count. For April 30 use `[2026-04-24T00:00:00Z, 2026-05-01T00:00:00Z)`. Cover exact start, exact end, and first known one millisecond after end. [L02 feature contract](L02-mini-coursework-pipelines.md#feature-contracts-for-l03-l04-and-l06) · [Boundary readback](../../../../evidence/L02/20261127T042828Z/medium/window-boundary-trino.json) |
| `customer-order-frequency-contract.md` | `customer-order-frequency-contract`. Describe the daily population result in `agg_feature_health_daily` and the individual cutoff snapshot in `feat_customer_unified`. In the export, `id` maps to `customer_id`, and `event_timestamp` and `created` are the recorded cutoff. `CUS-BDG-00000004` has two 90-day orders, paid revenue of 3,641,000, and zero stream orders in the 60-minute feature at `2026-04-24T23:59:00Z`. The label belongs to the training output and uses a future payment window ending `2026-05-01T23:59:00Z`. [Trino readback](../../../../evidence/L02/20261127T042828Z/medium/section03-handoff-trino.json) |
| `customer-order-frequency-runbook.md` | `customer-order-frequency-runbook`. Check source coverage and UTC bounds, then confirm the cohort and compare distribution buckets. Link the worked example. April 10 is the baseline. Across the 20 comparison days through April 30, PSI peaked at `0.120527` with status `warning`. Both populations had 11,966 customers. Zero-order customers went from 8,064 to 7,490. The recorded comparison uses baseline `[2026-04-04T00:00:00Z, 2026-04-11T00:00:00Z)` and candidate `[2026-04-11T00:00:00Z, 2026-05-01T00:00:00Z)`. The manifest has daily rows for April 10 through May 1 and records source coverage through May 1 at 23:59 UTC. Use the example to explain a change in distribution and the checks needed to investigate a cause. [Distributions](../../../../evidence/L02/20261127T042828Z/medium/frequency-distributions.json) · [L02 execution review](L02-mini-coursework-pipelines.md#execution-review-and-next-action) |

- Start the sources at `1.0.0`. Include `document_id`, category, version, and UTC effective bounds in the Markdown header. The categories are `metric_definition`, `data_contract`, and `runbook`. Record the repository-relative source path and SHA-256 of its UTF-8 LF bytes. Refuse changed content under the same document ID and version. A document's effective bounds describe when the guidance applies. The analysis dates and the L02 feature cutoff belong to the data contract.
- Each release includes one version per document. Keep the previous index, its exact source bytes and hashes, and the citation records for verification. For a runbook edit, bump its version and keep its ID. A citation includes the document ID and version, source path, index version, chunk ID, effective bounds, and passage hash. Resolve the source link against the retained release. Pin dirty-checkout sources by their recorded bytes and hashes so a link to Git HEAD cannot misidentify them.
- Adapt `indexing.py`, `contracts.py`, and the source inventory in `scripts/llm/build_index.py`. Replace the shopper-policy count and filename assumptions in the analyst path with the explicit three-entry inventory. Retain historical inputs and tests that still exercise supported historical behavior. Verify all three headers and search fact coverage. A source missing from the inventory or a duplicate document version fails the build before any persisted candidate changes.

### 2. Build and persist the candidate through Airflow and Feast

**Index identity.** Reuse the existing 400-token windows with an 80-token overlap. Slice the original document text using tokenizer offsets so the citation preserves identifiers and punctuation. Use the chunk ID derived from document ID and version, token range, passage hash, and tokenizer revision. Use `BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` for the tokenizer, both embedding paths, and normalized finite 384-value vectors. Verify the mounted model and tokenizer files against the pin. The index version derives from a canonical hash of the sorted source inventory and indexing configuration, including model and tokenizer identities, chunking, query prefix, normalization, and schema version. An Airflow run ID identifies an attempt. The report separately records the exact chunk IDs, content hashes, and hashes of stored float32 vectors. [Current model settings](../../../../configs/llm/models.yaml)

**Writes and retries.** Make the adapter persist source revisions at the same path and enforce one immutable candidate for the computed version. Use a forward migration under `infra/postgres/edai2/` for the old source-path uniqueness, forced counts, and embedding identity. Bind vectors to the chunk and the embedding configuration so a different configuration can coexist. Compare stored identity and membership inside the candidate transaction, including concurrent insert conflicts. Treat mismatched outputs for an existing version as a failed verification and preserve the original records. Repeat the same inputs under a new DAG run ID. Require the same index version, chunk ID set, content and vector hashes, and row counts. Preserve the earlier payload and active pointer. A runbook-only revision should change its own chunks and the index version while reusing unchanged chunks. Reject conflicting bytes for an existing identity.

**Feast and local runtime.** Reuse the Airflow stage runner, the `infra/feast/` repository, and a PostgreSQL SQL registry. Give L03 a scoped Compose override at `compose/rag.local.yml` to supply pgvector PostgreSQL (`rag-postgres`), persistent Valkey (`rag-valkey`), and the RAG runtime. Enable append-only persistence for Valkey on its project volume. Airflow's existing scheduler depends on Spark and its full image has separate DataHub dependencies. The override must resolve these dependencies for the selected RAG tasks and preserve L02's defaults. Use a staged startup with Airflow and DataHub only as needed. Pin the resolved images and runtime versions in the run record. Use the locked Feast Python SDK `0.65.0`, PostgreSQL and Redis drivers, and the mounted pinned CPU model. Scope the settings and volumes to a fresh Compose project. Keep database credentials out of configuration captures. Mount the three document sources and pinned model read-only, and use a distinct writable handoff directory. Use loopback for host endpoints.

- Convert the dictionary declarations to real Feast entities, feature views, and services. Publish candidate rows from PostgreSQL through Feast into Valkey. Use a candidate-scoped offline projection with an array of float32 values for the vector, so publication and readback can happen before the pointer moves. Use `rag_chunk_lookup` for the keyed chunk service with `index_version` and `chunk_id` as string keys. The payload contains passage text, document ID and version, category, UTC effective bounds, source path, content SHA-256, and `Array(Float32)` for the vector. Use a separate feature-only projection of the verified L02 training export in this isolated store. Record the manifest hash alongside those rows and preserve their cutoff times. The ordinary L02 loader check uses `--verify-only`. Add the isolated load to the L03 Airflow run. Use `customer_snapshot_lookup` with string `id`, UTC `event_timestamp` and `created`, the manifest SHA-256, the integer order/category/event counts, and floating point revenue, average value, and cart-to-purchase ratio. The lookup is the materialized snapshot for the named bundle. L04 owns any historical request behavior.
- At runtime, resolve the active index once per request. Rank its eligible chunks using PostgreSQL/pgvector. Load the passage, vector, and citation fields through the real Feast SDK and Valkey using that same index version and chunk ID. Verify the content hash and the expected citation fields against the ranked row. The offline proof probe can target a named candidate directly. Live search stays tied to the active pointer.
- Update `src/vina_bim_shop/orchestration/rag_index_pipeline.py` and the Airflow DAG to construct real dependencies in each task process. Keep the run handoff on a shared mounted path, with only a reference in XCom. Use task IDs `parse_sources`, `chunk`, `embed`, `postgres_upsert_candidate_and_pgvector_index`, `publish_feast`, `validate`, and `publish_candidate_governance` for the candidate path. Validate the persisted set, each passage and vector, and the opening question plus its definition-only and runbook-only variants. Save the exact expected document IDs and observed passages with hashes. This is a small acceptance check. L05 owns retrieval quality measurements.

### 3. Publish governance and control activation

Adapt the real emitter in `src/vina_bim_shop/datahub_lineage/emitter.py` and the readback in `scripts/datahub/capture_evidence.py` for RAG. Keep the [RAG recipe](../../../../infra/governance/recipes/edai2_rag.yml) aligned with the real entities. Use the actual Airflow DataFlow and task DataJobs, an operational knowledge source dataset, the persisted document/chunk and embedding assets, and the Feast candidate output. Show the source revisions, the upstream and downstream associations, and the candidate output schema. Emit run-specific assertions for corpus and chunk identity, stored hash and vector shape, and actual Feast readback. Link those assertions in a Data Contract on the candidate output. Keep the original GMS response for the job, lineage, schema, assertion results, and contract. Base proof on the GMS readback and the selected native views.

**Activation stays opt-in.** The candidate run ends after DataHub readback. An explicitly authorized activation supplies the candidate ID and expected previous pointer, including null for the first release. Require stored candidate validation and DataHub readback for the same index and run. Verify the required sources are eligible at activation time. Switch the pointer atomically only if the previous value still matches. Persist the activation run ID and previous and new values with the switch so a retry can distinguish a completed switch from a conflicting later one. Resolve serving reads against the chosen version. Record active lineage in DataHub after the switch, with a readback that confirms the reported index.

| Case | Expected behavior and original result |
| --- | --- |
| Required source missing or version reused for altered content | Candidate fails, with the missing path or conflicting identity in its task log. Build the missing-source fixture by copying two inputs to a fresh folder. Preserve the prior pointer and exact source inventory. |
| A document expires | The ranker excludes it at the UTC end boundary. A category lookup for the runbook returns an empty result after expiry. The definition and contract remain available. Prove this with a separate expired-version fixture in a candidate or with a controlled read time. Preserve the effective time, category, and observed result. |
| Search has no eligible rows | Return empty matches and an explicit abstention, proposed code `no_matching_knowledge`. A category/time filter gives a reproducible empty test. Similarity quality beyond these cases belongs to L05. |
| Missing customer or chunk | Return an explicit missing result for an unknown ID. A row that ranked but is missing or fails hash verification during reload is an integrity error. Store failures and timeouts are dependency errors. Keep the request, outcome code, and store logs for each exercised case. |
| Pre-activation DataHub emit or readback fails | Mark the candidate governance task incomplete or failed, keep the existing pointer, and preserve the transport or contract error, run ID, and before/after pointer values. Resume the failed metadata step after DataHub recovers. |
| Active pointer no longer equals the expected value | Fail activation and leave the observed pointer intact. Save both values with the attempted index ID. |
| Post-activation DataHub publication or readback fails | Keep the verified index serving and mark activation evidence incomplete. Retry just the publication step using the durable run and index identity. Confirm the pointer still names that index before publishing it as active. Preserve the failed and successful responses. An older retry must never overwrite a later active record. |

### 4. Run and verify locally after authorization

Use PowerShell in the repository root. Commands marked planned name interfaces that this implementation must supply. Stop at a failed check and preserve its output. Pick an unused project and loopback ports before bringing up the scoped services. The commands assume the planned Compose override uses Airflow web `8082`, DataHub UI `9002`, and GMS `8087` on the host. Use `datahub-gms:8080` and `datahub-frontend:9002` inside Compose. Keep the resulting ports and project name in the run record. Compose needs the batch profile to resolve the root file's Spark service definitions. The targeted L03 startup leaves Spark workloads idle. Set `VBS_L03_MODEL_ROOT` to a verified model directory with `snapshot/` and `model-sha256.json`. The JSON must contain the pinned `revision` and a `files` map from snapshot-relative paths to the expected SHA-256 digests. The model files are mounted read-only. Use the cached `BAAI/bge-small-en-v1.5` snapshot at the pinned Hugging Face revision. The mount must contain the model files, including the bytes behind any cache symlinks. Keep the snapshot and its digest receipt together. [Airflow 2.10.5 CLI reference](https://airflow.apache.org/docs/apache-airflow/2.10.5/cli-and-env-variables-ref.html)

```powershell
$runId = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$project = "vbs-l03-$($runId.ToLowerInvariant())"
$airflowRun = "l03-$runId"
$work = "tmp/l03/$runId"
$proof = "evidence/L03/$runId"
$manifest = 'evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json'
$expectedHash = '3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53'
$python = '.venv/Scripts/python.exe'
$compose = @('compose', '-p', $project, '-f', 'docker-compose.yml', '-f', 'compose/rag.local.yml',
    '--profile', 'ingestion', '--profile', 'lakehouse', '--profile', 'batch', '--profile', 'orchestration', '--profile', 'governance')
$source = 'data/knowledge/operations'

New-Item -ItemType Directory -Path $work, "$proof/shots", "$proof/airflow", "$proof/datahub" -ErrorAction Stop
rtk proxy git status --short --branch | Tee-Object "$proof/git-status.txt"
rtk proxy git rev-parse HEAD | Tee-Object "$proof/git-head.txt"
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $manifest).Hash -ine $expectedHash) { throw 'L02 manifest hash mismatch' }
rtk proxy $python scripts/generate/verify_section03_manifest.py --strict --manifest $manifest | Tee-Object "$proof/section03-strict.txt"
rtk proxy $python scripts/feast/load_section03.py --manifest $manifest --strict --verify-only | Tee-Object "$proof/section03-verify-only.json"

# Planned Compose override. Inspect resolution before starting services.
rtk proxy docker @compose config --services
rtk proxy docker @compose up -d rag-postgres rag-valkey airflow-webserver airflow-scheduler datahub-frontend
rtk proxy docker @compose ps -a | Tee-Object "$proof/compose-before.txt"
Invoke-RestMethod http://localhost:8087/health
rtk proxy docker @compose exec -T airflow-scheduler airflow dags list-import-errors -o json
rtk proxy docker @compose exec -T airflow-scheduler airflow dags unpause rag_index_pipeline

# Planned candidate config. The DAG computes the index version and writes build-report.json.
$candidateConfig = @{
    source_root = "/workspace/$source"
    section03_manifest = "/workspace/$manifest"
    section03_manifest_sha256 = $expectedHash
    handoff_root = "/workspace/$work"
    evidence_root = "/workspace/$proof"
    promote = $false
}
$conf = $candidateConfig | ConvertTo-Json -Compress
rtk proxy docker @compose exec -T airflow-scheduler airflow dags trigger rag_index_pipeline --run-id $airflowRun --conf $conf
rtk proxy docker @compose exec -T airflow-scheduler airflow tasks states-for-dag-run rag_index_pipeline $airflowRun -o json | Tee-Object "$proof/airflow/task-states.json"
```

Use the task-state command again after the run reaches a terminal state. Require the strict verifier to pass, the Feast verification to report 11,996 training rows and 22 health rows, and the DAG to import cleanly. Wait for all candidate tasks to succeed. Preserve their logs from the Airflow log volume or the Airflow task log download. Keep run configuration and original stage outputs under `$proof/airflow`. The build report supplies `index_version`, counts, and hashes. Record three source documents and three versions. Derive the expected chunk count from the actual tokenizer and verified report.

```powershell
# Planned read-only probes. Read the index ID produced by Airflow.
$index = (Get-Content -Raw "$proof/build-report.json" | ConvertFrom-Json).index_version
$readback = @('exec', '-T', 'airflow-scheduler', 'python', '/workspace/scripts/llm/build_index.py',
    '--readback', '--index-version', $index, '--section03-manifest', "/workspace/$manifest")
rtk proxy docker @compose @readback --output "/workspace/$proof/lookup-before.json"
rtk proxy docker @compose exec -T airflow-scheduler python /workspace/scripts/datahub/capture_evidence.py --rag --verify-only --airflow-run-id $airflowRun --index-version $index --gms-url http://datahub-gms:8080 --frontend-url http://datahub-frontend:9002 --output "/workspace/$proof/datahub"

# Restart the scoped stores and Airflow. Reopen the readback in a fresh process.
rtk proxy docker @compose restart rag-postgres rag-valkey airflow-scheduler airflow-webserver
rtk proxy docker @compose ps -a | Tee-Object "$proof/compose-after.txt"
rtk proxy docker @compose @readback --output "/workspace/$proof/lookup-after.json"
Get-Content -LiteralPath "$proof/lookup-after.json"
```

The planned readback mode runs the same rank and Feast lookup code against the specified candidate, records the actual registry and storage identities, and emits requests, passages, hashes, lookup results, selected index, pointer, and outcome codes. It performs zero materialization. After restart and readiness, compare normalized before and after output. IDs, cutoff, feature values, active pointer, chunk set, content hashes, and vector hashes must match. Preserve both originals. Verify retained Airflow logs, the handoff, and DataHub quality history. Use the planned GMS readback again after restart in a fresh output directory. When activation is separately authorized, use the same DAG with an expected candidate ID. The activation run repeats the checks on the approved version before moving the pointer. Set `$prior` to the previously checked pointer, or to `$null` for a confirmed empty pointer. Then verify the real retrieval service before and after its restart.

The following recipe is only for the separately authorized activation and active-service proof. Wait for the activation run to reach the point required by the test before querying the service.

```powershell
$activationConfig = $candidateConfig.Clone()
$activationConfig.promote = $true
$activationConfig.expected_index_version = $index
$activationConfig.expected_active_version = $prior
$activationConfig.evidence_root = "/workspace/$proof/activation"
$activationConf = $activationConfig | ConvertTo-Json -Compress
rtk proxy docker @compose exec -T airflow-scheduler airflow dags trigger rag_index_pipeline --run-id "$airflowRun-activate" --conf $activationConf

# Planned service on the same stores. Capture a response before and after restart.
rtk proxy docker @compose up -d rag-retrieval
$question = @{
    query = 'What counts as customer order frequency, and which runbook should I consult when it changes?'
    top_k = 4
} | ConvertTo-Json -Compress
Invoke-RestMethod http://127.0.0.1:8092/readyz
$activeBefore = Invoke-WebRequest -Method Post -Uri http://127.0.0.1:8092/v1/retrieval/search -ContentType 'application/json' -Body $question
$activeBefore.Content | Tee-Object "$proof/active-before.json"
rtk proxy docker @compose restart rag-retrieval
# Wait for readiness, then capture the raw response.
Invoke-RestMethod http://127.0.0.1:8092/readyz
$activeAfter = Invoke-WebRequest -Method Post -Uri http://127.0.0.1:8092/v1/retrieval/search -ContentType 'application/json' -Body $question
$activeAfter.Content | Tee-Object "$proof/active-after.json"
```

Compare the two HTTP responses for the same index version, eligible passages with matching citation IDs and hashes, and the expected definition and runbook. Save the original response and readiness result. A ready process with no expected passage is a failed retrieval check.

Repeat the candidate trigger with `--run-id "$airflowRun-repeat"` and a fresh evidence directory in the candidate configuration. Run negative fixtures with separate run IDs and outputs. For the DataHub transport failure, stop only this project's `datahub-gms` after the Airflow scheduler is ready. Trigger the candidate and save the failed governance task log and pointer readback. Start `datahub-gms`, wait for `/health`, and retry the governance step for the same run in Airflow Grid. If its two downstream tasks already show `upstream_failed`, clear just those tasks and the governance step together for that run. Preserve the original try log. A post-activation interruption check requires the separate activation request. Stop only this project's services if the execution request includes stopping them. Preserve volumes for readback.

Run focused regression checks after the planned edits. Require passing results and a whitespace-clean diff for the touched files. Use the existing tests to cover parser/identity rules, lookup errors, lifecycle, and L02 contract preservation. Add direct regression assertions for the new boundaries where needed. Tests with doubles support the code review. Use the real, separately captured outputs above for the integration claim.

```powershell
rtk proxy $python -m pytest -q tests/unit/llm/test_indexing.py tests/unit/llm/test_retrieval.py tests/unit/llm/test_build_index_rollback.py tests/unit/llm/test_quality_coverage.py tests/integration/llm/test_airflow_datahub.py tests/integration/llm/test_section03_ingestion.py tests/contract/llm/test_section03_contract.py
rtk proxy git diff --check
```

### 5. Capture native evidence and hand off the result

Use the original run folder for evidence. Preserve source snapshots and build and validation reports, Airflow task state and task logs, real Feast responses, DataHub API responses and entity URNs, and results of the repeat and failure checks. The evidence index in `docs/l03-rag-knowledge-evidence.md` links each claim to its original output and native capture. Record run ID and UTC time, source revision and dirty-source hashes, model, image, configuration, index and L02 manifest identities, and expected and observed results. Store no credentials. [Evidence guide](../evidence-guide.md)

| Proof | Native view and exact check | File under `$proof/shots` |
| --- | --- | --- |
| E08 pipeline | At `http://localhost:8082`, open `rag_index_pipeline` in Grid and Graph and select the recorded Airflow run. Show successful ordered text, chunk, embed, storage, Feast, validation, and governance tasks. Open the `embed` and `publish_feast` logs. Show chunk count, vector dimension, index version, and actual store readback. | `01-airflow-graph.png`, `02-airflow-task-logs.png` |
| E08 persisted lookup | In Windows Terminal run the planned Feast readback before and after restart. Show the same named candidate, a passage and citation hash for the runbook, the customer ID, cutoff, and count of two. Use a second frame for the restart if needed. | `03-feast-lookup.png`, `04-feast-after-restart.png` |
| E08/E09 lineage | At `http://localhost:9002`, search `rag_index_pipeline`. Select the actual RAG DataJob, open Lineage, and follow the upstream operational documents and downstream candidate/Feast assets. Use the URNs and selected run from the GMS readback. | `05-datahub-lineage.png` |
| E09 schema, validation, and contract | Open the named candidate output, check Columns, then Quality and the Data Contract. Open the assertion run for the same Airflow run ID. Show the contract checks that passed and the observed run identity. | `06-datahub-schema.png`, `07-datahub-contract.png` |
| Failure and recovery | Select the negative Airflow run in Grid. Open the failed task log and show the explicit missing input or DataHub error. In Terminal show the corresponding pointer or empty retrieval result. If activation was authorized, show the successful publication retry and active index readback. | `08-airflow-negative.png`, `09-failure-readback.png` |

If agent capture is unavailable, the owner uses the same commands, URLs, run IDs, entities, and filenames. Sign in to the local UIs with the established account if prompted. Open the exact native page or terminal output, use Win+Shift+S, save under `$proof/shots`, and reopen each PNG at normal reading size. Keep original logs and responses even if a screenshot needs recapture. In the evidence index, name the failed or missing check when its underlying result cannot be reproduced.

**L04 handoff.** Provide the actual two Feast service names and field types, `id = customer_id`, the chosen manifest hash, the known and unknown customer examples, the event and creation timestamps, the numeric feature fields, and the feature-only contract. For chunks give `index_version` and `chunk_id`, document ID and version, category, effective bounds, source path, exact passage, content SHA-256, and the vector type and model pin. Provide a verified citation for the opening question, plus results for a stale runbook, empty retrieval, missing ID, integrity violation, and dependency failure. Include the L02 daily health path and date bounds. L04 owns the analyst response, drift date and readiness behavior, and Agent/MCP/API proof.

**G02 handoff.** Provide the three exact source snapshots, manifests and digests, source version map, code and image identities, tokenizer and model file hashes, chunk settings, and index and validation identities. Provide the DAG image, required DAG configuration and mounts, PostgreSQL/Valkey and Feast registry wiring, DataHub endpoints and URNs, and activation prerequisites. Reconcile the current Feast chart's bundled ephemeral Redis and empty registry with the agreed Valkey-backed runtime. G03 executes and captures canonical cloud proof. Keep E08–E09 pending where the required live evidence is missing. The pilot checks retrieval of the named sources. Broader retrieval quality and agent behavior are separate evidence claims.

### 6. Local closeout

Local L03 is complete when the candidate recovers after the DataHub outage and the three remaining terminal captures and recovery evidence are linked and verified. Live activation and post-activation recovery are a separate, opt-in rehearsal. G03 owns canonical cloud proof for E08–E09.

Reuse the stopped Compose project `vbs-l03-20261202t102552z`, its six volumes, and the [existing run evidence](../../../../docs/l03-rag-knowledge-evidence.md). The original candidate build, Feast restart readback, repeat build, missing and expired source cases, and DataHub contract already have results. L04 and G02 have their handoffs.

1. Capture `03-feast-lookup.png`, `04-feast-after-restart.png`, and `09-failure-readback.png` using the terminal fallback in the evidence index. Use the saved original outputs. Verify the customer cutoff and count, candidate and chunk IDs, citation hash, and active pointer in the images.
2. After an explicit request to run the drill, resume the same scoped project with its existing volumes. Record the current active pointer, candidate identity, and Airflow and DataHub health. Use a fresh Airflow run ID and a separate evidence directory, the original corpus and model settings, and `promote=false`. During an authorized, scoped DataHub outage, require `publish_candidate_governance` to report a real failure while the active pointer stays unchanged. Save the original task log and pointer readback. If the host blocks the outage method, keep this check open until a permitted rehearsal is available.
3. Restore DataHub and let Airflow use its scheduled retry while the task is `up_for_retry`. After a terminal failure, clear `publish_candidate_governance` for that run and include its two downstream tasks only if they were marked `upstream_failed`. With `promote=false`, both record `promotion:not-requested`. Preserve the failed attempt and successful GMS readback. Verify the same candidate, the recovery run’s lineage and contract, and the unchanged active pointer. Verify the recovery run has zero local governance rows before the retry and one after, tied to the original validation hash. Check that the completed build, Feast, and validation task attempts and artifacts were reused.
4. Link and verify the new evidence in the evidence index. Check the applicable L03 acceptance criteria and update topic status only on the roadmap. Preserve the original outputs and both L02 manifests.
