# L06 — Release preparation

[Roadmap and status board](../README.md) · [Rubric map](../rubric-map.md) · [Evidence guide](../evidence-guide.md)

## Purpose and examples

Turn the agreed application into one reproducible deployable release so the later cloud window is spent running demonstrations rather than repairing packaging and operational policy.

Examples: “Which image and configuration will each agent actually run?” and “Can this pipeline test, build and deploy that exact revision without hand-editing a cluster?”

## Expected output

One chosen feasible inference/deployment baseline; reproducible images/charts/IaC/CI definitions; ordinary single-operator secret/auth workflow; real instrumentation and a precise G01–G03 handoff.

## Inspect before interviewing

All repository paths below are relative to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission`. Inspect the actual implementation, not only old plans.

- `infra/terraform/`, `infra/helm/`, `infra/kustomize/`, `infra/kind/`, `infra/kagent/`, `infra/agentgateway/`, `infra/agentregistry/`, `infra/substrate/`.
- `infra/security/`, `infra/ingress/`, `infra/observability/`, `containers/`, `ci/jenkins/`, `cloudbuild.yaml`, `cloudbuild-coordinator.yaml`.
- `configs/llm/models.yaml`, `routing.yaml`, `src/vina_bim_shop/llm/telemetry.py`, `observability.py`, `scripts/gke/`, `scripts/feast/`.
- Completion topics 22–27/30; locate Ansible roles or establish whether they are missing. Check stale project/registry/revision defaults, placeholder model digests, missing runtime probes, personal-study branches and Jenkins verification-only stages.

**Rubric ownership:** E03–E04, E06–E07, E12–E15, E18–E21, E24–E25, E35–E55, E58 (62 points). This is preparation ownership, not a claim that manifests earn runtime marks. E48 proof is G01; remaining deployed/live proof is G02/G03.

**Reference reading:** under `C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops`: `docs/submission/rubric-final-coursework-(final-llm)/llm_inference_platform.md`, `global_model_config.md`, `agent_registry.md`, `ci_cd.md`, `routing_gateway.md`, `security.md`, `iac.md`, `observability.md`.. Follow its evidence discipline and stated limitations; do not copy unrelated infrastructure.

## Dependencies and boundary

Requires L01 and stable L03–L05 interfaces/experiment requirements. Deployment preparation can overlap after contracts are agreed. Choose versions and compatibility during this interview; do not assume GPU access, a public-IP pattern, a particular secret product, or complete local stack capacity.

## Decisions for the grill-with-docs interview

- Which compatible inference runtime/model, agent framework and sandbox/substrate configuration meet the rubric with the least operational burden? Compare the reference's CPU-small-model approach without assuming acceptance of every substitution.
- What components actually need replication/HA, what scales via KEDA, and how will rolling-update/fallback work for MCP tools and agents? Explain worker-pool warm-up separately from scaling.
- How will the six pipelines each perform test + build + automatic deployment, including paired MCP/agent versions and offline/online stream-feature writers?
- Which minimal central secret system, normal credential storage, username/password/rate limit and HTTPS/domain approach works for one owner? No extra mailbox/encrypted-folder ceremony.
- What telemetry must be emitted at source for token/RTT/TTFT/safety/agent/tool metrics, API/host metrics, logs and traces? How are request/run identities correlated?
- What actual VM service justifies Ansible's role-based deployment row without inventing a large new subsystem? How will Terraform remain the single owner of persistent cloud resources?

These are interview questions, not preselected implementation requirements. Present the actual alternatives and score consequences, recommend a feasible answer, and wait for the owner's decisions.

## Acceptance criteria

- [x] One runtime/model/configuration path is documented with actual compatible versions and real artifact identities; no repeated-digit digests or stale cloud defaults remain in the agreed release configuration.
- [x] Required images build and local checks render/validate charts, routing, health/readiness, registry publication, sandbox and autoscale/rollback configuration. These checks are labelled preparation, not live runtime proof.
- [x] Six explicit CI/CD definitions cover RAG, retrieval MCP+agent, drift MCP+agent, coordinator, offline writer and online writer. Verification-only jobs are not the deployment path.
- [x] Terraform and actual Ansible role inventory are prepared and locally checked; cloud inputs/state/bootstrap instructions are explicit and credential-free in public docs.
- [x] The agreed single-operator secret/auth workflow removes competing study/production branches without relaxing unrelated data correctness. Configured local addresses do not force public ingress.
- [x] Instrumentation has meaningful local checks, including failure accounting; dashboards query emitted metrics and can distinguish no samples from zero values.
- [x] G01 receives exact cloud inputs/cost assumptions; G02 receives deploy/build/rollback steps; G03 receives route, workload, telemetry and proof recipes. Live outcomes remain pending there.

## Simplifications and limitations to explain

Keep working services unless a discussed replacement simplifies the project with an explicit score impact. Central secret management is required, but Vault Raft/KMS ceremonies are not independently demanded by E58. Keep authentication simple; a custom evidence login page is not a substitute for actual chat UI authentication. Templates passing locally do not establish autoscale, sandbox enforcement, HTTPS or CI/CD success. Model/GPU quotas and actual spending are verified in G01, not assumed here.

## Copyable planning prompt

```text
Plan L06 — Release preparation only. This is an interview and planning session; do not implement code, delete artifacts, install tools, provision resources, or run a mutating workload. Writing agreed planning/glossary documents is permitted when the host mode allows it. Ask before expanding the topic.

Repository:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission

Read:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/README.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/rubric-map.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/evidence-guide.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/local/L06-release-preparation.md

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

Agreed on 2026-12-25. Part A code (A1) is authorized and in progress. Each other step in [Separate authorizations](#separate-authorizations) needs its own explicit request.

### Context

L06 turns the agreed assistant into one reproducible release, so the paid cloud window is spent on demonstrations and not on repairs. It prepares 62 LLM points: E03–E04, E06–E07, E12–E15, E18–E21, E24–E25, E35–E55 and E58. G01 to G03 own the live proof.

The agent layer has never run. L04 and L05's E62 check wait for a local agent runtime and a Section 03 activation factory. Part A delivers those first.

**One question through the release.** An analyst asks what counts as customer order frequency. The gateway checks the login and rate limit. The chat service creates a request ID and calls the coordinator agent. The coordinator calls the retrieval agent, which calls its one MCP tool. The tool reads pgvector and Feast. The model chooses the tools. The chat service reads the original tool reply, checks its hash and shows the cited passage. Metrics, logs and the trace carry the same request ID.

### State on 2026-12-25

| Part | State |
| --- | --- |
| Read APIs, MCP tools, hash checks, coordinator transport | Implemented. Not yet run through a live agent |
| Agents, gateway routes, registry entries, KEDA, dashboards, secrets, Terraform | Configured only. Several files hold old project values |
| Model server | Historical. It reached ready once. No generation time was recorded |
| Activation factory, stream consumers, chat page, token/safety/tool metrics, Ansible, real release checks | Missing |

Facts that shape the plan:

- The coordinator must repeat a tool reply of 6,095 characters, about 1,900 tokens (estimate). Its cap is 128 new tokens. It cannot work as designed.
- vLLM starts without tool calling. The comparison model has no cached weights, probe or route.
- Jenkins stages need the `built-in` node, which has zero executors. The `smoke_eval` and `rollback_proof` stages only check that a report file exists.
- With `--serve`, the RAG and both writer images only sleep. A duplicate event can advance the checkpoint before the earlier write is confirmed.
- kagent 0.9.9 applies `allowedDomains` only to code-execution blocks. Our agents have none, so rendering the list does not limit their network. E14 and E20 need a network policy on the worker pods.
- Two contract tests fail and 13 pass. The `api_key` hits are parameter names, not credentials.
- `kind`, `ansible` and PowerShell 7 are not installed. Docker has 16 CPUs and 15.4 GiB. The CPU has AVX2 and no AVX-512.
- L04's probe recipe uses `utf8NoBOM`, which needs PowerShell 7. Part A changes that helper to work in PowerShell 5.1.
- The embedding files are in `tmp/l03/20261202T102552Z/model`. The Compose default path does not exist, so `VBS_L03_MODEL_ROOT` must be set.
- Google does not support E2 machines for gVisor workers in [Agent Substrate on GKE](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/design-substrate-infrastructure) and advises against Spot for stateful workers. We run the open-source 0.0.6 release, and apply the same limits.

### Agreed design

| Topic | Decision |
| --- | --- |
| Model server | vLLM on CPU with the pinned `llm-d-cpu:v0.7.0` image. Add tool calling, prefix cache on and off, cache reset and native metrics |
| Two model releases (E57) | Qwen2.5-1.5B-Instruct is the baseline. Qwen3-1.7B, with thinking off, is the challenger. Both use the `hermes` tool parser. They swap roles if only Qwen3 passes the tool-call check |
| Local runtime | One kind cluster with agentgateway 1.3.1, kagent 0.9.9, substrate 0.0.6 and its bundled RustFS. Stores stay in L03 Compose. The model runs in Docker beside the cluster. Everything else stays off |
| Tool evidence | The chat service reads original tool replies from kagent task history. Existing hash checks stay. Agents write one short line |
| Section 03 activation | A factory built on `OperationsStore` and `FeastOnline`. It writes the Feast and Valkey markers only after real rows read back with the selected hash |
| Contract rules | Move `operations_rag.py` into `llm/adapters/`. Keep the import rule strict. Detect literal key values, not the name `api_key` |
| Agent scaling | One worker pool per agent, 2 to 3 workers in the cloud and 1 locally, scaled on that agent's active requests |
| API scaling | Chat, retrieval and drift APIs, including MCP, run 2 to 3 replicas on request rate. The model keeps 1 replica and serves one request at a time |
| Rollout | A new copy is ready before an old one stops. A failed release rolls back automatically. A failed tool gives a verified partial answer |
| CI/CD | Jenkins on one private VM with six jobs. Each job tests, builds, deploys, runs a real check and rolls back on failure |
| Stream writers | Two Python Kafka consumers around the existing writer classes. Save first, then advance the checkpoint |
| RAG job | Build and deploy the Airflow RAG image. Run the DAG with promotion off. Retire the sleeping `rag-index` Deployment |
| Secrets | Google Secret Manager through External Secrets, for the cluster and the VM. Local kind uses Kubernetes Secrets from a Git-ignored file |
| Chat | A small page on the chat service is the official analyst chat and calls `/v1/chat`. The kagent UI is an operator view. Both use the gateway login and rate limit |
| Domain | `<route>.<IP>.sslip.io` on one reserved address, with Let's Encrypt certificates |
| Telemetry | Grafana, Prometheus, Loki and Tempo. Remove Langfuse and ClickHouse |
| Cloud pools | A regular E2 pool for tools and APIs. A regular N2 pool with one fixed CPU platform for agents and the model. No Spot. Both go to zero between sessions |
| Ownership | Terraform owns cloud resources. Helm and Kustomize own everything in the cluster. Ansible owns the VM's contents. Each `WorkerPool` has one owner |

### Part A. Local agent runtime

This part unblocks L04 and E62. Do it first.

**Progress on 2026-12-26.** Part A is done. The L04 rehearsal and E62 passed on it. The L04 handoff is `evidence/L06/20261225T163515Z/l04-local-runtime.json`. The first results are in `evidence/L06/20261225T132839Z/`. The model and cluster results are in `evidence/L06/20261225T135231Z/`. The image, activation, live answer and latest test results are in `evidence/L06/20261225T163515Z/`.

- **Offline tests.** 830 tests pass. The older `test_topic24_*` files have 73 failures. All 73 also fail on the last commit, so this work did not cause them. B2 and B3 replace some of those expectations.
- **Model choice.** Qwen3-1.7B chose the right tool and arguments in 6 of 6 fixed prompts and 5 of 5 extra prompts. Qwen2.5-1.5B passed 4 of 6 and 4 of 5. It drops the dates in combined questions. By the agreed rule, Qwen3 becomes the main model and Qwen2.5 the comparison. The extra prompts are not fully independent. Some were replaced after a first look, and the drift arguments are the same as in the fixed prompts.
- **Model speed.** A tool-choice case takes 18 to 38 seconds with the prefix cache on and 37 to 97 seconds with it off. Memory peaked at the 7 GiB limit, which includes file cache.
- **Agents.** All three pools and all five agents are ready in gVisor under WSL2, and snapshots are saved. `Verify` passes all five checks, also after a full stop and start of the cluster.
- **Stores.** The Section 03 bundle and the search index `rag-02c57656…` are active. The Section 03 tables already existed from L03 and match the migration file, so the migration was not run again. A second activation returned `noop`. All nine index tasks passed.
- **Live answers.** All three question types returned verified evidence. The drift answer gives PSI 0.120527 for 11,966 customers.

| Question | Time |
| --- | --- |
| Knowledge, first time | Over 150 seconds. The caller stopped waiting, and the agents finished later |
| Knowledge, repeated | 43 seconds |
| Knowledge, after a cluster restart | 133 seconds |
| Drift | 151 seconds |
| Combined | 243 seconds |

**Speed.** The table shows the times before the reply was shortened. Agents now read three passages instead of four, and the index ID once instead of with every passage. In the L04 rehearsal the combined question took 229 seconds, down from 243, so the gain is small. Single runs also vary with what the model has cached. The chat time limit is now a setting, `EDAI2_CHAT_DEADLINE_SECONDS`. The local run uses 300. The default stays 22, which is too short for this model. B2 must set the cloud value from times measured on N2.

The work exposed these faults:

| Fault | Correction |
| --- | --- |
| The gateway had no route for the path the coordinator uses to call a specialist, and the call carried no key | Added the two exact paths to `a2a-routes.yaml` and the key to `sandboxagent.yaml` |
| The API image and `pyproject.toml` allow version 2 of the `mcp` package. Our code needs version 1, so both APIs would fail to start | Pinned `mcp` below version 2 and rebuilt the image. `pip` could not find a working set of versions, so that step now uses `uv` with fixed versions |
| kagent looks for a worker pool in the agent's namespace, `edai2`. The cloud files create it in `kagent` | The local pools are in `edai2`. B2 must move the cloud pools |
| Substrate had no permission to read the agents' secrets in `edai2` | Added a local Role in `worker-pools.yaml`. B2 must add one for the cloud, limited to the named secrets |
| Substrate 0.0.6 only works in a namespace called `ate-system` | The local install uses it. B2 must move the cloud install, its endpoints in the kagent values, and the Role subject |
| `cr.kagent.dev` does not hold the Go agent image | `kagent.yaml` now uses `ghcr.io`, which has the same digest |
| Small models skipped the tools or invented search filters | Clearer agent and tool descriptions. The agent no longer sees the optional search filters. The API still accepts them |
| Sandboxed agents refuse a message without a session ID, and our adapter sent none | The adapter sends a new session ID with each question |
| The agent card gave kagent's direct address, so calls between agents skipped the gateway and its key check | `controller.a2aBaseUrl` now names the private gateway |
| Every question reused one specialist session. Evidence could come from another question, and extra workers would stay idle | The gateway names the specialist session after the question. The adapter reads only those sessions. A live call confirmed the new session |
| After a cluster restart, Substrate used old Valkey addresses. Every question hung, or some failed at random | `run_l06_local.ps1 -Phase Start` asks each node for its own address and waits until all six agree. G02 must check this on GKE, where nodes also get replaced |
| Substrate kept records of deleted worker pods and sent questions to them | `Start` removes records whose pod is gone. G02 must check for this after a node or pod is replaced |
| The drift agent left out the optional customer ID, and the answer did not say so | The tool now lists the ID as required for agents. The chat says when a requested customer was not checked |
| `check_model_runtime.py` passed that case. It ignored the customer ID, and its request differs from the real one: kagent adds an `ask_user` tool and sorts the fields | It now checks the ID. It still does not copy kagent's request exactly, so a live question remains the real test |

Each question now leaves its own saved sessions and snapshots. B2 must decide how long to keep them.

#### A1. Fix the contract rules and add the factory

| Files | Change |
| --- | --- |
| `src/vina_bim_shop/llm/operations_rag.py` → `llm/adapters/operations_rag.py` | Move it and update its importers: the retrieval and drift APIs, `operations_rag_runtime.py`, `build_index.py`, the RAG DAG and tests |
| `tests/unit/test_edai2_security_static.py` | Match literal key values. Add one failing sample and one parameter-name sample |
| `src/vina_bim_shop/llm/adapters/section03_activation.py` (new) | `create_adapter()` supplies the four hooks that `FeastPostgresAdapter` already accepts. The markers use the forms `feast:<hash>` and `valkey:<hash>` that `section03_ingestion.py` expects |
| `tests/unit/llm/test_section03_activation.py` (new) | Success, same-hash no-op, wrong readback, failure after the switch, and rollback to no prior bundle |
| `src/vina_bim_shop/llm/adapters/kagent.py`, `coordinator.py`, `sandboxagent.yaml` | Read tool replies from task history. Give agents short instructions. Render the declared `allowedDomains` |
| `tests/unit/llm/test_coordinator.py` | Task history with both tools, one missing reply, a changed passage, and a tool call that never happened |

```powershell
$run = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$proof = "evidence/L06/$run"
$python = '.venv/Scripts/python.exe'
New-Item -ItemType Directory -Path $proof -ErrorAction Stop | Out-Null
& $python -m pytest -q tests/unit/test_edai2_repository_contract.py tests/unit/test_edai2_security_static.py tests/unit/llm tests/contract/llm -k "not live_mcp and not live_l05_citation_partial" | Tee-Object "$proof/a1-pytest.txt"
```

Expect no failures. The two known contract failures must pass because the code moved and the rule improved, not because a rule was removed.

#### A2. Test the model image

```powershell
$image = 'ghcr.io/llm-d/llm-d-cpu:v0.7.0@sha256:f4abcce2b3a3c00521d220dfeabe7aeb5b800823451f8f49fc2b3f9cb5441584'
$models = (New-Item -ItemType Directory -Force tmp/l06/models).FullName
docker pull $image
.venv/Scripts/hf.exe download Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 --local-dir "$models/baseline"
# Read the current Qwen3 commit once, record it in configs/llm/models.yaml, then use that value.
.venv/Scripts/hf.exe download Qwen/Qwen3-1.7B --revision $env:EDAI2_QWEN3_REVISION --local-dir "$models/challenger"
docker run -d --name edai2-l06-model --memory 7g -p 127.0.0.1:8000:8000 -v "${models}:/models:ro" `
  -e HF_HUB_OFFLINE=1 -e VLLM_CPU_KVCACHE_SPACE=1 -e VLLM_SERVER_DEV_MODE=1 --entrypoint python3 $image `
  -m vllm.entrypoints.openai.api_server --model /models/baseline --served-model-name Qwen/Qwen2.5-1.5B-Instruct `
  --host 0.0.0.0 --port 8000 --dtype bfloat16 --max-model-len 4096 --max-num-seqs 1 `
  --enable-auto-tool-choice --tool-call-parser hermes --enable-prefix-caching
& $python scripts/llm/check_model_runtime.py --base-url http://127.0.0.1:8000 --output "$proof/a2-baseline.json"
```

`check_model_runtime.py` (new) sends six fixed tool-choice prompts: two knowledge, two drift and two combined. It records the chosen tool, arguments, time, tokens, first-token time, peak memory and cache counters. Repeat with the challenger and `--default-chat-template-kwargs '{"enable_thinking": false}'`. Repeat with `--no-enable-prefix-caching`. The development reset route stays private and is only for E05.

Expect the right tool and valid arguments for all six prompts from at least one model. Set the chat deadline from the measured times. It is now 22 seconds, and a simple answer needs about four model calls.

| If | Then |
| --- | --- |
| The image stops with an illegal instruction | Save the log. L04 uses a labelled model fixture with real A2A, MCP and store calls. Test the image again on N2 in G01 |
| The build rejects the thinking option | Use the per-request template option if kagent can send it. If not, bring the E57 choice back to you |
| Neither model passes | Stop and bring the measured results back before wiring agents |

#### A3. Build the kind runtime

| New files | Purpose |
| --- | --- |
| `infra/kind/edai2-l06/kind-config.yaml` | One node, using the pinned `kindest/node:v1.35.5` digest |
| `infra/kind/edai2-l06/values/*.yaml` | Local values for the pinned charts. Substrate uses `storageBackend: s3`, the in-cluster RustFS address, bucket `ate-snapshots` and the kind token issuer |
| `infra/kind/edai2-l06/host-services.yaml` | In-cluster names `retrieval-agent`, `drift-agent` and `llmd-router` that point to the Compose and model ports. MCP host checks already accept the private gateway name |
| `compose/rag.l06.yml` | Adds `rag-drift` on `127.0.0.1:8093`, reusing the L03 runtime settings |
| `scripts/kind/run_l06_local.ps1` | Phases `Create`, `Install`, `Agents`, `Verify`, `Stop` and `Remove`. Every command names its kubeconfig and context. `Install` creates random local keys if the secrets file is missing |
| `scripts/kind/verify_l06_local.py` | The `Verify` checks. It asks one real question through the gateway and saves the original tool reply |

```powershell
winget install --id Kubernetes.kind -e --version 0.33.0
$kube = @{ Kubeconfig = 'tmp/l06/kubeconfig'; Context = 'kind-edai2-l06' }
./scripts/kind/run_l06_local.ps1 -Phase Create @kube
./scripts/kind/run_l06_local.ps1 -Phase Install @kube -Secrets tmp/l06/local-secrets.env
./scripts/kind/run_l06_local.ps1 -Phase Agents @kube
./scripts/kind/run_l06_local.ps1 -Phase Verify @kube -Output "$proof/a3-runtime.json"
```

Expect three ready worker pools, three agent types accepted by kagent, a snapshot object in RustFS and one completed A2A task. Its history must contain an original tool reply. Read that reply through the private gateway.

| If | Then |
| --- | --- |
| gVisor workers do not start under WSL2 | Save the worker log. Use plain kagent agents for L04, with a label. Sandbox proof waits for the cloud |
| Task history lacks the tool reply | Record kagent's response. Read the specialist session named by `subagent_session_id`. If that also fails, bring the design back to you |
| Docker memory passes 14 GiB | Stop. Either raise the WSL memory limit with your approval or use the labelled model fixture |

#### A4. Start the stores and activate

```powershell
$env:VBS_L03_MODEL_ROOT = './tmp/l03/20261202T102552Z/model'
$compose = @('compose', '-p', 'vbs-l03-20261202t102552z', '-f', 'docker-compose.yml', '-f', 'compose/rag.local.yml', '-f', 'compose/rag.l06.yml',
  '--profile', 'ingestion', '--profile', 'lakehouse', '--profile', 'batch', '--profile', 'orchestration', '--profile', 'governance')
# Rebuild once, so the APIs get the pinned mcp package
docker @compose build airflow-scheduler
docker @compose up -d --no-deps rag-postgres rag-valkey
# Migration. Skip it when the edai2_section03 tables already exist, because the file only works once.
Get-Content -Raw infra/postgres/edai2/003_section03_features.sql | docker @compose exec -T rag-postgres psql -v ON_ERROR_STOP=1 -U edai2_rag -d edai2_rag -f -
docker @compose up -d --no-deps rag-retrieval rag-drift
# Section 03 activation
docker @compose run --rm --no-deps -T -e PYTHONPATH=/workspace/src rag-retrieval python /workspace/scripts/feast/load_section03.py `
  --manifest /workspace/evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json `
  --strict --activate --adapter-factory vina_bim_shop.llm.adapters.section03_activation:create_adapter | Tee-Object "$proof/a4-activation.json"
```

The two APIs stay unready until their activation succeeds. The index activation uses the existing L03 recipe with candidate `rag-02c576560355c146a5012eb0260e3fb6df675cbc7cb2ce0e8d23e2ed13d00cb3`. Read the active pointer again first. Run that step with the kind cluster stopped, because it also needs Airflow and DataHub.

Expect `activated` for hash `3d686f3b…b6c53`, 11,996 training rows, 22 health rows and matching Feast and Valkey markers. A second run returns `noop`. A failed readback restores the prior marker, or none, and drift stays unready.

#### A5. Hand off to L04

Write `$proof/l04-local-runtime.json` with addresses, versions, hashes, ready checks and the inference mode, `live` or `fixture`. It names environment variables for credentials and holds no values. L04 then runs its own recipe. L05 runs E62 after that.

### Part B. Release preparation

Order: B1, B2 and B3 can overlap with the L04 rehearsal. B4 follows B1. B5 closes the topic.

**Progress on 2026-12-26.** Part B is done and checked locally. The results are in the [evidence index](../../../../docs/l06-release-evidence.md). The work changed or added these points:

| Finding | Correction |
| --- | --- |
| The autoscaler refused the worker pools, because Substrate's scale setting names no pods | `infra/kagent/edai2/workerpool-scale-patch.json` adds the missing field. Three active requests then gave three ready workers in about 20 seconds |
| An agent kept its old model settings after a change, because it starts from a saved snapshot | `scripts/llm/agent_snapshots.py` makes a new snapshot when the settings are newer. The release check uses it |
| Other charts could land on the agents pool | The pool has a taint. Only the model, the agent workers and Substrate's node service accept it |
| No setting turned on an A/B test, so E56 and E57 could not run | `EDAI2_CHAT_EXPERIMENT` is `agent` or `model` during a test. Without it, every question uses the main agent |
| Traces did not show the settings of a model call | The gateway now records model, temperature, seed and tokens for each call, never the text. `scripts/llm/trace_readback.py` serves them to the A/B runner |
| The A/B runner stopped waiting after 45 seconds | It waits 330 seconds. The chat service stops at 300 |
| E05 and E26 had recipes but no live runner | `scripts/llm/live_benchmarks.py` runs both and restores the release |
| The E26 runner warmed the model for one arm only, so it measured the prompt cache | It now warms the model before both arms |
| The trace readback counted parallel model calls twice, which raised the time and the cost | It counts the time in which at least one call was open |

#### B1. Applications and telemetry

- **Chat page.** Add `GET /` to `llm/api/chat.py`. It shows the answer, citations, safety result and request ID. Remove the `/evidence/auth-rate-limit` page.
- **Request ID.** Accept or create it once in the chat service. Pass it with the W3C trace header through A2A and MCP. Add trace extraction to both MCP tools and the drift API.
- **Metrics.** Emit active requests per agent, agent calls and failures, tool calls and failures, safety actions, tokens per request and writer lag. Count an abstention caused by a dependency failure as a failure, even when HTTP returns 200. Reuse `telemetry.py` and `observability.py`.
- **Model metrics.** Scrape vLLM for input and output tokens, generation time, TTFT and prefix-cache hits.
- **Writers.** Replace `--serve` in both `scripts/feast/run_*_writer.py` files with real consumers of `customer_feature_updates.v1`. `confluent-kafka` is already a dependency. Bad messages go to the existing `.dlq` topic.

Tests show that one failed tool raises exactly one failure count, that a missing sample differs from zero, and that a crash before the save leaves the checkpoint unchanged.

**Status on 2026-12-26: done, and checked on the live local services.** One combined question carried one request ID through the chat log, both agents, both MCP tools and one trace. Both writers read real Kafka events and saved them in PostgreSQL and Feast. [Test results and page check](../../../../evidence/L06/20261226T012953Z/) · [Live results](../../../../evidence/L06/20261226T014053Z/)

- **Request ID.** The agent session is the request ID plus eight new characters, so a repeated ID cannot return another question's evidence. The `a2a` log line links the two. kagent 0.9.9 drops custom headers, so the ID reaches the MCP tools in `tracestate`. This needs tracing switched on in kagent.
- **Failures.** A stopped tool server leaves no tool record. It counts as a failure of the specialist agent. A tool that ran and failed counts as a tool failure. The failure alert reads both.
- **Writers.** The offline writer adds rows to `edai2_customer_feature_update`, a new table in `004_streaming_features.sql`. The online writer uses the Feast view `customer_feature_updates`.

#### B2. Charts, routes and secrets

- **Values.** Remove the old project, bucket and image tag from the three agent values files, `substrate.yaml`, both `cloudbuild*.yaml` files and the model cache manifest. Take them from release inputs. Replace the repeated-digit digests in `configs/llm/models.yaml`.
- **Models.** Make Qwen3-1.7B the main model and Qwen2.5-1.5B the comparison. Set temperature, top-p, seed and token cap in the default `ModelConfig`. Add a second one for E56 and a challenger model, route, cache and probe for E57.
- **Scaling.** Create three `WorkerPool` objects in `edai2` with one KEDA rule each, and let Substrate read only the agents' named secrets there. Delete the pool from the kagent chart values. Raise the `kagent` namespace quota from the A3 measurements. The E26 comparison sets all three pools to 0 or 1 together, then restores them.
- **Agent network limit.** Add a network policy for the worker pods. Allow DNS, the private gateway, the kagent controller and the substrate services. Test one allowed and one denied address for E14 and E20.
- **Routes.** Serve `chat`, `agents`, `registry`, `metrics`, `logs`, `traces` and `retrieval`. The three telemetry names open the matching Grafana view. Close anonymous Grafana access.
- **HTTPS.** Fix the issuer name mismatch, the invalid ACME email, the private controller service and the live-run refusal in `configure_evidence_ingress.py`.
- **Login.** Use a valid password file. Keep 1 request per second with a burst of 5. The static files of the chat page must not use up the limit.
- **Secrets.** Point the shared store at Google Secret Manager. Header values in `kagent-gateway-keys` must start with `Bearer `, and the matching `gateway-auth-*` keys must not. Add the kagent database and `edai2-postgres-app` entries. Remove Vault, Langfuse and ClickHouse files, scripts and tests.
- **Dashboards.** Load data sources, the five dashboards, alerts and the Alloy config through chart values. Keep Prometheus data on a disk for the proof window.

- **From B1.** Set `EDAI2_KAFKA_BOOTSTRAP_SERVERS`, `EDAI2_POSTGRES_DSN` and `EDAI2_FEAST_REPO` for the writers, and `EDAI2_OTEL_ENDPOINT` for the services. Apply migration 004. Turn on `otel.tracing` in the kagent chart. Let Prometheus reach every metrics port. The index age, container ratio and experiment queries still have no source.

#### B3. Terraform and Ansible

- **Terraform.** Change `modules/gke` to the two agreed pools. Add the reserved address, Secret Manager entries without values, registry write access and `modules/jenkins_vm`. The VM has no public address and is reached through IAP. Remove the Vault identity. Backend settings stay in an untracked file.
- **Ansible.** Add `infra/ansible/` with roles `docker`, `jenkins` and `jenkins_jobs`. Run them from WSL.
- **Tests.** Allow `google_compute_instance` only in `modules/jenkins_vm` and Ansible only in `infra/ansible`. Keep the bans on stored keys and plain passwords. Replace the test's Spot, E2 and `langfuse-events/` expectations with the new design.

#### B4. Six pipelines

Replace the empty checks in `ci/jenkins/scripts/release.sh` with one `scripts/llm/check_release.py --job <name>`. Reuse the rollback code in `smoke_release.py` after fixing its missing chart argument, port and rollout name. Run the job's own tests, use the selected job list, use the VM's service account, and fix the registry path and the licence check.

| Job | Check after deployment |
| --- | --- |
| E35 RAG | Run `rag_index_pipeline` with promotion off. Read back the candidate |
| E36 retrieval | Exact metric and runbook hashes through the API and the agent |
| E37 drift | April 11–30 gives PSI 0.120527 and 11,966 customers |
| E38 coordinator | The combined question returns both verified parts |
| E39 offline writer | Send values 1, 2, then a late 1. Point-in-time history is correct |
| E40 online writer | Send the same events. Feast still returns 2 |

Every check also compares the running image digest with the built one. Writers use a reserved test customer. No job activates an index. On failure the job restores the prior version, checks it again and fails. A first install with no prior version is removed and reported.

#### B5. Local checks and closing evidence

```powershell
& $python -m pytest -q tests/unit/test_edai2_repository_contract.py tests/unit/test_edai2_security_static.py tests/unit/llm tests/contract/llm tests/property/llm -k "not live_mcp and not live_l05_citation_partial"
& $python scripts/llm/render_release.py --strict --output "$proof/rendered"
terraform -chdir=infra/terraform/edai2 init -backend=false
terraform -chdir=infra/terraform/edai2 validate
wsl.exe -d Ubuntu-24.04 -- ansible-playbook --syntax-check infra/ansible/jenkins.yml
docker build -f containers/edai2/Dockerfile --target coordinator -t edai2-coordinator:l06 .
git diff --check
```

`render_release.py` (new) renders every pinned chart and overlay and fails on a placeholder digest, an old project value, a missing secret source or a dashboard query for a metric nobody emits. Build all six images. First add the Feast `redis` and `postgres` extras and the `psycopg2` driver to them. `pyproject.toml` lists plain `feast`, so the retrieval, drift and online writer images cannot open Valkey or the Feast registry today. Then rerun L05's coverage and mutation recipes, because the measured code changed. The earlier results were 93.13% and 96.74%. The new results must stay above 90% and 80%.

### Evidence

Save everything under `evidence/L06/<UTC-run-id>/`: commands and output, versions, digests, applied local values, the A2 to A4 results, rendered files, test reports and the two JSON handoffs. Index it in `docs/l06-release-evidence.md`. Label it as preparation. Store no secret values.

#### `l05-release-inputs.json`

| Group | Fields |
| --- | --- |
| Identity | Accepted revision, image digests, model and tokenizer revisions and hashes |
| Endpoints | `retrieval_base_url`, `drift_base_url`, `chat_base_url`, ready checks, `retrieval_bearer_env`, names of login variables |
| Agents | Three coordinator destinations, specialist bindings, `experiments.agent` and `experiments.model`, each with `chat_base_url` and `model_version_by_runtime` |
| Model settings | Endpoint schema, seed support, effective temperature, cache on and off settings, reset proof, token and TTFT source |
| Traces and dashboards | `trace_readback_url` with `{request_id}` and optional `{task_id}`, UTC trace query, IDs and panel queries for HTTP, Compute, LLM, Agents and A/B |
| Scaling | Three pools and KEDA rules, original and test settings, reset and restore commands, pending, desired and ready signals |
| Cluster and cost | Kubeconfig and context references, measured CPU and memory, cost inputs |
| Mode | `local` or `deployed`, and `live` or `fixture` for each service |

The local file is complete after Part A. G02 writes the deployed file. A field without a measured value says `pending` and names its owner.

### Separate authorizations

On 2026-12-26 the owner approved all local L06 work in one step, and the open L01 to L05 items after it. These still need their own request:

1. Commit or push.
2. Every cloud action. G01 to G03 own these.

### Handoffs

Every command names its project, or its kubeconfig and context. No file below holds a secret value.

#### G01. Cloud foundation

1. Create a new project, state bucket and release bucket name. Do not reuse anything from the old trial.
2. Confirm the N2 quota, the N2 and E2 prices, and the budget. `configs/gke/cost_envelope.yaml` holds the limits. Its 150 Jenkins hours are an estimate that you must accept or change.
3. Copy `terraform.tfvars.example` and `backend.hcl.example` in `infra/terraform/edai2/`. Git ignores the copies.
4. Run `terraform init -backend-config=backend.hcl`, then `plan`, then `apply`. Keep the plan, the apply output and the state list for E48.
5. Give G02 the outputs `cluster_id`, `bucket_name`, `ingress_address`, `registry_uris`, `jenkins_vm_name` and `jenkins_service_account_email`.

| Input | Starting value | Reason |
| --- | --- | --- |
| Agents pool | `n2-standard-8`, Ice Lake, 0 to 2 nodes | The model asks for 4 CPU and 8 GiB. Sandboxed agents need N2 |
| Tools pool | `e2-highmem-4`, 0 to 2 nodes | Stores, Airflow, telemetry and the services |
| Jenkins VM | `e2-standard-4`, no public address | The RAG image is about 8 GB, so builds need disk and memory |

The permission list in `configs/gke/required_permissions.json` was not checked against Google. The plan check in `check_budget.py` accepts only the default pool sizes. It does not cover the VM, the network or Secret Manager.

#### G02. Deployment

| Step | Command or file | Proof of success |
| --- | --- | --- |
| 1. Secrets | `scripts/gke/fill_secrets.py --project PROJECT` | Each entry has one version. E58 uses these names |
| 2. Jenkins VM (E49) | `ansible-playbook -i inventory.yml jenkins.yml` in `infra/ansible`, from WSL or a Linux container. Run it twice | The second run changes nothing. Jenkins shows six jobs |
| 3. Model files | `scripts/gke/prefetch_models.py` with the archives in `tmp/l06/model-cache` | The bucket hashes match the manifest |
| 4. Render | Copy `configs/gke/release-inputs.example.json`, then `scripts/llm/render_release.py --strict --inputs FILE --output BUNDLE` | `check.json` has no problems |
| 5. Install | `scripts/gke/install_release.sh PHASE BUNDLE` for `base operators secrets telemetry data model agents airflow access` | Each phase waits for its own parts. Start with the staging certificate issuer |
| 6. Services | The Jenkins jobs in this order: drift, RAG index, retrieval, coordinator, both writers | Each job passes its own release check |
| 7. Index | After the RAG job, activate the candidate with a separate, recorded command | Readback names the same index |
| 8. Scaling | `install_release.sh scaling BUNDLE` | All scaled objects are ready |
| 9. Registry | `scripts/llm/publish_agents.py` | Readback names the deployed images |
| 10. Test inputs | Copy `configs/llm/l05-release-inputs.example.json`, fill it, then `scripts/llm/check_release_inputs.py FILE` | No problems. Add `--final` before G03 starts |

Bring both pools up before step 5. After each session run `scripts/gke/teardown.py` with `--jenkins-vm`. It scales the pools to zero and stops the VM.

After a node or worker pod is replaced, ask one question. If it hangs, check for old Valkey addresses and old worker records. Part A explains both faults.

**Rollback drills.** Run each drill once from a drill branch, after the job has passed. The bad setting must not reach the main branch.

| Job | Bad setting | Expected result |
| --- | --- | --- |
| Coordinator | `EDAI2_CHAT_DEADLINE_SECONDS: "1"` | The pod is ready, the combined question fails, and the old version returns |
| Retrieval and drift | A wrong file name in `EDAI2_SECTION03_MANIFEST` | The new pod never becomes ready, and the old one keeps serving |
| Both writers | A wrong port in `EDAI2_KAFKA_BOOTSTRAP_SERVERS` | The test events are not saved, and the old version returns |
| RAG index | A wrong embedding model path | The candidate task fails, and the active index does not change |

#### G03. Proof runs

| Rows | How to run it |
| --- | --- |
| E05 | `benchmark_inference.py --recipe v2 --phase serving --release-inputs FILE`. It turns the cache off and on, resets it, and puts the setting back |
| E26 | The same command with `--phase agent-startup`. It pauses the autoscaler, compares 0 and 1 ready workers, and restores both |
| E56 and E57 | Run the `experiments.switch` command for that test. Start `trace_readback.py`. Run `run_evaluation.py` from the L05 brief. Then run the `restore` command |
| E31 | The Locust recipe in the L05 brief, through the `retrieval` tunnel |
| E12–E15, E18–E21, E24–E25 | Watch pods during one release, one load run and one stopped tool service. The denied and allowed network cases are in `b2-agent-network.txt` |
| E41–E47 | `chat`, `agents`, `registry`, `retrieval`, `metrics`, `logs` and `traces`, each at `NAME.IP.sslip.io`. Without a login they return 401. The three Grafana names show the Grafana login page |
| E50–E55 | Dashboards `/d/edai2-http`, `-compute`, `-llm`, `-agents`, `-ab`, `-logs` and `-traces`. Loki and Tempo keep data only while their pod runs, so capture them in the same session |

- Ask A/B questions one at a time. The readback matches model calls by time and refuses when two questions overlap.
- Turn off an A/B test before the next release job. A release does not remove the setting by itself.
- E26 needs a warm model in both arms. The first local run warmed only one arm and showed 56% faster replies. Almost all of that came from the model's prompt cache. The runner now warms both arms, and two local pairs showed no clear difference.
- E05 locally cut the first-token time by 88%, but its exact-quote check failed. Many answers stopped at the 128-token limit, so the check cannot tell whether quality changed. Decide on the limit or the check before the cloud run.
- In E57, Qwen2.5 can repeat the same agent call until the 300-second limit. It did so in one of two local questions. Try a few questions first, and stop that test early if most of them time out.
- Watch for `dependency_timeout` in searches. Locally it came from memory swapped to disk. If it also appears in the cloud, check the memory of the search service first.
- Check each run for `readback_failure`. It happened once locally, and asking the readback again worked.
- One A/B test asks 126 questions. At the local speed of 35 to 230 seconds each, that is several hours. Measure ten questions on N2 first. Then decide whether to keep 60 sessions per arm.
- Do not use the `--keda-ha` option of `smoke_release.py`. It calls two addresses that the chat service does not have.

### Marks that remain unclaimed

All 62 points stay unclaimed after L06. Local results are preparation only.

- **E12–E15, E18–E21, E24–E25:** need real rollouts, replicas, sandbox denials and registry entries in the cloud.
- **E35–E40:** need real Jenkins runs. E49 needs the running VM service.
- **E41–E47, E50–E55, E58:** need real routes, samples and a workload using a central secret.
- **Limits to state:** the CPU model serves one request at a time, so agent replicas do not raise model throughput. One operator and one zone are not full high availability. The sslip.io links stop working when the address is released.

### Terms for `CONTEXT.md`

- **Model release:** an exact model version offered to the assistant for use or comparison.
- **Release check:** a test of real behavior after a new version starts, using known expected results.
- **Rollback drill:** a planned bad release that shows the previous version returns and still works.
- **Verified partial answer:** an answer that keeps the parts whose evidence passed and names the part that is unavailable.

### Verification

L06 is done when:

1. The L04 inputs file names a working local runtime, or records the exact blocker and its labelled fallback.
2. The A1 and B5 tests pass, and the two contract rules still reject bad samples.
3. All six images build and all charts render without placeholders or old project values.
4. Coverage and mutation pass on the final code.
5. The local `l05-release-inputs.json` passes a schema check and a search for secret values.
6. The roadmap README shows the true state, with cloud proof still pending in G01 to G03.

**Next action:** start the L07 planning interview with the prompt in the [L07 brief](L07-architecture-readiness.md).
