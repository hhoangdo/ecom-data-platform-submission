# L01 — Baseline, cleanup, and tool rehearsal

[Roadmap and status board](../README.md) · [Rubric map](../rubric-map.md) · [Evidence guide](../evidence-guide.md)

## Purpose and examples

Make it possible to answer “What works now, what should I follow, and what is the next action?” without comparing several historical runs.

Examples: “Why does the LLM deliverable say out of scope while the repository has an LLM service?” and “Can an agent capture a real Airflow or DBeaver result rather than draw a status card?”

## Expected output

A reviewed inventory of claims/artifacts and exact cleanup changes; a reusable small operating workflow; capture and editable-diagram rehearsal results. Preserve useful implementation knowledge before removing superseded material.

## Inspect before interviewing

All repository paths below are relative to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission`. Inspect the actual implementation, not only old plans.

- `README.md`, `deliverables/04.2_llm_design.md`, and the Git history of superseded plans listed below.
- `evidence/04_2_llm_design/README.md`, `completion/`, `screenshots/ui_manifest.json`, and the evidence bundle checks under `scripts/qa/`.
- `scripts/qa/render_vault_status.py`, `scripts/gke/configure_vault.py`, `scripts/gke/check_budget.py`, relevant personal-study/production branches.
- Git tracked/untracked/ignored inventory, current tool configuration and actual browser/desktop access. Inspect credential configuration without printing secret values.

**Rubric ownership:** E59 (2 points). L07 owns M02/E60 and final narrative; G04 rechecks cleanup. Map every proposed deletion to a replacement or a clear reason.

**Reference reading:** under `C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops`: `docs/submission/rubric-final-coursework-(final-llm)/repository_design.md`, `security.md`, and `benchmark_proof/`.. Follow its evidence discipline and stated limitations; do not copy unrelated infrastructure.

## Dependencies and boundary

No prior topic. Execute cleanup and rehearsals only after this topic's detailed plan is agreed and execution requested. Do not try to fix every service here; assign discovered gaps to L02–L06. No GCP account is required.

## Decisions for the grill-with-docs interview

- Which files are superseded, which remain valid evidence/source, and which useful decisions must be extracted first?
- What small workflow removes duplicate modes and old approval rituals without weakening actual correctness or secret handling?
- Which browser/desktop capture paths work on this machine, and does a small gcloud/Excalidraw MCP addition solve a demonstrated problem?
- Which existing design pattern is genuinely useful and explainable for E59? Do not add decorative abstractions just to name a pattern.

These are interview questions, not preselected implementation requirements. Present the actual alternatives and score consequences, recommend a feasible answer, and wait for the owner's decisions.

## Acceptance criteria

- [ ] Inventory reconciles documentation claims with real code and historical results; new topic ownership is explicit.
- [ ] Exact tracked deletion/update list is reviewable; untracked files have a recovery decision. No blanket recursive cleanup or history rewrite.
- [ ] Execution removes only agreed superseded artifacts and repairs affected navigation, while preserving valid inputs/results.
- [ ] Single official baseline and status workflow are explained; any remaining mode removal is explicitly owned by L06, not silently considered complete.
- [ ] Native browser plus terminal/desktop capture is rehearsed or the precise human fallback is recorded. Inspect saved images at readable size.
- [ ] Edit/export round trip on a disposable Excalidraw copy is tested; preserve the original mini diagram. If no addition is useful, keep existing tools and record why.
- [ ] E59 explanation points to a real pattern in actual code; final whole-repo cleanup remains G04's check.

## Simplifications and limitations to explain

Keep the tool set small. Defer Spacelift. No cloud provisioning or paid account activation for a tooling rehearsal. A configured MCP does not prove authenticated access. Deleting stale artifacts improves clarity; it does not make missing functionality complete. Do not discard benchmark baselines needed for legitimate comparisons.

## Copyable planning prompt

```text
Plan L01 — Baseline, cleanup, and tool rehearsal only. This is an interview and planning session; do not implement code, delete artifacts, install tools, provision resources, or run a mutating workload. Writing agreed planning/glossary documents is permitted when the host mode allows it. Ask before expanding the topic.

Repository:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission

Read:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/README.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/rubric-map.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/evidence-guide.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/local/L01-baseline-cleanup-tools.md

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

L01 serves E59 (2 points). L07 owns the final narrative, M02, E60, and LLM A2. Later topics own cloud deployment and runtime proof.

### Cleanup and claims

Use the reviewed revision `0bcb2697eb09eff022217133580c4f5ee5b742fe` to recover the exact v1 inventory with `rtk proxy git ls-tree -r --name-only 0bcb2697eb09eff022217133580c4f5ee5b742fe -- tmp/edai2-plan/execution-v1`. Require 24 v1 entries and the five individually named paths in the inventory below. Review any mismatch, then remove only the listed files by name. Recover tracked originals from the reviewed revision in Git.

For the two ignored documents, copy to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/edai2-cleanup-quarantine-L01/<run-id>/` under their original relative paths. Verify SHA-256 matches before removing either source. Preserve other ignored data and runtime files, original evidence and historical completion records, benchmark baselines and optimized arms, unsuccessful comparisons, editable original diagrams, and `inspect-rubric.mjs`. G04 owns broader evidence pruning.

Before deleting, retain implementation references from the superseded plans:

- Section03 drift, labels, features and manifest contract → [current deliverable](../../../../deliverables/03_data_generator_improvement.md), [generator configuration](../../../../configs/generator/base.yaml), [sealed manifest](../../../../evidence/03_data_generator_improvement/section03_manifest.json) and [consumer contract](../../../../tests/contract/llm/test_section03_contract.py).
- RAG candidate lifecycle, retrieval and drift → [RAG orchestration](../../../../src/vina_bim_shop/orchestration/rag_index_pipeline.py), [LLM code](../../../../src/vina_bim_shop/llm/), and [historical completion records](../../../../evidence/04_2_llm_design/completion/).
- Final architecture and evidence packaging → [editable diagrams](../../../../architecture/diagrams/), [evidence QA scripts](../../../../scripts/qa/), and the [historical bundle index](../../../../evidence/04_2_llm_design/run_manifest.json). Review the original completion records for deployment and comparison results.

Remove the obsolete Markdown hash and path from the strict Section03 test, the Markdown entry from `tool.mutmut.also_copy` and its test assertion, and only the two Topic22 plan-text tests named in the baseline result below. Preserve Section03 schema, feature/label, integrity and read-only checks and mutation-suite selection. Update the LLM placeholder documentation assertion and preserve the classic ML exclusion.

Correct the four README/deliverable surfaces. Explain one official baseline with the same correctness requirements across local and cloud, and label test doubles, direct shortcuts and study-specific paths. L04/L06 own implementation consolidation. Repair active navigation and saved skill pointers. Preserve the historical bundle byte-for-byte except its README and regenerated integrity index.

| Claim | Supporting source | Limitation | Disposition | Next owner |
|---|---|---|---|---|
| LLM components exist | [retrieval, drift, coordinator, indexing, APIs and adapters](../../../../src/vina_bim_shop/llm/) | Source presence gives no current integration result | Replace the outdated placeholder | L03/L04/L06 |
| Historical retrieval reached generation | [smoke index](../../../../evidence/04_2_llm_design/rag/t27_smoke_index.json), [original run record](../../../../evidence/04_2_llm_design/completion/28-rag-inference-benchmarks.md) | Noncanonical 17-chunk, one-query index | Retain as historical smoke evidence | L03 |
| Five attempts counted as accepted | [HTTP results](../../../../evidence/04_2_llm_design/gateway/https_rate_limit.json) | HTTP 405 offers no successful authenticated chat result | Record exact statuses and retain the original | L04/L06 |
| Grafana panels were captured | [observability record](../../../../evidence/04_2_llm_design/completion/27-observability-https-jenkins-evidence.md) | Panels reading “No data” provide no sampled telemetry | Retain and qualify screenshots | L06/G03 |
| Vault status card was generated | [renderer](../../../../scripts/qa/render_vault_status.py), [original status source](../../../../evidence/04_2_llm_design/security/vault_status_source.json) | Explanatory card | Preserve original security results and label the card | L06/G03 |
| Jenkins verification jobs were green | [machine results](../../../../evidence/04_2_llm_design/cicd/jenkins_verification_jobs.json) | Tag verification lacks test, build and automatic deployment provenance | Keep results with their verification scope | L06/G02 |
| Trial teardown recorded scale-to-zero | [teardown result](../../../../evidence/04_2_llm_design/gke/teardown.json) | Complete destruction and residual billing were unverified | Keep the original result and qualify its scope | G01/G04 |

### Rehearsals

Use one timestamped directory beneath `evidence/L01/rehearsal/`. In the result below record revision, time with timezone, input identities, commands, observations, capture methods and limitations. Reopen native screenshots at normal size.

1. Record the Docker service state, then run `rtk proxy docker compose --profile lakehouse up -d minio minio-init` and `rtk proxy docker compose --profile lakehouse ps -a minio minio-init`. Require healthy MinIO and successful initialization. In the console at `http://localhost:9001`, use the evidence bucket and upload `evidence/01_data_generator/run_manifest.json` under `L01/<run-id>/`. Save the object view showing name, prefix and size as `01-minio-object.png`, keeping credentials out of the capture. Save the download as `downloaded-run_manifest.json` and the matching SHA-256 results as `minio-roundtrip.txt`. If L01 started MinIO, stop with `rtk proxy docker compose --profile lakehouse stop minio` after the rehearsal. The down wrapper removes volumes.
2. In a visible terminal at the repo root, run the following read-only query. Save its original output as `duckdb-query.txt` and capture as `02-duckdb-query.png`. Record the database hash and investigate divergence from the earlier `vina_bim_shop`, 1,800 orders and 688 feature rows.

   ```powershell
   rtk proxy .venv/Scripts/python.exe -c "import duckdb; c=duckdb.connect('data/gold/vina_bim_shop.duckdb', read_only=True); print('database_name,order_rows,feature_rows'); print(c.execute('SELECT current_database(), (SELECT count(*) FROM gold.fact_order), (SELECT count(*) FROM gold.feat_customer_90d)').fetchone()); c.close()"
   ```

3. In the existing VS Code Excalidraw editor, edit a copy of `architecture.excalidraw` named `mini-rehearsal.excalidraw` and title it “L01 rehearsal copy”. Duplicate and convert to `mini-roundtrip.excalidraw.svg` using the extension, then reopen, change the title to “L01 rehearsal reopened” and save. Inspect the rendered SVG and capture the reopened editable scene as `03-diagram-reopened.png`. Verify the two original architecture Excalidraw hashes.
4. Capture the existing adapter boundary in VS Code as `04-adapter-pattern.png`. [FeastRetrievalService](../../../../src/vina_bim_shop/llm/retrieval.py) calls the [FeastPort protocol](../../../../src/vina_bim_shop/llm/ports.py) to search and reload verified chunks. [FeastPostgresAdapter](../../../../src/vina_bim_shop/llm/adapters/feast_postgres.py) implements storage operations behind that boundary. The application can accept a test double at the same interface, and PostgreSQL details stay in the adapter. Label the capture as source documentation. Live Feast integration requires its own proof.

If agent interaction fails, the owner follows the same steps, captures with Win+Shift+S and reopens the saved images to verify readability. If a workload or export fails, record the failed step and exact next action. The overall result stays incomplete pending accepted proof. The rehearsal demonstrates the chosen local tooling and capture workflow.

### Verification

Run the following both before and after cleanup using the existing environment with study-mode overrides unset.

```powershell
rtk proxy .venv/Scripts/python.exe -m pytest -q tests/unit/test_deliverables_documentation.py tests/unit/test_root_readme_finalization.py tests/unit/test_repo_hygiene.py tests/unit/test_architecture_diagrams.py tests/unit/test_topic22_fourth_repair.py tests/contract/llm/test_section03_contract.py tests/unit/llm/test_quality_coverage.py::test_mutation_uses_only_the_authored_llm_quality_suites
```

After the bundle README edit, run:

```powershell
rtk proxy .venv/Scripts/python.exe scripts/qa/seal_evidence_bundle.py
rtk proxy .venv/Scripts/python.exe scripts/qa/verify_evidence_bundle.py
rtk proxy .venv/Scripts/python.exe scripts/qa/check_ui_manifest_links.py
rtk git diff --check
rtk git diff --name-status
```

Require bundle verification and zero `BAD` links. Compare the new index with the pre-edit index and confirm the README is the only changed original byte sequence. Require all four readable captures, original rehearsal outputs, the editable round trip, and passing checks. Link local proof to E59 and record the result once in the roadmap.

### Reviewed deletion inventory

Tracked paths, individually recoverable from the reviewed Git revision:

- `tmp/edai2-plan/execution-v1/00-master-session-prompts.md`
- `tmp/edai2-plan/execution-v1/final/32-documentation-rubric-finalization.md`
- `tmp/edai2-plan/execution-v1/local/00-workstation-toolchain-context-safety.md`
- `tmp/edai2-plan/execution-v1/local/01-section03-config-drift-sampler.md`
- `tmp/edai2-plan/execution-v1/local/02-section03-labels-psi-candidate-evidence.md`
- `tmp/edai2-plan/execution-v1/local/03-section03-dbt-gold-contracts.md`
- `tmp/edai2-plan/execution-v1/local/04-section03-spark-gold-parity.md`
- `tmp/edai2-plan/execution-v1/local/05-section03-airflow-datahub-governance.md`
- `tmp/edai2-plan/execution-v1/local/06-section03-docs-schema-finalizer.md`
- `tmp/edai2-plan/execution-v1/local/07-section03-canonical-runtime-promotion.md`
- `tmp/edai2-plan/execution-v1/local/08-edai2-prerequisite-contracts.md`
- `tmp/edai2-plan/execution-v1/local/09-rag-source-chunking-embeddings.md`
- `tmp/edai2-plan/execution-v1/local/10-rag-index-feast-airflow-datahub.md`
- `tmp/edai2-plan/execution-v1/local/11-retrieval-api-mcp-safety.md`
- `tmp/edai2-plan/execution-v1/local/12-section03-loader-drift-api-mcp.md`
- `tmp/edai2-plan/execution-v1/local/13-coordinator-inference-routing-telemetry.md`
- `tmp/edai2-plan/execution-v1/local/14-agent-security-registry-notebooks.md`
- `tmp/edai2-plan/execution-v1/local/15-evaluation-test-quality-load.md`
- `tmp/edai2-plan/execution-v1/local/16-images-jenkins-ci.md`
- `tmp/edai2-plan/execution-v1/local/17-terraform-vault-iac-static.md`
- `tmp/edai2-plan/execution-v1/local/18-platform-helm-kustomize.md`
- `tmp/edai2-plan/execution-v1/local/19-workload-charts-streaming-keda-experiments.md`
- `tmp/edai2-plan/execution-v1/local/20-observability-ingress-screenshot-contracts.md`
- `tmp/edai2-plan/execution-v1/local/21-kind-lean-preflight.md`
- `tmp/edai2-plan/03_data_generator_improvement.md`
- `tmp/edai2-plan/04.2_llm_design.md`
- `tmp/edai2-plan/CONTINUATION.md`
- `tmp/edai2-plan/.artifact-inspect/build-master.py`
- `tmp/edai2-plan/.artifact-inspect/validate-package.py`

Ignored duplicates, quarantine recovery:

- `docs/superpowers/plans/2026-10-17-topic26-cli-runners.md`
- `docs/superpowers/specs/2026-10-17-topic26-cli-runners-design.md`

The Topic26 duplicate plans point to the current [runner](../../../../scripts/llm/live_runner.py), [agent publication](../../../../scripts/llm/publish_agents.py), [release smoke](../../../../scripts/llm/smoke_release.py), [index build](../../../../scripts/llm/build_index.py), and [evidence capture](../../../../scripts/qa/capture_edai2_evidence.py) entry points. The [Topic26 completion record](../../../../evidence/04_2_llm_design/completion/26-keda-agent-ha-registry-rollbacks.md) retains historical results.

### Execution results

Baseline on 2026-11-23 (UTC+07:00), with the study-mode environment override unset: 137 passed, 2 failed, 1 dependency warning. Both failures referenced the same already absent v1 GCP brief: `test_authoritative_plan_exposes_only_fixed_private_plan_apply_interfaces` and `test_plan_inventory_consumes_the_exact_public_sanitized_authorization_artifact`.

### Cleanup result

Deleted the 29 tracked paths listed above. The two ignored duplicates were removed after verifying byte-identical copies in `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/edai2-cleanup-quarantine-L01/20261123T175449+0700/`.

- `docs/superpowers/plans/2026-10-17-topic26-cli-runners.md` matches its quarantine copy (SHA-256 `668c4a6d28c32e0d2b8d9efd0140960647cfdb5c3d254a4cee682c955b6bd9c6`).
- `docs/superpowers/specs/2026-10-17-topic26-cli-runners-design.md` matches its quarantine copy (SHA-256 `0ae2268aebef7b947eea59d70f091c76f3a85093c9b730e40db72f9d2a6ad981`).

### Local rehearsal result

Run `20261123T175449+0700`, 2026-11-23 17:54–18:07 UTC+07:00, on source revision `0bcb2697eb09eff022217133580c4f5ee5b742fe`. Used the commands and inputs above. Saved genuine window captures and reopened the three PNGs at normal size.

- **DuckDB.** The [original output](../../../../evidence/L01/rehearsal/20261123T175449+0700/duckdb-query.txt) and [native Windows Terminal capture](../../../../evidence/L01/rehearsal/20261123T175449+0700/02-duckdb-query.png) show `vina_bim_shop`, 1,800 orders and 688 feature rows. The read-only database SHA-256 before and after was `b0bb76a932bb1686259b332e50130fb70fb513cd6e1b6b731207c032ccb7b438`. The query demonstrates access to the local snapshot.
- **Editable diagram.** VS Code Excalidraw 3.9.3 saved the first title to the [scene copy](../../../../evidence/L01/rehearsal/20261123T175449+0700/mini-rehearsal.excalidraw). Opening the duplicate with the documented SVG suffix converted it to an SVG with embedded scene data. The [saved SVG](../../../../evidence/L01/rehearsal/20261123T175449+0700/mini-roundtrip.excalidraw.svg) retained “L01 rehearsal reopened” on reopening, as shown in the [native editor capture](../../../../evidence/L01/rehearsal/20261123T175449+0700/03-diagram-reopened.png). Original SHA-256 values matched before and after: `cd87b7141c691c078acc2ab2bc398a5bd6798f8642b753872e7e4c4ffcc08c65` for `architecture.excalidraw` and `81a618ae2b0152d3928fae10ee72f67995d654c7253b99a23d9eca6f99d3611f` for `detailed-architecture.excalidraw`.
- **E59 adapter documentation.** The [native VS Code capture](../../../../evidence/L01/rehearsal/20261123T175449+0700/04-adapter-pattern.png) shows [the retrieval factory](../../../../src/vina_bim_shop/llm/api/retrieval.py) supplying the concrete adapter to `FeastRetrievalService`. The separate, explicitly gated local preflight fake is visible in the same frame. This is source documentation.
- **MinIO.** Docker Desktop was stopped initially. After starting Docker Desktop (engine 29.7.2), `docker compose --profile lakehouse ps --status running --services` returned no running services. The agreed `up` command failed while fetching `minio/mc:RELEASE.2025-04-16T18-13-26Z`, and interrupted the server pull. Read-only manifest requests for both Docker Hub tags reported access denied and authentication required. The corresponding Quay tag lookups returned no manifest. Compose listed no MinIO or init container after the attempt. Docker Desktop was left running. The source manifest SHA-256 was `2de00686610932fec88b1643fa25dd610271ac3a914cb4d832147e9406407bb2`. Restore registry access to both pinned images or load verified copies into the local Docker engine, then retry the exact Compose startup and complete the console round trip in this run directory.

### Verification result

The agreed post-cleanup pytest selection reported **137 passed, 1 existing Starlette/TestClient dependency warning**. The historical bundle verifier accepted all 111 indexed files. All 24 linked UI evidence checks reported `OK`. The new manifest lists the same paths and external references. Comparison to the pre-edit index verified 110 byte-identical originals and only the authorized README change. The diff matched all 29 approved tracked deletions.

The bundle manifest retains its existing CRLF bytes under the repository's `-text` attribute. The diff passed `rtk proxy git -c core.whitespace=cr-at-eol diff --check`, which treats the retained CRLF carriage returns as line endings.

### MinIO recovery plan

Approved on 2026-11-26. Use verified local repackaging if trusted copies of both original images are unavailable.

On 2026-11-26, Docker was reachable on Linux x86-64. Neither original image was cached and neither service had a container. The Docker Hub repository API returned 404 for both image repositories. Anonymous checks for both exact Quay tags returned 401, so access is blocked and tag availability there is unconfirmed. The original Compose run failed during image acquisition, before health checks, bucket setup or console sign-in.

1. Use the original images if a trusted archive of both is available. Verify its provenance, digest and Linux architecture before loading it. The approved fallback, when trusted copies of both original images are unavailable, is to repackage the exact upstream Linux amd64 releases in local images with distinct tags. GitHub still serves both binaries and their published SHA-256 files. Check the downloaded bytes against those values, pin the base image and record the resulting image IDs. The server wrapper needs `minio` as its entrypoint and `curl` for the readiness check. The initializer wrapper needs `mc` and `/bin/sh` for the existing bucket script. [MinIO server release](https://github.com/minio/minio/releases/tag/RELEASE.2025-04-22T22-12-26Z) · [MinIO client release](https://github.com/minio/mc/releases/tag/RELEASE.2025-04-16T18-13-26Z)
2. For repackaged images, use a temporary Compose override. Use the local tags and replace both host port bindings with loopback-only bindings. The read-only Compose config check confirmed this override works with the included lakehouse file and preserves the server command and health-gated init service. Check the service state and resolved configuration, then use `up -d --pull never minio minio-init` with the same lakehouse profile and files. [Docker Compose override guidance](https://docs.docker.com/compose/how-tos/multiple-compose-files/include/#using-overrides-with-included-compose-files)
3. Require healthy MinIO and a successful initializer exit. Finish the existing [MinIO rehearsal](#rehearsals) under run `20261123T175449+0700`. Save the native console view, downloaded manifest and matching hashes. Record the retry time and image provenance, then stop only the rehearsal-started MinIO service. Treat the repackaged images as local rehearsal inputs and carry any shared baseline change to the later owner.

### MinIO recovery result

On 2026-11-26, the rehearsal resumed with the approved repackaging fallback. Docker had no cached original images and no running Compose services in the project. Both Linux amd64 binaries matched the GitHub release SHA-256 files. The local wrappers were built with Docker on Alpine 3.23, base digest `sha256:469c9ea410b9215eaee7976ba6c0639039b444be8e5d638f7abbada189971eb2`. The server wrapper included curl for the existing health check.

| Runtime | Upstream release and binary SHA-256 | Local image and inspected ID |
|---|---|---|
| MinIO server | `RELEASE.2025-04-22T22-12-26Z`, `53e2a2cb16c5366ea6fbbc479c19ddb4c6a0948273e752f740fb1fbf27bb817c` | `l01/minio:2025-04-22`, `sha256:65f64b01ddfd3397a5edb19f86ed3b64d437047cc37959277f68460b392a6842` |
| MinIO client | `RELEASE.2025-04-16T18-13-26Z`, `ac90da87a35641be5a0ac75d49de5161ddb47d629b5ba01261b0ae9e00aea15f` | `l01/mc:2025-04-16`, `sha256:687440dfa967dc6a20f0a443b9eed148d3cfa05d80d33e4e2409f8258503349e` |

A temporary overlay selected those wrapper tags and bound ports 9000 and 9001 to loopback. The existing lakehouse Compose configuration ran `up -d --pull never minio minio-init`. `ps -a` reported healthy MinIO and initializer exit code 0. Playwright Chromium captured the [native console object view](../../../../evidence/L01/rehearsal/20261123T175449+0700/01-minio-object.png) at reading size and [downloaded the manifest](../../../../evidence/L01/rehearsal/20261123T175449+0700/downloaded-run_manifest.json) from that console. The [round-trip record](../../../../evidence/L01/rehearsal/20261123T175449+0700/minio-roundtrip.txt) confirms 1,024 bytes and matching SHA-256 at 22:02:26 UTC+07:00. `docker compose stop minio` stopped the rehearsal-started server with the same overlay and preserved the volume.

The completed L01 check verified four readable native captures, the editable scene and SVG, the original diagram hashes, the exact 29 deletions, and the preserved historical bundle. The targeted suite passed 137 tests with one existing dependency warning. Bundle verification accepted 111 files and all 24 linked UI evidence checks. The repackaged images were used for this local capture rehearsal. The shared Compose image source remains a follow-up for L02.

### Excalidraw recommendation for L07

The L01 edit and SVG round trip passed with the installed VS Code extension. Use one native Excalidraw scene per L07 view and the existing editor to inspect and export it. Before drawing both views, have a future session draft one small slice from the agreed contracts, such as the analyst question through the coordinator to retrieved operational knowledge and a response. Verify arrow labels and endpoints, edit the reopened export and check the SVG and PNG at reading size. L01 verified a title edit and editable SVG, so fresh scene construction and matching PNG export are still to be verified. [L07 brief](L07-architecture-readiness.md) · [Excalidraw extension](https://github.com/excalidraw/excalidraw-vscode#edit-images)

Diagram Design reads Excalidraw scenes and redraws them as HTML/SVG with optional PNG export. It fits a separate presentation render if wanted later. The native Excalidraw scene remains the source for L07. [Diagram Design documentation](https://github.com/cathrynlavery/diagram-design#import-from-drawio-mermaid-excalidraw-or-plantuml)
