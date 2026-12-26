# L04 — Drift tools, agents, and chat

[Roadmap and status board](../README.md) · [Rubric map](../rubric-map.md) · [Evidence guide](../evidence-guide.md)

## Purpose and examples

Give the analyst one understandable entry point that can consult definitions and measure customer-feature drift, rather than two unrelated demonstrations.

Examples: “Define the order-frequency feature and check whether it changed between these two periods” and “Which user features and contract should I inspect before acting on this alert?” A measured change is evidence to investigate, not a causal diagnosis.

## Expected output

An agreed set of analyst questions, validated async feature/chunk and drift APIs, two actual MCP tool contracts, coordinator routing, an honest local interaction rehearsal, and two runnable notebook demonstrations.

## Inspect before interviewing

All repository paths below are relative to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission`. Inspect the actual implementation, not only old plans.

- `src/vina_bim_shop/llm/api/`, `mcp/`, `coordinator.py`, `drift.py`, `routing.py`, `contracts.py`, `safety.py`, and `adapters/direct.py`.
- `infra/kagent/`, `infra/agentgateway/`, `infra/agentregistry/`, `configs/llm/routing.yaml`, `notebooks/edai2/`.
- `evidence/04_2_llm_design/completion/26-keda-agent-ha-registry-rollbacks.md`, `29-evaluation-ab-notebooks-load-test-evidence.md` and current API/UI routes.
- L02/L03's actual Feast lookup, drift dataset and corpus contracts. Check the historical direct adapter's support-only path and its experiment-variant behavior.

**Rubric ownership:** E10–E11, E16–E17, E22–E23 (8 points). Supplies behavior for the replicated/sandboxed/registered specialist and coordinator rows owned by L06. G03 supplies the final live agent/UI proof demanded by the shared workbook headings.

**Reference reading:** under `C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops`: `docs/submission/rubric-final-coursework-(final-llm)/agent_pull_data.md`, `agent_recommendation_servicce.md`, `agent_coordinator.md`, `agent_notebooks.md`.. Follow its evidence discipline and stated limitations; do not copy unrelated infrastructure.

## Dependencies and boundary

Requires L02/L03's agreed data and retrieval contracts. Define logical behavior and local tests before L06 packages it. Real cloud model serving, registry, sandbox replicas and autoscale are verified by G02/G03; do not require those to accept a clearly labelled local contract check.

## Decisions for the grill-with-docs interview

- What exact questions route to retrieval, drift, or both, and what response makes the measured facts and cited definitions clear?
- Which API/MCP interfaces already work, what genuinely needs changing, and how are feature ID and chunk ID lookup both demonstrated?
- How should unknown IDs, missing baselines, invalid periods, unsupported questions and tool failure appear to the analyst?
- Which single agent/coordinator path is official? What happens to the support-only direct fallback without maintaining a second architecture?
- Which UI and two notebook journeys demonstrate actual agent → MCP → Feast/drift interaction rather than just calling helper functions?

These are interview questions, not preselected implementation requirements. Present the actual alternatives and score consequences, recommend a feasible answer, and wait for the owner's decisions.

## Acceptance criteria

- [ ] Two concrete analyst journeys connect retrieval definitions and measured drift; no output implies causation without evidence.
- [ ] FastAPI/Pydantic validation, health/readiness and real async handling are verified with meaningful invalid-input/failure cases.
- [ ] Both user-feature and chunk lookup operate through the agreed Feast-backed path; drift uses the agreed baseline/current data.
- [ ] MCP protocol/capabilities and coordinator routing are exercised. A direct HTTP retrieval call alone is not called agent/MCP proof.
- [ ] The official chat flow supports both agreed specialist behaviors. Any local inference fixture is explicitly labelled and leaves live generation proof to G03.
- [ ] Two notebooks are runnable against explicit endpoints, preserve actual output when run, and separate offline fixtures from real integration runs.
- [ ] Interfaces, sample requests/answers and runtime dependencies are handed to L05/L06. G03 repeats the actual live journeys through the final chat UI.

## Simplifications and limitations to explain

Keep the assistant read-only: no marketplace order mutations or invented operational autonomy. Prefer ordinary clear routing over extra agents. Do not make provider-specific tooling an unexplained learning prerequisite. Stochastic wording is not a sensible idempotency assertion; preserve deterministic data/tool invariants separately.

## Copyable planning prompt

```text
Plan L04 — Drift tools, agents, and chat only. This is an interview and planning session; do not implement code, delete artifacts, install tools, provision resources, or run a mutating workload. Writing agreed planning/glossary documents is permitted when the host mode allows it. Ask before expanding the topic.

Repository:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission

Read:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/README.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/rubric-map.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/evidence-guide.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/local/L04-drift-agents-chat.md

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

### Analyst journeys

Use one read-only chat path for the [data operations assistant](../../../../CONTEXT.md). The chat facade calls the kagent coordinator through the private agent gateway. The coordinator calls the selected specialist agents. Each specialist calls its own MCP tool over Streamable HTTP. The two tools share service logic with the async HTTP APIs.

| Analyst asks | Route and evidence |
| --- | --- |
| “What counts as customer order frequency, and which runbook should I use?” | Retrieval specialist → `search_ecommerce_knowledge` → pgvector ranks eligible passages and Feast `rag_chunk_lookup` verifies them. Explain the seven UTC day rule, eligible placed orders, and the fixed cohort. Cite the metric definition and the **Customer order frequency investigation runbook**. |
| “Did order frequency change between April 11 and April 30, 2026, and what context can you show for CUS-BDG-00000004?” | Drift specialist → `detect_customer_order_drift` → active PostgreSQL daily health view and Feast `customer_snapshot_lookup`. Report the April 10 baseline, April 30 peak PSI of 0.120527, warning status, and population of 11,966. Show the customer's two 90-day orders and the cutoff of April 24 at 23:59 UTC in a separate part of the answer. |
| “Explain what counts, then check April 11–30, 2026.” | Call both specialists. If either part fails, keep the verified part and name the cause of the missing part in plain language. A retrieval timeout leaves the verified drift result visible. A missing health row leaves the cited definition visible. |
| “Did order frequency change recently?” | Ask for the comparison dates and show the published range, April 11 through May 1, 2026 for this bundle. Use the manifest's baseline if the analyst leaves it implicit. Answer an independently requested definition while asking for dates. |

The measured result describes the seven-day population feature. The customer snapshot describes one customer at its own cutoff. A cited runbook can guide the investigation. Claims about the cause need separate evidence.

### 1. Bind the read services to the verified inputs

Use the [selected medium manifest](../../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json), SHA-256 `3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53`. It contains 11,996 training rows and 22 daily health rows. The [Trino queries and results](../../../../evidence/L02/20261127T042828Z/medium/section03-handoff-trino.json) supply the expected values. The [L03 Feast readback](../../../../evidence/L03/20261202T102552Z/lookup-after.json) supplies the known and unknown keys, cutoff and feature values, exact passages, and citation hashes. Its candidate is `rag-02c576560355c146a5012eb0260e3fb6df675cbc7cb2ce0e8d23e2ed13d00cb3`. Its recorded active pointer is null. Read the actual pointer again before rehearsal.

- **Drift contract.** In `llm/drift.py`, `llm/api/drift.py`, and the PostgreSQL adapter, use the strict Section 03 loader to derive the manifest identity, artifact hash, published dates, window length, cohort, and thresholds. Here the baseline is April 10, the daily health bounds are April 10 through May 1 inclusive, and warning and alert begin at 0.10 and 0.15. Require the selected hash in the active PostgreSQL view. Bind the hash and both date reads to one consistent database snapshot so an activation cannot mix bundles during a comparison. Check readiness against the selected manifest and stores. A process with a missing or mismatched publication stays live and unready.
- **Date contract.** The baseline request is the seven-day UTC window ending after the baseline observation day. The worked example uses `[2026-04-04T00:00:00Z, 2026-04-11T00:00:00Z)` and `[2026-04-11T00:00:00Z, 2026-05-01T00:00:00Z)`. Accept one to 30 complete comparison days within the published range, starting after the baseline day. Read the baseline and the requested comparison days. Leave any intervening dates outside the query or validation set. Require each requested date once, with the fixed cohort and finite values. Return the highest PSI, its monitoring date, the matching mean and status, the baseline mean, and the number of comparison days. For these inputs the means are 0.381915 and 0.572037, rounded for display. Use the existing latest-day tie break. Return the Section 03 and feature-health hashes and bind the result citation to the measured payload.
- **Feature and chunk contracts.** Reuse `FeastOnline` and `OperationsStore` in `llm/adapters/feast_online.py` and `llm/operations_rag.py`. Add async keyed reads in `llm/api/retrieval.py` at `GET /v1/retrieval/customers/{id}` and `GET /v1/retrieval/chunks/{index_version}/{chunk_id}`. Use Pydantic validation for keys and response types. Keep these reads private. Use the selected manifest for `customer_snapshot_lookup`, with string `id = customer_id`. Return the actual materialized snapshot, `event_timestamp`, `created`, and `manifest_sha256`. Drift can include that snapshot if it is eligible by the comparison end. Keep the future-payment label in the offline training output. Use `rag_chunk_lookup` with the selected active index and chunk key. Return the verified passage, source path, document ID, version, effective bounds, and content SHA-256. Reuse the same ranked-row and Feast integrity checks as `POST /v1/retrieval/search`. Keep explicit named-candidate reads in the offline readback command.
- **Async and probes.** Keep database and HTTP I/O async. Run the synchronous Feast SDK off the event loop, with bounded dependency calls and deadlines. Keep `GET /healthz` as process liveness. Use `GET /readyz` to check actual dependencies, with 200 when ready and 503 otherwise. Retrieval readiness requires the verified active index and its usable query and Feast dependencies. Drift readiness requires the selected bundle in its active view and the Feast dependency. Publish the verified manifest hash, baseline date, and inclusive monitoring dates in the drift readiness payload. Supply the same verified metadata to the coordinator so it can state the supported dates and check the result's manifest identity. Verify that another request and a liveness probe can complete while one read waits. Check timeouts, cleanup, and sanitized error output under concurrent calls.

### 2. Wire the two MCP tools and the coordinator

Keep the existing names `search_ecommerce_knowledge` and `detect_customer_order_drift` in `llm/mcp/`. Keep tool input and output schemas aligned with the HTTP models for search and drift. Validate optional `id` consistently when omitted or null. Check that the advertised schemas resolve over the wire. Preserve each typed outcome across HTTP, MCP, the specialist, and chat.

In `llm/api/chat.py`, `llm/adapters/kagent.py`, `llm/coordinator.py`, `llm/routing.py`, `llm/contracts.py`, `llm/safety.py`, and `configs/llm/routing.yaml`, wire a real async agent-to-agent (A2A) transport and a dependency readiness probe. Keep `v1-primary` as the default destination. Keep the existing agent and model experiment destinations distinct and verify which destination receives each request. Keep the existing `support` wire value for retrieval, add the combined route, and label the route as operational knowledge in analyst-facing text. Route by the analyst's intent. The word “frequency” by itself is insufficient to select drift. Validate date arguments before the specialist calls MCP. Keep one official chat path. Remove the direct adapter selection and its release environment settings when the coordinator path works. Preserve historical results and direct HTTP diagnostics.

Align `infra/agentgateway/edai2/`, `infra/helm/edai2/values/`, `infra/helm/edai2/service-agent/templates/`, and the agent registry descriptors with the actual A2A target, each specialist's one MCP tool, and the credentials for those routes. The current A2A routes point at `coordinator-agent`. The current facade creates the kagent adapter without transport and readiness hooks. Resolve both before accepting a wiring check. Verify tool bindings on the running agents. Keep the coordinator out of stores and MCP servers, and give specialists only the read tools they need. Chat readiness depends on the coordinator transport. A temporarily unavailable specialist should still allow a verified answer from the other specialist.

Keep evidence attached to each verified result. For knowledge, carry the exact tool passage and its immutable citation into chat. For population drift, attach the feature, dates, manifest and health digests, and verified result hash. Attach the cutoff and manifest identity to the customer snapshot. Preserve distinct task outcomes when a tool abstains, fails, or times out. Check citation bindings before rendering each part. Drop a part whose citation fails and keep any independent verified part. If neither part is verified, explain why the answer is unavailable. Record actual tool attempts with their IDs, durations, and outcomes. A coordinator transport failure has no specialist tool record unless a tool attempt was observed. Keep credentials and raw customer content out of telemetry.

| Case | API or tool outcome | Analyst sees |
| --- | --- | --- |
| Malformed JSON, bad field type, empty or malformed ID, reversed timestamps, or a non-UTC or partial day | HTTP 422 with `validation_error`. MCP rejects the invalid tool arguments. | A request to correct the invalid input. Missing comparison dates in chat prompt for clarification. |
| Well-formed dates outside publication, a different baseline, or a missing requested health row | HTTP 409 with `feature_unavailable`. Carry the published bounds and the affected dates where known. | The comparison could not be made, with the supported dates or missing data identified. |
| Unknown customer or snapshot beyond the requested cutoff | Direct lookup returns 404 for an unknown customer. In drift, return the verified population result and no customer snapshot. Use distinct reasons for a missing key and a snapshot after the cutoff. | “No snapshot found for this ID” or “No snapshot available at this cutoff,” alongside the verified population result. |
| No eligible knowledge match | HTTP 200 with `abstained=true` and `no_matching_knowledge`. | No matching operational knowledge for that request. |
| Missing keyed chunk, empty active pointer, or citation mismatch | Return 404 for a missing direct key, 409 `index_unavailable` for the empty pointer, and 409 `citation_integrity` for an expected passage that is missing or fails verification. | The relevant missing or unavailable result. A citation failure withholds the affected claim and passage. |
| Store or transport exception, or deadline exceeded | Keep `dependency_failure` and `dependency_timeout` distinct. Return HTTP 503 from the affected read API and the corresponding MCP error. | Identify what could not be loaded. Show other verified parts when available. |
| Unsupported or unsafe chat request | Return a typed abstention or safety outcome. Preserve the existing input checks and redaction. | Explain the supported read-only help or report that the request was rejected. |

If only the optional Feast snapshot lookup fails, return the verified drift result with a typed error for the snapshot. A dependency failure on this optional lookup is distinct from a missing ID or a snapshot beyond the cutoff.

### 3. Verify in the current checkout

These PowerShell recipes are for authorized execution. Keep the current checkout and its uncommitted work. Service installation, writes to data stores, activation of either pointer, and cloud actions require separate explicit authorization. Keep the L02 and L03 originals. Use the existing Python environment and save new outputs under a fresh run directory.

```powershell
$run = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$proof = "evidence/L04/$run"
$python = '.venv/Scripts/python.exe'
$manifest = 'evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json'
$manifestSha = '3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53'
$index = 'rag-02c576560355c146a5012eb0260e3fb6df675cbc7cb2ce0e8d23e2ed13d00cb3'
$chunk = '6c82e0edbc01cfbd382ee5c58082ec75f812396495d2e4780c91e89fd8a7ecb0'
New-Item -ItemType Directory -Path "$proof/shots", "$proof/notebooks" -ErrorAction Stop
rtk proxy git status --short --branch | Tee-Object "$proof/git-status.txt"
rtk proxy git rev-parse HEAD | Tee-Object "$proof/git-head.txt"
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $manifest).Hash -ine $manifestSha) { throw 'Section 03 hash mismatch' }
rtk proxy $python scripts/generate/verify_section03_manifest.py --strict --manifest $manifest | Tee-Object "$proof/section03-strict.txt"
if ($LASTEXITCODE -ne 0) { throw 'Section 03 strict verification failed' }
rtk proxy $python scripts/feast/load_section03.py --manifest $manifest --strict --verify-only | Tee-Object "$proof/section03-verify.json"
if ($LASTEXITCODE -ne 0) { throw 'Section 03 verify-only failed' }
```

Require the expected manifest hash and 11,996 training and 22 health rows. Run focused regression checks after the interface work. Extend existing tests for the failure table, later comparison start, manifest mismatch during reads, async overlap, routing and partial results, and valid citation bindings. Replace the notebook checks for placeholder-only cells with checks for runnable source and cleared outputs.

```powershell
rtk proxy $python -m pytest -v tests/contract/llm/test_api_contracts.py tests/contract/llm/test_mcp_contracts.py tests/contract/llm/test_section03_contract.py tests/unit/llm/test_retrieval.py tests/unit/llm/test_drift.py tests/unit/llm/test_coordinator.py tests/unit/llm/test_notebooks.py tests/unit/llm/test_operations_rag.py 2>&1 |
    Tee-Object "$proof/pytest.txt"
if ($LASTEXITCODE -ne 0) { throw 'Focused L04 tests failed' }
rtk proxy git diff --check
```

**Candidate readback.** Reuse the scoped L03 stores and pinned BGE model. With the existing project running under the [L03 Compose recipe](L03-rag-knowledge-lifecycle.md#4-run-and-verify-locally-after-authorization), run the readback below. Check the same candidate, known and unknown snapshots, definition and runbook passages, and pointer value. The runbook content SHA-256 is `716b7a8095dc5b1425705e671dfcab7a5e1c8948e85767e149bb5742aeb8d392`.

```powershell
$compose = @('compose', '-p', 'vbs-l03-20261202t102552z', '-f', 'docker-compose.yml', '-f', 'compose/rag.local.yml',
    '--profile', 'ingestion', '--profile', 'lakehouse', '--profile', 'batch', '--profile', 'orchestration', '--profile', 'governance')
rtk proxy docker @compose exec -T airflow-scheduler python /workspace/scripts/llm/build_index.py --readback --index-version $index --section03-manifest "/workspace/$manifest" --output "/workspace/$proof/candidate-readback.json"
```

The `rag-retrieval` container has the same image, so it can run this command without starting Airflow. Its checkout is read-only. Write the output to `/tmp` there and copy it to `$proof`.

**Active-index rehearsal.** With explicit index activation authorization, apply the [L03 activation recipe](L03-rag-knowledge-lifecycle.md#4-run-and-verify-locally-after-authorization) to the named candidate and the freshly read prior pointer. Preserve the validation and governance records, the activation receipt, pointer readbacks, and retrieval readiness after restart. Confirm the before-activation search returns 409 `index_unavailable` if the pointer is still empty. Confirm the after-activation search returns the exact eligible passages. Compare the candidate and active results for source, version, content, and hash.

**Active Section 03 rehearsal.** Use the same PostgreSQL active view locally and on the release. The current Helm import job passes the bare `FeastPostgresAdapter` as its factory. That factory lacks the configured connection and real Feast and Valkey activation hooks required by the loader. L06 supplies the working factory and runtime environment. On an authorized setup, use `infra/postgres/edai2/003_section03_features.sql` for the Section 03 schema. The existing L03 PostgreSQL service does not mount that file. Confirm the schema and read the feature-only projection in Feast for the selected manifest. With separate explicit bundle activation authorization, run the loader through that factory in the selected runtime, using the mounted manifest path and existing credential injection. Capture stdout, exit code, the prior and selected hashes, row counts, and real readback fingerprints.

```powershell
# In the configured runtime, set these paths and factory reference from the L06 run configuration.
python scripts/feast/load_section03.py --manifest $env:EDAI2_SECTION03_MANIFEST --strict --activate --adapter-factory $env:EDAI2_SECTION03_ADAPTER_FACTORY
```

Require `activated` or a verified same-hash `noop`, followed by a real view and Feast readback. Keep drift unready on an absent or mismatched active hash. If a dependency or activation prerequisite is missing, save its failure and leave the affected integration proof pending. The installed local kagent runtime and its supported snapshot storage are also prerequisites. The current SandboxAgent template emits a `gs://` location. L06 must supply local-compatible wiring for the same agent path or record the local blocker. A fixture may replace inference for a labelled rehearsal while real A2A, MCP, and store calls remain observable.

**Direct HTTP checks.** Use these proposed loopback bindings for the rehearsal and record the actual ports if any are occupied. Start the existing `rag-retrieval` service on 8092 after authorized setup. Start each other ASGI app in its configured environment, using the selected manifest and real store or A2A settings supplied by the agreed runtime. Within Compose, bind the container ports and publish only to loopback. Use explicit POST bodies for the worked dates. The existing drift smoke script chooses its dates relative to the end of publication.

```powershell
# Add '-f', 'compose/rag.l06.yml' to $compose first. It supplies the drift service on port 8093.
rtk proxy docker @compose up -d rag-retrieval rag-drift
# Run the chat service in its own terminal. Read the key from the Git-ignored local file.
$env:EDAI2_COORDINATOR_A2A_URL = 'http://127.0.0.1:18080/a2a/coordinator/edai2'
$env:EDAI2_COORDINATOR_A2A_KEY = (Select-String '^EDAI2_LOCAL_FACADE_KEY=(.+)$' tmp/l06/local-secrets.env).Matches[0].Groups[1].Value
$env:EDAI2_SECTION03_MANIFEST = $manifest
$env:EDAI2_CHAT_DEADLINE_SECONDS = '300'  # For this CPU only. The default stays 22.
$env:PYTHONPATH = 'src'
& $python -m uvicorn vina_bim_shop.llm.api.chat:app --host 127.0.0.1 --port 8094
```

```powershell
$retrieval = 'http://127.0.0.1:8092'
$drift = 'http://127.0.0.1:8093'
$chat = 'http://127.0.0.1:8094'
function Save-L04Probe ($name, $uri, $body = $null) {
    $argsForCurl = @('--silent', '--show-error', '--max-time', '360', '--output', "$proof/$name.json", '--write-out', '%{http_code}')
    if ($null -ne $body) {
        # Works in Windows PowerShell 5.1, which cannot write UTF-8 without a byte order mark through Set-Content.
        [IO.File]::WriteAllText("$((Get-Location).Path)/$proof/$name.request.json", ($body | ConvertTo-Json -Depth 8))
        $argsForCurl += @('--header', 'Content-Type: application/json', '--data-binary', "@$proof/$name.request.json")
    }
    & curl.exe @argsForCurl $uri | Tee-Object "$proof/$name.status.txt"
    if ($LASTEXITCODE -ne 0) { throw "Transport failure for $name" }
}
$comparison = @{
    id = 'CUS-BDG-00000004'
    baseline_window = @{ start = '2026-04-04T00:00:00Z'; end = '2026-04-11T00:00:00Z' }
    candidate_window = @{ start = '2026-04-11T00:00:00Z'; end = '2026-05-01T00:00:00Z' }
}
$knowledge = @{ query = 'What counts as customer order frequency, and which runbook should I use?'; top_k = 4 }
Save-L04Probe retrieval-health "$retrieval/healthz"
Save-L04Probe retrieval-ready "$retrieval/readyz"
Save-L04Probe drift-health "$drift/healthz"
Save-L04Probe drift-ready "$drift/readyz"
Save-L04Probe chat-ready "$chat/readyz"
Save-L04Probe customer-known "$retrieval/v1/retrieval/customers/CUS-BDG-00000004"
Save-L04Probe customer-missing "$retrieval/v1/retrieval/customers/CUS-L02-UNKNOWN"
Save-L04Probe chunk-known "$retrieval/v1/retrieval/chunks/$index/$chunk"
$missingChunk = '0' * 64
Save-L04Probe chunk-missing "$retrieval/v1/retrieval/chunks/$index/$missingChunk"
Save-L04Probe search "$retrieval/v1/retrieval/search" $knowledge
Save-L04Probe drift-worked "$drift/v1/drift/detect" $comparison
$comparison.candidate_window.start = '2026-04-20T00:00:00Z'
Save-L04Probe drift-gap "$drift/v1/drift/detect" $comparison
$comparison.id = 'CUS-L02-UNKNOWN'
Save-L04Probe drift-unknown "$drift/v1/drift/detect" $comparison
Save-L04Probe drift-invalid "$drift/v1/drift/detect" @{ candidate_window = 'invalid' }
$comparison.candidate_window = @{ start = '2026-05-02T00:00:00Z'; end = '2026-05-03T00:00:00Z' }
Save-L04Probe drift-unpublished "$drift/v1/drift/detect" $comparison
```

Require 200 and valid bodies for the healthy and successful checks. Verify the known feature and chunk identities and the two population results. Require 404 for missing direct keys, 200 with an unchanged population result for the unknown drift customer, 422 for an invalid body, and 409 for the unpublished day. Save the 503 readiness and dependency cases separately. Run integrity and timeout fixtures against the isolated test runtime. Preserve the expected failure logs and check that the other requested part still renders when it is verified.

### 4. Capture protocol and agent evidence

Use the Streamable HTTP apps mounted in the local APIs at `http://127.0.0.1:8092/mcp` for retrieval and `http://127.0.0.1:8093/mcp` for drift. The MCP protocol check uses the existing Python SDK. In `tests/contract/llm/test_mcp_contracts.py`, exercise `ClientSession.initialize()`, `list_tools()`, and `call_tool()` against both running endpoints, then save their original replies. Verify the one published tool per endpoint, its input and output schemas, the known result, and a rejected malformed call. Use explicit opt-in endpoints and run output paths for live checks so the ordinary suite stays self-contained.

```powershell
$env:EDAI2_RETRIEVAL_MCP_URL = "$retrieval/mcp"
$env:EDAI2_DRIFT_MCP_URL = "$drift/mcp"
$env:EDAI2_L04_EVIDENCE_DIR = (Resolve-Path $proof).Path
# The integration cases use the URLs and save the original replies under the run directory.
rtk proxy $python -m pytest -q tests/contract/llm/test_mcp_contracts.py -k live_mcp
```

Update `notebooks/edai2/drift_agent_mcp.ipynb` and `notebooks/edai2/retrieval_agent_mcp.ipynb` to use an explicit chat endpoint, run directory, and selected identities. Put direct protocol checks in their own cells if included. Make the successful demonstration submit the analyst prompt through the coordinator. Display the original response and a matching agent and MCP call ID or correlated trace. Save the original tool arguments and result, terminal task outcome, selected specialist and model or fixture identity, and store identities. For drift, show the known snapshot, unknown ID outcome, and population comparison. For retrieval, show the metric and runbook passages, chunk IDs, and content hashes for the active index. A notebook stops on an unsuccessful or mismatched response. Keep the source notebooks cleared and save the executed copies separately.

```powershell
$env:EDAI2_CHAT_BASE_URL = $chat
$env:EDAI2_SECTION03_MANIFEST_SHA256 = $manifestSha
$env:EDAI2_RAG_INDEX_VERSION = $index
$env:EDAI2_RUN_ID = $run
$env:EDAI2_L04_EVIDENCE_DIR = (Resolve-Path $proof).Path
if ($env:EDAI2_INFERENCE_MODE -notin @('live', 'fixture')) { throw 'Record the actual inference mode first' }
rtk proxy $python -m nbconvert --to notebook --execute --ExecutePreprocessor.timeout=400 --output-dir "$proof/notebooks" notebooks/edai2/drift_agent_mcp.ipynb
rtk proxy $python -m nbconvert --to notebook --execute --ExecutePreprocessor.timeout=400 --output-dir "$proof/notebooks" notebooks/edai2/retrieval_agent_mcp.ipynb
```

Run the two baseline chat requests, the combined request, and the clarification case. Use the same probe with a new name to capture retrieval timeout with successful drift and drift failure with successful retrieval in an isolated failure check. Verify the selected route, actual specialist calls, result provenance, and text the analyst sees. Use bounded test dependencies for those failures. Direct HTTP proves API behavior. Direct MCP proves the wire contract. A real specialist calling MCP proves agent interaction. Record separately whether inference used a fixture or a real model.

```powershell
$prompts = [ordered]@{
    knowledge = $knowledge.query
    drift = 'Did order frequency change between April 11 and April 30, 2026, and what context can you show for CUS-BDG-00000004?'
    combined = 'Explain what counts, then check April 11–30, 2026.'
    clarification = 'Did order frequency change recently?'
}
foreach ($entry in $prompts.GetEnumerator()) {
    Save-L04Probe "chat-$($entry.Key)" "$chat/v1/chat" @{
        session_id = [guid]::NewGuid().ToString()
        message = $entry.Value
    }
}
```

### 5. Preserve originals and capture native proof

Keep the original request and response bytes, statuses, probe logs, tool listings and calls, trace or agent task history, activation readbacks, and executed notebooks in the run directory. Record UTC run time, revision and dirty runtime file hashes, service and model identities, applied configuration, active manifest and index, and expected and observed results in the L04 evidence index. Use the [evidence guide](../evidence-guide.md) for the index and native captures.

| Rows | Native view and fields to verify | Files under `$proof/shots` |
| --- | --- | --- |
| E10–E11 | In Windows Terminal, show the saved status and response from the known customer and chunk calls, the cutoff, the manifest and citation hash, and 200 or 503 readiness as appropriate. Show the native focused pytest output for async overlap and validation. Keep the full bodies and test log. | `01-feast-api.png`, `02-api-validation-async.png` |
| E16–E17 | In Windows Terminal, open `drift-worked.json` and `drift-gap.json` with their status files. Show 20 and 11 comparison days, April 30, PSI 0.120527 rounded, warning, 11,966 customers, and the cutoff. Open the unpublished or timeout response and its status in a separate frame. | `03-drift-worked-and-gap.png`, `04-drift-unavailable.png` |
| E22 | Open the executed `drift_agent_mcp.ipynb` in Jupyter. Show the analyst request, specialist and MCP call or trace ID, original population result, and Feast customer snapshot. Use two frames if the evidence spans cells. | `05-drift-notebook.png` |
| E23 | Open the executed `retrieval_agent_mcp.ipynb` in Jupyter. Show the analyst request, specialist and MCP call or trace ID, active index, and cited passage with document version and hash. | `06-retrieval-notebook.png` |
| G03 shared proof | Open the authenticated deployed chat URL recorded in the accepted release. Submit both analyst prompts in fresh sessions and use the correlated agent and MCP records from the same run. Show the cited definition and runbook, the drift result and customer context, and the corresponding agent/tool evidence. | `07-deployed-chat-knowledge.png`, `08-deployed-chat-drift.png`, `09-deployed-chat-trace.png` in the G03 run |

For manual capture, run the same authorized commands or open their saved originals. In Windows Terminal use `Get-Content -LiteralPath "$proof/drift-worked.status.txt","$proof/drift-worked.json"` for the worked case and the corresponding files for other cases. In Jupyter open the copy under `$proof/notebooks` and scroll to the named output cells. Use Win+Shift+S, save to the exact filename, and reopen at normal size to check readability. Keep the companion native view when one shot cannot establish the full claim. Store no credential values in the originals or images. If the underlying check failed, record its failure and leave the affected claim pending.

### Handoff and acceptance

- **L05** receives the route examples, stable data assertions, malformed inputs, missing and partial cases, and async checks. Use fixed response facts and citation bindings for deterministic assertions. Pass the separate agent and model experiment variants with their actual destinations.
- **L06** receives the chat and A2A interfaces, the two MCP schemas and private URLs, the real agent bindings, dependency readiness, and activation prerequisites. Wire the selected manifest and health artifact identity, PostgreSQL and pgvector, Feast and Valkey, the pinned BGE files, gateway credentials, model endpoint, and trace correlation. Supply the working Section 03 activation factory and a compatible local agent runtime for the rehearsals. Keep credentials out of the run manifest.
- **G03** repeats both notebooks and both journeys on the accepted release through the deployed chat UI. Use actual sandbox, registry, replica, and trace evidence for the shared rubric headings. Keep E10–E11, E16–E17, and E22–E23 tied to the original artifacts, with any missing evidence and its effect on the eight points stated explicitly.

L04 acceptance needs the verified API results and probes, both actual MCP contracts, coordinator routing and partial results, and the two executed notebook outputs with traceable agent interactions. If the necessary local runtime or an activation is still unavailable, identify the affected proof and its concrete dependency in the roadmap. The roadmap remains the only topic status record. Begin execution only after an explicit request.

