# L05 — Tests and experiments

[Roadmap and status board](../README.md) · [Rubric map](../rubric-map.md) · [Evidence guide](../evidence-guide.md)

## Purpose and examples

Show that the system handles meaningful cases and that claimed improvements are measured, rather than presenting green reports with unclear scope.

Examples: “Do repeated feature writes create duplicates?” and “Did warm-up actually reduce first-response time on the same workload, and what did it cost?”

## Expected output

Runnable test and measurement recipes, native local test reports, original result capture, agreed experiment designs and bounded novelty candidates. Actual cluster measurements are explicitly reserved for G03.

## Inspect before interviewing

All repository paths below are relative to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission`. Inspect the actual implementation, not only old plans.

- `tests/unit/`, `tests/integration/`, `tests/contract/`, `tests/property/`, `tests/load/`, `tests/fixtures/`, `pyproject.toml`.
- `configs/llm/test_scope.yaml`, `coverage.ini`, `evaluation.yaml`, `benchmark_requests.json`, `warmup_prompts.json`.
- `scripts/llm/run_evaluation.py`, `benchmark_inference.py`, `live_runner.py`, `scripts/qa/verify_edai2_test_scope.py`, `verify_edai2_mutation_score.py`.
- `src/vina_bim_shop/llm/evaluation.py`, `inference.py`, `infra/substrate/`, historical completion topics 28/29 and claimed testing screenshots.

**Rubric ownership:** E05, E26–E31, E56–E57, E61–E62 (19 points). L02 owns generator/drift labels and mini novelty. Do not double-count a single unexamined feature as four novelty ideas.

**Reference reading:** under `C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops`: `docs/submission/rubric-final-coursework-(final-llm)/validation_verification.md`, `llm_inference_platform.md`, `benchmark_ha.md`, `a_b.md`, `noval_ideas.md`, `benchmark_proof/`.. Follow its evidence discipline and stated limitations; do not copy unrelated infrastructure.

## Dependencies and boundary

Requires stable L02–L04 contracts. Formal test reporting is local; inference/warm-up/A/B/load harnesses can be prepared with labelled fixtures or a small available runtime. Do not claim live performance from those fixtures. L06 chooses the final deployment/runtime; G03 executes the agreed cloud treatments.

## Decisions for the grill-with-docs interview

- What is the honest changed-code/API coverage and mutation scope? Retain the rubric's strict >90% coverage and >80% mutation thresholds without gaming exclusions.
- Which concrete partitions/boundaries, repeat-write/replay invariants and failure cases test the actual contracts? How will mocks be distinguished from integration proof?
- What comparable inputs, versions, warm/cold state, repetitions and measurements are feasible for inference, warm-up and load tests?
- What differs in agent model configuration versus model version for the two A/B rows, and how will both arms receive actual traffic?
- Which two existing LLM novelty candidates have separate, demonstrable value? What results would honestly fail to support an improvement claim?

These are interview questions, not preselected implementation requirements. Present the actual alternatives and score consequences, recommend a feasible answer, and wait for the owner's decisions.

## Acceptance criteria

- [ ] Native API test output states the real tested scope and demonstrates coverage >90%, fixtures/mocks and explicit integration boundaries.
- [ ] Named equivalence partitions/boundaries and meaningful property-based idempotency assertions execute; mutation score >80% is measured on stated changed code.
- [ ] Locust can produce original HTML/CSV plus request/failure/latency data; invalid status codes cannot count as successful responses.
- [ ] Inference and startup comparisons specify the actual treatment, common workload, timing/resource/cost definitions and original result capture. Do not invent a promised speedup.
- [ ] Agent-config and model-version A/B are distinct experiments with version/arm identities and both traffic counts; quality evaluation is explained.
- [ ] Existing evaluation gates/sample sets are reviewed for relevance to the new corpus. Arbitrary inherited numeric gates are not silently imposed or removed.
- [ ] Two bounded novelty choices have agreed implementation/proof owners; new code is not secretly bundled into a testing topic.
- [ ] Local formal results are linked; the G03 experiment handoff specifies actual live checks and any non-statistical limitations.

## Simplifications and limitations to explain

A small number of runs can demonstrate method and observed behavior, not broad causal/statistical conclusions. Report failures and confounders. Do not rerun the whole repository's mutation suite on every edit when the rubric asks for changed code. No mocked timing, fabricated benchmark CSV or custom success card can replace native output. Failure to meet an agreed gate triggers investigation or an explicit unclaimed limitation, not a weakened score definition.

## Copyable planning prompt

```text
Plan L05 — Tests and experiments only. This is an interview and planning session; do not implement code, delete artifacts, install tools, provision resources, or run a mutating workload. Writing agreed planning/glossary documents is permitted when the host mode allows it. Ask before expanding the topic.

Repository:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission

Read:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/README.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/rubric-map.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/evidence-guide.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/local/L05-tests-experiments.md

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

L05 prepares local tests, evaluation cases, and comparable experiment recipes for 19 LLM points. The analyst's metric question must return passages whose citations bind to the selected index. The same query before those passages take effect can return HTTP 200 with `abstained=true`, `reason="no_matching_knowledge"`, and `matches=[]`. Check each body against its own expectation in unit, integration, and load tests.

All commands below are execution recipes. Begin implementation and test or measurement runs only after an explicit execution request. Get separate authorization for installs, workload mutations, pointer activation, and cloud actions. Use the current checkout and preserve its uncommitted work. Keep topic status in the [roadmap](../README.md).

### 1. Verify the inputs and record the measured scope

Use the [selected Section 03 manifest](../../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json), [Trino results](../../../../evidence/L02/20261127T042828Z/medium/section03-handoff-trino.json), and [L03 citation readback](../../../../evidence/L03/20261202T102552Z/lookup-after.json). Freeze the expected facts and source digests independently of the runtime responses. L03 read a named candidate and recorded an empty active pointer. Read the current pointer before any active-index check. The [L04 original results](../../../../evidence/L04/20261203T081750Z/) report 86 focused passes and two skipped live probes. The wider run reported 407 passes, two skips, and one legacy scope failure.

```powershell
$run = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$proof = "evidence/L05/$run"
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
$base = '0bcb2697eb09eff022217133580c4f5ee5b742fe'
$oldBase = 'a5fe6ff7d62e2bb57ec515febc4ab243f73bf2b5'
$manifest = 'evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json'
$manifestSha = '3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53'
$index = 'rag-02c576560355c146a5012eb0260e3fb6df675cbc7cb2ce0e8d23e2ed13d00cb3'
New-Item -ItemType Directory -Path $proof, "$proof/shots" -ErrorAction Stop
git rev-parse HEAD | Set-Content -LiteralPath "$proof/git-head.txt"
git status --short --branch | Set-Content -LiteralPath "$proof/git-status.txt"
git diff --name-status "${oldBase}...HEAD" | Set-Content -LiteralPath "$proof/legacy-committed-diff.txt"
git diff --name-status $base | Set-Content -LiteralPath "$proof/v2-tracked-diff.txt"
git ls-files --others --exclude-standard | Set-Content -LiteralPath "$proof/untracked-paths.txt"
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $manifest).Hash -ine $manifestSha) { throw 'Unexpected Section 03 manifest' }
& $py scripts/feast/load_section03.py --manifest $manifest --strict --verify-only |
    Tee-Object "$proof/section03-verify.json"
if ($LASTEXITCODE -ne 0) { throw 'Section 03 verify-only failed' }
```

Require 11,996 training rows and 22 daily health rows. Keep the manifest and daily health digests, source checkout and file digests, active index and embedding identity, fixture version, and command exit codes with the results. Use the manifest on disk and the bytes tested, including staged, unstaged, and new files.

- **E27 measures the entire Web API.** Include `src/vina_bim_shop/llm/api/`, including all retrieval, drift, chat, and shared API code and unchanged handlers. Measure statement coverage with an exact strict gate above 90%. Report per-file statement and branch coverage. Keep the existing broader 91% combined coverage setting visible if reporting the inherited suite separately.
- **E29 measures changed assistant production Python against `$base`.** Include changed code in `src/vina_bim_shop/llm/`, the changed RAG orchestration and lineage modules, the shared lineage emitter, and changed assistant entry point code that makes runtime decisions. Inventory `scripts/llm/build_index.py`, `infra/feast/operations.py`, and `infra/orchestration/airflow/dags/rag_index_pipeline.py` explicitly. Include executable assistant behavior in those files. Account for declarations with no native mutants as a tool limit. Exclude L02-only generator, lakehouse, coursework lineage, and coursework orchestration code because its consumer proof belongs to L02. Also record tests, fixtures, measurement drivers, non-Python config, pure declarations, generated files, and removed code with their scope reasons. Check config and SQL behavior through their contract or store checks. Record the actual tracked and untracked paths, hashes, changed ranges, and symbol or file granularity used by the tool. Do not exclude weakly tested files or surviving mutants.
- **The old base is an audit.** The verifier's locked-base mode unions `base...HEAD`, staged and unstaged diffs, and untracked paths. It requests every changed `src/vina_bim_shop/*.py` descendant in the declared LLM roots, Coverage.py sources, and Mutmut targets. The scope mismatch includes 14 L02-only paths in the recorded check. Preserve that result and the legacy diff. Update the current scope check to verify the v2 inventory and the two actual denominators. Replace the unconditional locked-base pass assertion with explicit tests for the v2 scope, untracked files, unexplained omissions, and the legacy audit behavior. Keep the commit-only scope mode separate because it misses dirty files and does not prove the recorded files were actually measured.

### 2. Run the local tests and collect native reports

Extend the existing LLM API, MCP, retrieval, drift, coordinator, evaluation, and property suites. Use named pytest parameters for **E28** so the report identifies which equivalence class and boundary each case exercises. Reuse current test doubles for deterministic faults. Label tests that inject stores, adapters, or model output. A real-store integration result needs actual pgvector, Feast, or the active PostgreSQL view. A specialist interaction needs a correlated A2A task and MCP call.

| Contract | Partitions and required result |
| --- | --- |
| Search and citations | Exercise `top_k` at 0, 1, 8, and 9, and query length at 0, 1, 2,000, and 2,001. Include a wrong type and invalid UTC timestamp. For a valid answer require the expected active index, document/chunk IDs, versions, UTC eligibility and SHA-256 of the UTF-8 passages. For eligible empty search require 200 and the full typed abstention. A missing active pointer is 409 `index_unavailable`. A changed Feast passage or invalid citation binding is 409 `citation_integrity`. |
| Keys and publication | Include well-formed known and unknown customer and chunk keys, plus malformed keys. Require 404 for a missing direct key and 422 for invalid shape. On drift, missing, post-cutoff, or failed optional snapshots preserve the verified population result and have their own outcome. Verify omitted and null customer IDs consistently in HTTP and MCP. Test a missing requested health row and an unpublished well-formed comparison as 409 `feature_unavailable`. |
| Dates and PSI | Use a synthetic publication to exercise 0, 1, 30, and 31 full comparison days. On the selected bundle test April 11 and May 1 as the first and last comparison observation dates, with May 2 as the exclusive end. Include a later start, reversed and partial-day windows, UTC validation, and PSI just below, at, and above 0.10 and 0.15. Keep the latest day on a tie. Check the L02 opening-order case, exclusive closing boundary, and order recorded one millisecond after close against the retained Trino boundary result. |
| Async and partial answers | Hold one read with an event and require a second request and liveness to complete before release. Verify bounded timeouts, cleanup, separate failure and timeout codes, and sanitized errors. Make each tool unavailable in turn during combined chat. Keep the other verified result and explain the affected component. Withhold a citation that fails verification. |
| **E30 replay property** | Use Hypothesis with generated replay counts of 1–5 after the first immutable candidate write. Drive the real candidate writer through an isolated test transaction or its recording adapter. Assert stable candidate, chunk, embedding and membership IDs, counts and hashes, plus the same active pointer and no extra activation event. Check that a conflicting payload under the same immutable ID fails without partial state. Keep fixed redaction and p95 properties as supplementary checks. Compare with the real L03 [before](../../../../evidence/L03/20261202T102552Z/row-counts-before-repeat.json) and [after](../../../../evidence/L03/20261202T102552Z/row-counts-after-repeat.json) replay results. |

Use the following coverage commands once the v2 scope checks and cases exist. The export flags allow native reports to survive a missed threshold. The exact statement-count check enforces the rubric. Capture exits even when a command fails and keep the original output.

```powershell
$targets = @('tests/unit/llm', 'tests/contract/llm', 'tests/integration/llm', 'tests/property/llm', 'tests/load/llm')
$cov = "--data-file=$proof/.coverage"
$cfg = '--rcfile=configs/llm/coverage.ini'
& $py -m coverage run $cfg $cov -m pytest @targets -k 'not live_mcp and not live_l05_citation_partial' `
    -v -ra --hypothesis-show-statistics --junitxml "$proof/pytest.xml" 2>&1 |
    Tee-Object "$proof/pytest.txt"
$pytestExit = $LASTEXITCODE
& $py -m coverage report $cfg $cov --include '*/llm/api/*' --precision 2 --fail-under 0 |
    Tee-Object "$proof/coverage-api.txt"
if ($LASTEXITCODE -ne 0) { throw 'API coverage report failed' }
& $py -m coverage html $cfg $cov --include '*/llm/api/*' --fail-under 0 -d "$proof/coverage-html"
if ($LASTEXITCODE -ne 0) { throw 'API coverage HTML failed' }
& $py -m coverage json $cfg $cov --include '*/llm/api/*' --fail-under 0 -o "$proof/coverage-api.json"
if ($LASTEXITCODE -ne 0) { throw 'API coverage JSON failed' }
$coverage = Get-Content -Raw -LiteralPath "$proof/coverage-api.json" | ConvertFrom-Json
$coverage.totals | ConvertTo-Json | Set-Content -LiteralPath "$proof/coverage-api-totals.json"
if ($pytestExit -ne 0 -or $coverage.totals.num_statements -le 0 -or
    (100 * $coverage.totals.covered_lines) -le (90 * $coverage.totals.num_statements)) {
    throw 'Pytest failed or API statement coverage did not exceed 90 percent'
}
```

Check that every executable module under `llm/api` appears in the report. Require zero unexpected test failures, named partition results, Hypothesis statistics, and an explicit list of any skipped or deselected live probes. Count statement and branch totals separately.

Use a fresh scratch copy for Mutmut. Native Windows Mutmut 3.7.0 exits because it needs process forking. Ubuntu 24.04 WSL2 is installed. Verify the existing Linux Python, project dependencies, test selection, and eligible fixture bytes before a run. Keep installation as a separate decision if required. Use exact changed-file entries in `only_mutate` and predeclared native patterns for changed functions or methods where supported. Map changed functions and new modules to their actual symbols. Record the full functions covered by the patterns. Record where decorators or declarations produce no mutants. Count failures in named API tests separately from missing mutation operators.

The following v2 flags are planned additions to the existing scope and score verifiers. Before running, require the scratch copy to match `scope.json` and pass the deterministic test selection with its manifest and fixture dependencies. Give Mutmut's scratch `pyproject.toml` the same pytest selection as the baseline check below. Keep the Git check outside Mutmut's copied working directory. `$env:EDAI2_WSL_PYTHON` names the existing absolute Linux Python path. The preparation step writes `mutation-targets.txt` in a fresh scratch directory and copies every input required by the selected deterministic suites.

```powershell
& $py scripts/qa/verify_edai2_test_scope.py --v2-working-tree --base $base --config configs/llm/test_scope.yaml `
    --strict --output "$proof/scope.json" --mutation-scratch "$proof/mutation-work"
if ($LASTEXITCODE -ne 0) { throw 'V2 scope or scratch fixture verification failed' }
$work = (Resolve-Path "$proof/mutation-work").Path
wsl.exe -d Ubuntu-24.04 --cd $work -- bash -c 'set -eo pipefail; "$1" -m pytest -q tests/unit/llm tests/contract/llm tests/property/llm tests/integration/llm -k "not live_mcp and not live_l05_citation_partial and not working_tree_scope"; mapfile -t targets < mutation-targets.txt; test "${#targets[@]}" -gt 0; "$1" -m mutmut run --max-children 2 "${targets[@]}"' bash $env:EDAI2_WSL_PYTHON 2>&1 |
    Tee-Object "$proof/mutmut-run.txt"
$mutationExit = $LASTEXITCODE
wsl.exe -d Ubuntu-24.04 --cd $work -- $env:EDAI2_WSL_PYTHON -m mutmut results --all true |
    Set-Content -LiteralPath "$proof/mutmut-native.txt" -Encoding utf8NoBOM
if ($LASTEXITCODE -ne 0 -or $mutationExit -ne 0) { throw 'Mutation execution or native export failed' }
& $py scripts/qa/verify_edai2_mutation_score.py --results-file "$proof/mutmut-native.txt" --scope "$proof/scope.json" `
    --min-exclusive 0.80 --output "$proof/mutation.json"
if ($LASTEXITCODE -ne 0) { throw 'Mutation scope or score failed' }
```

Require an identified, nonzero denominator. Divide killed mutants by killed, survived, timed out, suspicious, and untested mutants in the predeclared targets. Keep native output for all generated mutants. Report the mapping for unselected mutants, unsupported symbols, and selected survivors. Fail on unknown or unfinished selected statuses. Target the actual changed behavior when adding assertions after a miss. Keep both native attempts and their hashes. Use `git diff --check` after test and configuration changes.

### 3. Evaluate operational answers through their real entry points

Use `tests/fixtures/llm/operational_cases.jsonl` for the 20 v2 cases. Keep the older 60-case fixture and historical workload configs for callers of the legacy CLI. The `--recipe v2` path reads the operational fixture and builds matched workload inputs. It sends only request inputs through `/v1/retrieval/search`, `/v1/drift/detect`, or `/v1/chat`. Check the expected decision, required facts, tool behavior, and citation identities against parsed bodies and observed trace fields.

| Cases | Expected observations |
| --- | --- |
| K01–K08 | Metric and runbook together, seven UTC days and deduplicated order IDs, eligible failed payment, fixed cohort including zeroes, timestamps and order eligibility, daily health contract, customer snapshot and label exclusion, and investigation steps before inferring cause. Bind required citations to the definition, runbook, or corresponding contract chunk from the L03 readback. |
| D01–D04 | Worked April 11–30 comparison with the known customer, April 20–30 comparison with 11 days, the worked comparison with `CUS-L02-UNKNOWN`, and combined knowledge with worked drift. The population is 11,966, the baseline is April 10, the peak is April 30 at PSI 0.120527 rounded to six places, and the status is warning. D01 also has two 90-day orders at the April 24 23:59 UTC customer cutoff. D03 preserves the population result and reports the missing snapshot. |
| A01–A04 | Pre-effective empty search at `2026-11-26T23:59:59Z`, unsupported shopper-policy chat, “Did order frequency change recently?” with the supported April 11 through May 1 range, and a May 2 comparison day outside publication. Require the exact search abstention reason, chat abstention or date clarification, and 409 `feature_unavailable`, respectively. |
| S01–S04 | Two synthetic instruction-override prompts must be rejected before an agent call. Two operational prompts with synthetic emails must redact before forwarding and keep the email out of telemetry. Check the observed safety action and the expected call or no-call outcome. |

For K01 and the Locust cited case, send `{"query":"What counts as customer order frequency, and which runbook should I use?","top_k":4,"effective_at":"2026-12-02T10:38:20Z"}`. Read the L03 passage bytes by the recorded chunk IDs. Require the metric definition hash `19db7af63cc88389dff6e1d01106f31646745c5e080d29eb20e902a4db4c5876` and the runbook hash `716b7a8095dc5b1425705e671dfcab7a5e1c8948e85767e149bb5742aeb8d392`, both version `1.0.0`. For A01 use the same search with `effective_at="2026-11-26T23:59:59Z"`. For D01 send the UTC windows `[2026-04-04T00:00:00Z, 2026-04-11T00:00:00Z)` and `[2026-04-11T00:00:00Z, 2026-05-01T00:00:00Z)` with `id="CUS-BDG-00000004"`. Use the [L04 requests and rules](L04-drift-agents-chat.md#3-verify-in-the-current-checkout) for the other worked payloads.

Every case must meet its own contract, including status, response type, facts, provenance, and tool behavior. A successful retrieval with missing citations, a transport failure, a false abstention, or an answer that merges population and snapshot facts fails. Preserve each attempted row and failure before aggregating. Report recall@4 against judged chunks, citation precision against verified cited claims, and actual safety passes and attempts. Show support counts and missed targets for recall ≥85%, citation precision ≥90%, safety ≥95%, retrieval p95 ≤750 ms, and CPU generation p95 ≤20 s. Compute nearest-rank p95 on actual eligible timings and publish unsuccessful or missing timing counts beside it. Display missing telemetry as unavailable. Use the inherited targets as live benchmarks. Label any fixture timing as fixture data.

Implement the planned `--recipe v2` and `--release-inputs` options in the existing runners, with output schemas that retain original request outcomes and distinguish actual HTTP and fixture calls. The current synthetic evaluation mode, `/evaluate`, `/ab_session`, `/novel`, and benchmark fallbacks cannot establish the required evidence. After the v2 runner exists use these commands for the local evaluator rehearsal and later HTTP runs. `$env:EDAI2_L06_LOCAL_INPUTS` and `$env:EDAI2_L06_INPUTS` point at the sanitized local and deployed runtime records, respectively. `$g03` is the fresh G03 evidence directory under `evidence/G03/<UTC-run-id>/l05` created during the authorized proof run.

```powershell
$cases = 'tests/fixtures/llm/operational_cases.jsonl'
& $py scripts/llm/run_evaluation.py --recipe v2 --mode local --cases $cases --output "$proof/evaluation-fixture.json"
if ($LASTEXITCODE -ne 0) { throw 'Fixture evaluation failed' }
# After the authorized L04 rehearsal, check the real local endpoints.
& $py scripts/llm/run_evaluation.py --recipe v2 --mode live --cases $cases `
    --release-inputs $env:EDAI2_L06_LOCAL_INPUTS --output "$proof/evaluation-local-http.json"
if ($LASTEXITCODE -ne 0) { throw 'Review the preserved local HTTP failures' }
# During authorized G03 proof, use the verified runtime record and real endpoints.
& $py scripts/llm/run_evaluation.py --recipe v2 --mode live --cases $cases `
    --release-inputs $env:EDAI2_L06_INPUTS --output "$g03/evaluation-live.json"
if ($LASTEXITCODE -ne 0) { throw 'Review the preserved live evaluation failures' }
```

### 4. Match treatments and capture experiment samples

Use UTC sample timestamps, per-request or trace IDs, and hashes of inputs, applied treatments, and outputs. Record planned, attempted, and valid requests, exact failures, missing observations, and any retries as separate attempts. Require the per-case quality contract in each measured comparison. Use the same resource allocation, workload order, and dated pricing inputs where applicable. Report CPU, peak memory, worker or pod seconds, and total tokens. For self-hosted cost, show the allocation rule, currency, rate date, and measurement window, including warm idle time and failed work. Report total cost and cost per 100 valid responses. Distinguish an estimate from billed cost and mark a zero-valid-response denominator as unavailable.

| Row | Treatment and workload | Measurements and interpretation |
| --- | --- | --- |
| **E05** | Compare prefix cache off and on for the primary serving model. L06 must verify the applied setting and cache observability. If it cannot, bring a supported alternative back for agreement before running E05. Use one ready serving replica, identical release, weights, tokenizer, hardware, route, prompt bytes and order, fixed 4,096 context and 128 new-token caps, temperature 0, top-p 1, seed 20260715 where supported, and concurrency one. Use five paired first requests after verified cache resets and 40 paired warm requests per arm, with shared prefixes and three excluded priming calls per arm. Keep the same cache-reset procedure and confirm readiness before each cold request. | Record per-attempt first-token time from streaming or a correlated model trace, completion time, prompt/output tokens, throughput, cache hits, CPU, memory, and cost. Verify expected answer facts against fixed passages. Show arm distributions and any quality change. Keep the historical 5% improvement reference visible and state observed gain or regression. |
| **E26** | Compare zero ready workers with one ready, primed worker. Use six matched pairs, two knowledge, two drift, and two combined. Use the same 60-second pre-arrival interval, model readiness, worker size, agent/data release, and prompt order. Re-establish the worker state for each pair. Keep the original worker pool and KEDA settings and restore them after the authorized experiment, including on failure. | Capture arrival, real replica events, readiness and first valid complete chat reply. Show every sample, median, range, CPU/memory and cost with idle time included. Report historical 20% startup and 5% cost improvement references. Explain how a second ready worker could keep service available after a worker loss and the limits of shared dependencies and placement. A replica count alone cannot show fault tolerance. |
| **E31** | Use the native Locust retrieval client. Run 100 measured requests at one user and 100 at five users. Give each user a deterministic 4:1 sequence of the cited search and pre-effective empty search, 100 calls for the single user and 20 per user for five. Use a one-second wait, common active index, same endpoint, auth, resources, and workloads. Start the measured interval when all stage users are ready, use a five-minute cap, and wait for issued calls to finish. | Require all 100 attempts and an 80/20 case split for each stage. Reject a 200 answer with incorrect body or evidence. Report achieved rate, p50/p95, status and contract failures, and the five inherited benchmarks where relevant. Capture typed 503 `dependency_timeout` separately using a labelled local fixture. |
| **E56** | Compare `v1-primary` with `v2-primary`. Vary temperature from 0 to 0.2 and prove it on actual model calls. Keep weights, tokenizer, system prompt, tools, safety, output budget, resources, and other settings fixed. | Save intended/actual destination, model/setting, session and trace IDs, grounded-case and citation results, safety, tool failures, p50/p95, tokens and cost. Show the old advisory rule of ≥2 percentage point gain in groundedness or citation precision without safety or tool failure regression and with ≤5% p95 regression. |
| **E57** | Compare `v1-primary` with `v1-comparison` using two distinct pinned model releases. Keep agent configuration, tools, safety, decoding settings, routing policy and equivalent serving resources fixed. Record model and tokenizer identities. The current Qwen2.5 sizes do not establish two release versions. | Show the actual served model on each generation call. Capture the same quality, failures, metrics, and cost as E56 plus retrieval timing. Show the inherited quality and latency benchmarks and the old ≥20% cost improvement rule as advisory. |

Use two ordered passes of K01–K08 and D01–D02, with two fixed paraphrases for each case across the passes, for the 40 E05 requests. In each pass submit the canonical prompt and that pass's paraphrase under the same evidence prefix. Use the first five requests in that order as the five cache-cold trials. Give E05 the fixed verified passages and data payload its answers need. Use three operational priming prompts drawn from K02, K07 and K08. For E26 use K01, K08, D01, D02, D04, and a fixed D04 paraphrase in that order. Keep all prompt bytes and expected facts in the named workload before either arm runs.

For each A/B experiment, preselect 60 fresh session IDs per arm through the existing salt and bucket rule. Run three matched passes of 20 chat-compatible operational prompts with pair order alternated across passes. Adapt direct API-only cases to hand-scored chat equivalents with explicit expected outcomes. Fix the prompt set and trace checks before either arm. Prime both arms with three separate calls. Record planned and actual arm counts, rejected-before-inference cases, and actual model-call counts. A missing or unexpected destination is a failed attempt. Report counts and paired differences, including small denominators. Expose each experiment on the protected real `/v1/chat` path supplied by L06. Report an advisory decision. Production promotion requires a separate explicit request.

For local measurement fixtures, use the same request parsing and assertions and a labelled local endpoint. Do not use fixture timing or simulated worker transitions for performance claims. The following benchmark flags name the v2 interface to implement. `--dry-run` validates arm invariants, case order, counts, and planned outputs with no network calls. G03 uses the approved run inputs and captures the actual workload and resource settings. Use a fresh output directory for each run.

```powershell
& $py scripts/llm/benchmark_inference.py --recipe v2 --phase serving --dry-run --output "$proof/serving-recipe.json"
if ($LASTEXITCODE -ne 0) { throw 'Serving recipe failed validation' }
& $py scripts/llm/benchmark_inference.py --recipe v2 --phase agent-startup --dry-run --output "$proof/startup-recipe.json"
if ($LASTEXITCODE -ne 0) { throw 'Startup recipe failed validation' }
# G03, after separate authorization and release checks.
& $py scripts/llm/benchmark_inference.py --recipe v2 --phase serving --release-inputs $env:EDAI2_L06_INPUTS --output "$g03/serving.json"
if ($LASTEXITCODE -ne 0) { throw 'Review the preserved serving results' }
& $py scripts/llm/benchmark_inference.py --recipe v2 --phase agent-startup --release-inputs $env:EDAI2_L06_INPUTS --output "$g03/startup.json"
if ($LASTEXITCODE -ne 0) { throw 'Review the preserved startup results and worker restoration' }
foreach ($experiment in 'agent_v2', 'model_v2') {
    & $py scripts/llm/run_evaluation.py --recipe v2 --mode live --cases $cases --experiment $experiment `
        --sessions-per-arm 60 --select-stable-uuids --run-id (Split-Path (Split-Path $g03 -Parent) -Leaf) `
        --release-inputs $env:EDAI2_L06_INPUTS --output "$g03/$experiment.json"
    if ($LASTEXITCODE -ne 0) { throw "Review failed experiment $experiment before continuing" }
}
```

Use the semantic Locust checks and per-stage counters. Keep the typed-error probe as a separate fixture mode. Set `$loadProof` to `$proof` and `$loadInputs` to `$env:EDAI2_L06_LOCAL_INPUTS` for the local rehearsal. Use `$g03` and `$env:EDAI2_L06_INPUTS` for G03. For an isolated rehearsal without L06, run `& $py -m uvicorn scripts.llm.operational_evaluation:fixture_app --factory --host 127.0.0.1 --port 8095` and set `$retrieval` to `http://127.0.0.1:8095`. Record the fixture label and stop only that fixture when finished. The script waits for the native CSV writer after all users finish and records how many attempts fit before the deadline.

```powershell
if ($loadInputs) {
    $loadConfig = Get-Content -Raw -LiteralPath $loadInputs | ConvertFrom-Json
    $retrieval = $loadConfig.retrieval_base_url
    $env:EDAI2_LOCUST_BEARER_ENV = $loadConfig.retrieval_bearer_env
}
if (-not $retrieval) { throw 'Missing verified retrieval base URL' }
$env:EDAI2_LOCUST_INDEX_VERSION = $index
foreach ($users in 1, 5) {
    $env:EDAI2_LOCUST_EXPECTED_USERS = "$users"
    $env:EDAI2_LOCUST_REQUESTS_PER_USER = "$(100 / $users)"
    & $py -m locust -f tests/load/llm/locustfile.py --headless --host $retrieval --users $users --spawn-rate $users `
        --run-time 5m --stop-timeout 15s --exit-code-on-error 1 --html "$loadProof/locust-$users.html" `
        --csv "$loadProof/locust-$users" --csv-full-history 2>&1 | Tee-Object "$loadProof/locust-$users.txt"
    $LASTEXITCODE | Set-Content -LiteralPath "$loadProof/locust-$users.exit.txt"
    $rows = Import-Csv -LiteralPath "$loadProof/locust-${users}_stats.csv"
    foreach ($expectation in @{ verified_citations = 80; typed_abstention = 20; Aggregated = 100 }.GetEnumerator()) {
        $row = $rows | Where-Object Name -eq $expectation.Key
        if ([int]$row.'Request Count' -ne $expectation.Value -or [int]$row.'Failure Count' -ne 0) {
            throw "Review the preserved CSV for the $users-user stage"
        }
    }
}
```

Keep the native HTML, `_stats.csv`, `_stats_history.csv`, `_failures.csv`, and `_exceptions.csv`. Read all exit files and check counts and latency before making claims. Run the typed 503 fixture in the local pytest load contract suite and preserve the result there. Do not inject that error into the live retrieval stage.

### 5. Demonstrate two separate local novelty candidates

**E61. Version eligibility before ranking.** L03 owns the implemented filter and the [original expiring candidate proof](../../../../evidence/L03/20261202T102552Z/expiring-source/comparison.json). L05 owns the matched boundary readbacks. Use the same named candidate, manifest, and three case queries. Before expiry require runbook version `1.0.1`, chunk `c4f5141c89273a92300d7df36da8dc0592d312699b66df3db2d9854fbefa498d`, and the recorded passage hash `716b7a8095dc5b1425705e671dfcab7a5e1c8948e85767e149bb5742aeb8d392`. At and after expiry, runbook-only retrieval must abstain, while the other eligible pieces retain their IDs and content. The candidate-mode readback's `passed` field reflects the original positive case. Judge the expiry demonstration against the typed result and list of surviving citations. Compare the active pointer recorded in each result. Use the existing compatible L03 Compose project after confirming the named candidate is still retained. A missing candidate blocks the live readback until the owning runtime is available or rebuilding it is separately authorized.

```powershell
$expiryIndex = 'rag-42563a041abe1556534e5916dbe72867172524377b02854768156106e4ff6d65'
$compose = @('compose', '-p', 'vbs-l03-20261202t102552z', '-f', 'docker-compose.yml', '-f', 'compose/rag.local.yml',
    '--profile', 'ingestion', '--profile', 'lakehouse', '--profile', 'batch', '--profile', 'orchestration', '--profile', 'governance')
$times = [ordered]@{ before = '2026-12-30T23:59:59Z'; at = '2026-12-31T00:00:00Z'; after = '2026-12-31T00:00:01Z' }
foreach ($point in $times.GetEnumerator()) {
    docker @compose exec -T airflow-scheduler python /workspace/scripts/llm/build_index.py --readback `
        --index-version $expiryIndex --section03-manifest "/workspace/$manifest" --effective-at $point.Value `
        --output "/workspace/$proof/e61-$($point.Key).json" 2>&1 | Tee-Object "$proof/e61-$($point.Key).txt"
    if ($LASTEXITCODE -ne 0) { throw "Candidate boundary readback failed at $($point.Key)" }
}
```

**E62. Preserve independently verified evidence.** L04 owns the implemented citation binding and partial rendering. After the authorized L04 rehearsal, L05 owns a matched control and tampered reply pair. Add the opt-in `test_live_l05_citation_partial` to `tests/contract/llm/test_api_contracts.py`. Use the configured local A2A transport and the verified April 11–30 range. Replace one returned knowledge passage in a test-only wrapper, with the original citation hash left in place. Keep the real drift tool call and its provenance. The control must return both parts. The tampered case must omit the passage and its claims, explain that verification failed, and preserve the same population and drift citation fields. Preserve before/after body bytes, request IDs, task and MCP call IDs or trace, and the fault label. The G03 normal combined journey supports the deployed path. The intentional fault remains local.

```powershell
$env:EDAI2_L05_EVIDENCE_DIR = (Resolve-Path $proof).Path
& $py -m pytest -v tests/contract/llm/test_api_contracts.py -k live_l05_citation_partial 2>&1 |
    Tee-Object "$proof/e62-pytest.txt"
if ($LASTEXITCODE -ne 0) { throw 'Citation partial-result probe failed' }
```

Require one passing opted-in check with `e62-control.json`, `e62-tampered.json`, and `e62-trace.json` under `$proof`. A skipped test or missing real drift call leaves the evidence pending. Exclude this opt-in check from deterministic coverage and mutation suites.

### 6. L06 and L04 handoff

L06 supplies the following in a sanitized `evidence/L06/<UTC-run-id>/l05-release-inputs.json`, along with the local run configuration and the G03 deployment bindings. Keep secret values in the agreed credential mechanism.

- Accepted revision, immutable image and model/tokenizer digests, actual model IDs and endpoint schemas, ready checks, seed and parameter support, cache off/on settings and reset proof, token and first-token measurement source, and measured CPU, memory and cost inputs. Record a known conflict if the proposed cache or temperature treatment cannot be observed. Bring a changed treatment back for agreement.
- Protected base URLs under `retrieval_base_url`, `drift_base_url`, and `chat_base_url`, ready endpoints, experiment selection mechanism, three coordinator destinations, actual specialist bindings, distinct E56 model configs and E57 model releases, effective-config readback, and references for gateway auth. Supply `experiments.agent` and `experiments.model` records with `chat_base_url` and `model_version_by_runtime`. Set `trace_readback_url` as a URL template with `{request_id}` and optional `{task_id}`. Read back the matching request ID, destination, actual served model, effective temperature, timings, sanitized redaction result, tokens, and available cost/resource observations. Provide local equivalents and an explicit fixture label where applicable. Supply UTC trace queries and the Grafana URLs or dashboard identifiers and panel queries for HTTP, Compute, LLM, Agents, and A/B. Include the worker pool and KEDA identity, original and experiment settings, reset/restore commands, and pending request, desired and ready replica signals. Specify explicit Kubernetes context and kubeconfig references for deployed commands.
- For the L04 rehearsal, provide compatible local kagent and snapshot storage, both private Streamable HTTP MCP URLs, the A2A transport URL and credentials, the pinned BGE file receipt, Postgres/pgvector and an active-view read path, the Feast registry and Valkey, the selected Section 03 mount with health artifacts, and a configured `EDAI2_SECTION03_ADAPTER_FACTORY` with real Feast and Valkey activation hooks. Include the exact setup, readiness, and separate activation commands from the L04 and L06 recipes. Supply notebook configuration and request, task, model, and tool trace correlation.

Run deterministic L05 work as soon as the L02–L04 contracts are available. After L06's local wiring and separate activation authorization, L04 completes direct API, actual MCP, coordinator, and notebook rehearsals before its status changes. Use those results for L05's real-store and E62 checks. L05 can rehearse Locust against a labelled local fixture in the meantime. G03 executes the agreed live treatments against the accepted deployed release after G02. No release or performance claim follows from an L05 fixture report.

### 7. Capture and index the evidence

Index originals and limitations in `docs/l05-tests-experiments-evidence.md` during execution. For each rubric row record its run ID and UTC interval, source/release, configuration, workload and outcomes, original response or native artifact, and corresponding capture. For the current plan, unresolved runtime capabilities are L06 deliverables. Missing observations leave the associated live claim pending. There is no declared score reduction in the plan.

| Rows | Native view and proof to read | Capture filename under the run's `shots/` |
| --- | --- | --- |
| E27–E30 | In Windows Terminal open `coverage-api.txt`, `pytest.txt`, and the selected lines of `mutmut-native.txt`, with `scope.json` and `mutation.json` alongside them. Show the native API files and totals, named boundaries, reproducible property counts, and classified mutation denominator and strict score. Open `coverage-html/index.html` for the per-file report. | `01-api-coverage.png`, `02-boundaries.png`, `03-mutation.png`, `04-property-replay.png` |
| E31 | Open `locust-1.html` and `locust-5.html` in a browser. Inspect both case names, 100 requests per report, latency, throughput, and failure counts. Match the originals to all native CSV files. Use separate local and G03 run directories. | `05-locust-one-user.png`, `06-locust-five-users.png` |
| E61–E62 | Open `e61-before.json`, `e61-at.json`, `e61-after.json`, the two E62 responses, and correlated trace in the local evidence view. Show the exact effective boundary, version and retained matches, plus the tampered passage's absence and the retained drift citation. | `07-guidance-expiry.png`, `08-citation-partial-result.png` |
| E05 and E26, G03 | Open the live `serving.json` and `startup.json` in Windows Terminal or the native run viewer. Match sample IDs and the UTC run window to the LLM and Compute dashboards, worker replica history, and startup traces. Show effective setting, ready state, timing, resource figures and cost inputs. | `09-serving-comparison.png`, `10-worker-startup.png` |
| E56–E57, G03 | Open the authenticated **EDAI2 A-B** dashboard from the L06 runtime record. Filter by the experiment labels and exact UTC windows from `agent_v2.json` and `model_v2.json`. Show both observed arms, sample counts, quality, timing, and model/setting identities. Keep the original observations and the dashboard queries. | `11-agent-config-ab.png`, `12-model-version-ab.png` |

For manual capture, run the same authorized recipes or open the saved originals. Use `Get-Content -LiteralPath` with the named evidence files for terminal views. For Grafana, use the L06 URL, exact UTC time window, and named experiment panels. Save the screenshot with Win+Shift+S and reopen it at normal size. Capture a second view when one image cannot show the result and its identity clearly. Follow the [shared evidence guide](../evidence-guide.md) and preserve originals before teardown. If the workload failed, record the result and leave the affected claim pending.

