# L07 — Architecture and cloud readiness

[Roadmap and status board](../README.md) · [Rubric map](../rubric-map.md) · [Evidence guide](../evidence-guide.md)

## Purpose and examples

Let the owner and instructor follow the complete platform without decoding a wall of components or conflicting milestone descriptions.

Examples: “Trace one generated order into a feature and then a drift answer” and “Show how a question reaches retrieved definitions and the model, and where the answer returns.”

## Expected output

An agreed rough whole-platform layout, editable and rendered final diagrams, reconciled README/detailed docs and five-class explanation, plus a staged local rehearsal and explicit cloud handoff checklist.

## Inspect before interviewing

All repository paths below are relative to `C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission`. Inspect the actual implementation, not only old plans.

- `architecture/diagrams/detailed-architecture.excalidraw`, `architecture/diagrams/platform_deployment/platform-architecture.puml`, `detailed-platform-architecture.puml` in that same directory.
- `README.md`, `deliverables/04.2_llm_design.md`, `docs/`, actual L02–L06 outputs and `evidence/04_2_llm_design/screenshots/whole_course_diagram.png`.
- Existing diagram source/render workflows. Check data paths, runtime boundaries, proposed-versus-implemented labels and source/render drift before drawing.
- Actual central classes under `src/vina_bim_shop/llm/`; do not invent classes merely to fill a documentation template.

**Rubric ownership:** M02 (10 points), E60 (1 point), plus unscored Sheet3 A2 documentation/whole-course diagram requirements. Each other topic owns its detailed evidence; L07 assembles the explanation, G04 validates the final release narrative.

**Reference reading:** under `C:/Users/hhoangdo/Documents/Personal Projects/GitHub Repo/RecSys-MLops`: `docs/pngs/full_flow.png`, `final_llm_4k.png`, `overview.png`, the reference README and `docs/submission/rubric-final-coursework-(final-llm)/repository_design.md`. These are files, not directories. Prioritize readability over the giant overview export's dimensions.. Follow its evidence discipline and stated limitations; do not copy unrelated infrastructure.

## Dependencies and boundary

Rough layout can start after L03/L04's story/interfaces are agreed. Final local readiness requires L02–L06 acceptance or an explicit owner-approved scope/score change. G01 must not begin while unresolved local implementation problems are merely labelled cloud work.

## Decisions for the grill-with-docs interview

- Which 10–15 top-level blocks tell the whole story without hiding deployable units? Where do stores/SDKs/agents/controllers belong?
- Which two paths show preparation/indexing and analyst question → agent → tool/model → response? What data actually crosses each arrow?
- What belongs in the separate LLM deployment companion rather than cluttering the main overview? Preserve the existing mini-coursework view.
- Which editable source/export workflow passed L01's rehearsal? How do rough layout review and later icon polish avoid duplicated unsynchronized diagrams?
- Which five actual classes best explain the system, and which limitations must the owner be able to explain in the presentation?

These are interview questions, not preselected implementation requirements. Present the actual alternatives and score consequences, recommend a feasible answer, and wait for the owner's decisions.

## Acceptance criteria

- [x] Rough whole-platform composition is reviewed before adding logos. It connects data/features to actual agents/RAG, shows the analyst and response, and keeps CI/evidence off the application path.
- [x] Existing mini Excalidraw is preserved. The whole-platform overview and focused LLM deployment view have one editable source each and readable matching PNG/SVG exports.
- [x] Main overview uses meaningful labelled data arrows and only line styles that actually appear; proposed components are explicitly distinguished from verified implementation.
- [x] Root README truthfully explains both data and LLM work with TOC, structure and links to detailed annotated evidence under docs/. Obsolete out-of-scope LLM claims are reconciled.
- [x] Five real classes have responsibilities/interfaces linked to source; relevant module/class/function docstrings are checked without an unrelated code-wide rewrite.
- [x] Staged local commands reproduce the agreed outputs within machine resources. Record actual results and separate normal G03 runtime measurements from unresolved local implementation defects.
- [x] G01 handoff lists exact source/image/config/data/index inputs, required quotas/resources, remaining cloud-only checks and human account/domain/login actions. No claim that the entire platform has run in the cloud.

## Simplifications and limitations to explain

Architecture diagrams are explanatory artifacts, not runtime screenshots. A Feast SDK is not a separately deployed service. Do not copy every reference component or reproduce its 14k-pixel canvas. Keep cluster pools/routes/benchmark sequences in focused views. L07's readiness checklist is a handoff result; the only topic-status board remains the root roadmap.

## Copyable planning prompt

```text
Plan L07 — Architecture and cloud readiness only. This is an interview and planning session; do not implement code, delete artifacts, install tools, provision resources, or run a mutating workload. Writing agreed planning/glossary documents is permitted when the host mode allows it. Ask before expanding the topic.

Repository:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission

Read:
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/README.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/rubric-map.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/evidence-guide.md
C:/Users/hhoangdo/Documents/Personal Projects/FSDS/ecom-data-platform-submission/tmp/edai2-plan/execution-v2/local/L07-architecture-readiness.md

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

Agreed and approved for local execution on 2026-12-26.

### Context

The platform is built and tested locally, but no picture or page explains it as a whole. The root README covers only the data platform, `deliverables/04.2_llm_design.md` is 13 lines, and two PlantUML diagrams show parts we removed (Langfuse, Vault, an old model). L07 fixes this and then hands G01 a checklist, so paid cloud time isn't spent on local problems.

**Marks:** M02 (10), E60 (1), Sheet3 A2 (0). None is claimed until G04's final review.

### Agreed decisions

| Topic | Decision |
|---|---|
| Runtime areas | Two: data platform (Docker Compose, local) and assistant (Kubernetes, "tested locally, cloud pending") |
| Main diagram | 15 named boxes and two numbered, coloured flows: data and analyst |
| Feature files | Drawn as they work: the generator writes them. Spark calculates the same values and checks they match |
| LLM deployment view | Three numbered flows: analyst, knowledge index, developer. Supporting services at the side |
| Feature stream | Only in the LLM view, labelled "test events only" |
| Drawing | One Excalidraw file per diagram, exported to SVG and PNG. Plain boxes are reviewed before icons |
| Old diagrams | Delete the two files in `architecture/diagrams/platform_deployment/`. Keep the mini Excalidraw files and `whole_course_diagram.png` |
| Documents | New pages in `docs/`, with an index that also links `deliverables/`. Nothing moves |
| Five classes | `RagIndexPipeline`, `FeastRetrievalService`, `DriftDetectionService`, `CommerceAgentCoordinator`, `KagentHttpTransport` |
| Docstrings | All public code under `src/vina_bim_shop`: about 370 functions and classes, and about 70 files |
| "45 Satisfied" | Keep it, with "45 rows pass the file check. This is not a grade." |
| Rehearsal | README quick path, offline tests and four live chat questions |

**My defaults, open to change:** the file names below, one new glossary term, and redrawing the two old schema pictures with PlantUML in Docker. That needs one image download and sends nothing to an outside server.

### Steps

#### 1. Record the plan
- Replace the final section of `tmp/edai2-plan/execution-v2/local/L07-architecture-readiness.md` with this plan. Set L07 to **In progress** in the roadmap README.
- Add to `CONTEXT.md`: **Verified feature files**: customer features, labels and daily health values that a second, separate calculation has confirmed.

#### 2. Test the export, then draw the rough boxes
- Draw a small slice: analyst, chat service, answer. Export SVG and PNG from the VS Code Excalidraw extension, reopen both and check the text. L01 did not test PNG export. If it fails, export the PNG from the SVG in a local browser with Playwright.
- Draw `architecture/diagrams/platform-overview.excalidraw` and `architecture/diagrams/llm-deployment.excalidraw` as plain boxes.
- **Stop for your review. No icons before you approve.**

**Main diagram**

| Flow | Numbered arrows |
|---|---|
| Data | Generator → Kafka (events) and MinIO (snapshots). Kafka → MinIO (replay logs, through Kafka Connect). MinIO ↔ Spark (Bronze in, Gold out). MinIO → Trino (Gold tables). Kafka ↔ Flink (events in, metrics out). Kafka → Pinot (metrics). Generator → stores (verified feature files). Spark → feature files (match check) |
| Analyst | Question → chat → gateway → coordinator → specialist agent → tool service → stores. The original tool reply returns to the chat service, which checks it and answers. Agents reach the model through the gateway |

Airflow → stores (passages and vectors) and the DataHub metadata arrows are thin side arrows. The cloud release has its own Airflow and DataHub, shown in the LLM view.

**LLM view**

| Flow | Numbered arrows |
|---|---|
| Analyst | Login and rate limit → chat → gateway → agents → tools → stores → verified answer |
| Knowledge | Documents → Airflow RAG job → PostgreSQL and Valkey → DataHub |
| Developer | Git push → Jenkins VM → Artifact Registry → GKE → release check or rollback |

Check every arrow against the code or config before drawing it: `infra/agentgateway/edai2/`, `infra/ingress/edai2/ingresses.yaml`, `infra/helm/edai2/releases.yaml`, `adapters/kagent.py`. SDKs such as Feast appear in arrow labels, never as boxes.

#### 3. Finish the diagrams
- After approval, add icons in the same files. Export matching SVG and PNG files.
- Delete the two old PlantUML files. Update `architecture/diagrams/README.md` and keep the phrases its test requires.
- Redraw `architecture/diagrams/erd/physical_gold_model.png` and `evidence/02_schema_design/screenshots/schema_design.png` from their current sources. Check that `dim_product_price_history` is visible. If a manifest records the old picture's hash, update it with its own script.

#### 4. Docstrings
- Add one short, specific line to each public function, class and file that has none.
- **Do not edit existing docstrings on the MCP tools or the API request and response models.** The model reads that text, so changing it can change agent behavior.
- Correct an existing docstring only if it is false and the model never sees it. Example: `DatahubIndexCatalogAdapter` says "test doubles only", but L03 used it with real DataHub.
- Add one test to `tests/unit/test_public_documentation_audit.py` that fails when a public item or file has no docstring.
- Prove that behavior is unchanged: compare each file's syntax tree before and after with docstrings removed, and compare both MCP tool schemas. Both must be identical.

#### 5. Pages

| File | Content |
|---|---|
| `docs/README.md` (new) | Index of `docs/` and `deliverables/` by rubric area |
| `docs/architecture.md` (new) | Both diagrams, each flow in words, the six limitations, and a table of what is proven locally and what waits for the cloud |
| `docs/llm-key-classes.md` (new) | Each class's job, main methods, inputs and outputs, and source link |
| `README.md` | Both halves of the project, new main diagram, contents list, repo structure, assistant quick start, limitations, file-check wording. Keep the links and phrases its tests require |
| `deliverables/04.2_llm_design.md` | Current design in short form, with links to the pages above |

**Six limitations:** the data platform runs only locally; the generator writes the feature files and Spark checks them; no real source feeds the feature stream; the model answers one question at a time; drift shows a change, not its cause; one zone and one operator are not full high availability.

Then rebuild the coverage file and the rubric manifest, because the manifest stores the README's hash.

#### 6. Rehearsal
Save everything in `evidence/L07/<UTC-run-id>/`: commit, commands, output and versions.

**Stage 1. No services.** Use run-local paths, and never `--clean`, so your existing data stays.
```powershell
$python = '.venv/Scripts/python.exe'
& $python scripts/generate/run_generator.py --scale smoke --mode full --seed 42 --raw-root "$work/raw" --evidence-root "$work/evidence"
$env:VBS_DBT_DUCKDB_PATH = "$work/smoke.duckdb"
& .venv/Scripts/dbt.exe build --project-dir infra/analytics/dbt --profiles-dir infra/analytics/dbt --target-path "$work/dbt-target" --vars "{raw_root: $work/raw}"
```
Run the full offline test suite in the same seven parts as `evidence/L05/20261226T064819Z/`, a few at a time. Leave out `live_mcp` and `live_l05_citation_partial`.

**Stage 2. Live chat, after stage 1 has finished.**
1. Start the existing `edai2-l06-model` container, then `rag-postgres`, `rag-valkey`, `rag-retrieval` and `rag-drift` with the L04 brief's Compose command.
2. Run `scripts/kind/run_l06_local.ps1 -Phase Start`, then `-Phase Verify`, with `-Kubeconfig tmp/l06/kubeconfig -Context kind-edai2-l06`.
3. Start the chat service and send the four questions from the L04 brief, section 3 onward.
4. Stop everything again. Remove no container or volume.

| Question | Expected |
|---|---|
| Knowledge | Definition and runbook, both cited |
| Drift | PSI 0.120527 on April 30, 11,966 customers, and the customer snapshot |
| Combined | Both parts verified |
| Clarification | Asks for the dates |

#### 7. G01 handoff and close
- Add the checklist to the L07 brief. Link L06's G01 to G03 handoffs instead of copying them.
- **Exact inputs:** commit, six images and their Dockerfiles, model and embedding revisions, feature file hash `3d686f3b…b6c53`, index `rag-02c57656…`, and the config files to fill in.
- **Resources:** N2 and E2 quotas, node pools, Jenkins VM, reserved address, and the limits in `configs/gke/cost_envelope.yaml`.
- **Your actions:** choose a funded project, log in, accept the spending limit and shutdown time.
- **Cloud-only checks:** by rubric row, with the topic that owns each.
- **Open decision for G03:** how to correct the E05 check, because many answers stop at 128 tokens.
- Update the rubric map links and the roadmap board. Set L07 to **Done** only if every check below passes.

### If something fails

| Problem | Action |
|---|---|
| A diagram arrow has no matching code or config | Remove it or label it "planned" |
| A syntax tree or tool schema changed | Undo that file's edit |
| A chat question times out | Save the result, then retry once. L06 saw this when memory was low. If it fails again, L07 stays open |
| A hanging question after restart | Check for old Valkey addresses and old worker records, as described in the L06 brief |
| The change breaks a test | Fix the change. Do not weaken the test |

### Verification

1. `pytest` passes for the README, diagram, deliverables and documentation tests, and then for the full offline suite.
2. `scripts/qa/audit_public_documentation.py --output evidence/final_integration/public_documentation_coverage.json` reports 100%. The new docstring test passes.
3. `scripts/qa/build_mini_coursework_rubric_manifest.py --verify --manifest evidence/final_integration/mini_coursework_rubric_manifest.json` passes.
4. A link check finds no broken relative link in the README, `docs/` or `deliverables/`.
5. Both diagrams are readable at README width. SVG, PNG and source show the same boxes and arrows.
6. The four live answers match the table above.
7. A search finds no Langfuse, Vault or `Qwen2.5-0.5B` in current docs or diagrams, except where marked historical.

**Screenshots:** one of the open README with the main diagram, and one of the key-classes page. If I can't capture them, open each file in VS Code preview, press Win+Shift+S and save to `evidence/L07/<UTC-run-id>/shots/`.

### Limits and permissions

- L07 proves local readiness only. G01 to G03 own all cloud proof.
- L05's coverage and mutation results stay valid only if the syntax tree check passes. L07 does not rerun mutation testing.
- Approving this plan allows the local file changes, the two deletions, the PlantUML image download, starting and stopping the existing local services, and small local commits. It does not allow a push, a cloud action or a Jenkins run.

### Result

L07 finished on 2026-12-26. All seven checks under [Verification](#verification) pass. [Rehearsal results](../../../../evidence/L07/20261226T085928Z/README.md)

| Item | Result |
| --- | --- |
| Diagrams | [Whole platform](../../../../architecture/diagrams/platform-overview.svg) and [LLM deployment](../../../../architecture/diagrams/llm-deployment.svg), each with one source file |
| Pages | [Architecture](../../../../docs/architecture.md), [five key classes](../../../../docs/llm-key-classes.md), [index](../../../../docs/README.md) and the root README |
| Docstrings | 450 missing ones added, and 13 false or outdated ones corrected. Code without docstrings is identical, and so are both MCP tool descriptions |
| Schema pictures | Both show `dim_product_price_history` |
| Change to the plan | The README's dbt command failed in the rehearsal, so the README, the Makefile and two deliverables now use the working one |

These possible faults came from reading the code. L07 did not test or change them.

| Place | Possible fault |
| --- | --- |
| `kafka` topic setup in the `gke-rpk` mode | The readback needs `retention_ms`, which some topics do not define. Check this before G02 creates topics |
| `orchestration` feature check, outside strict mode | It compares dates with placeholder values, so any training row would fail |
| `flink` commerce job | Correction numbers are kept in memory, so a job restart can send a correction as a new metric |
| `datahub_lineage/spark_lineage.py` | Silver tables get the tag `bronze`, and some Gold tables get `silver` |
| `llm/adapters/direct.py` | The search time it reports is the model call's time. The live chat path does not use this adapter |

### Handoff to G01

G01 can start its interview with this list. The steps and settings are in the [L06 handoffs for G01, G02 and G03](L06-release-preparation.md#handoffs).

#### Exact inputs

| Input | Value |
| --- | --- |
| Code | The last commit of branch `chore/edai2-final-cleanup` when G01 starts. The branch was pushed on 2026-12-26. Jenkins can read only pushed commits, so push again after later changes |
| RAG index image | `infra/orchestration/airflow/Dockerfile`, target `rag` |
| Five service images | `containers/edai2/Dockerfile`, targets `retrieval_agent`, `drift_agent`, `coordinator`, `feast_offline_writer` and `feast_online_writer` |
| Model server image | `ghcr.io/llm-d/llm-d-cpu:v0.7.0` |
| Models and revisions | [models.yaml](../../../../configs/llm/models.yaml): main, comparison and embedding |
| Verified feature files | [Manifest](../../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json), SHA-256 `3d686f3bfbf4cbf8148dbf5ab5f2fa72b64900b3581e0dde5922cc92b34b6c53` |
| Index to reproduce | `rag-02c576560355c146a5012eb0260e3fb6df675cbc7cb2ce0e8d23e2ed13d00cb3` |
| Terraform values | Copies of [terraform.tfvars.example](../../../../infra/terraform/edai2/terraform.tfvars.example) and [backend.hcl.example](../../../../infra/terraform/edai2/backend.hcl.example) |
| Release values | Copy of [release-inputs.example.json](../../../../configs/gke/release-inputs.example.json), filled from the Terraform outputs |

Local image IDs are not cloud inputs. Jenkins builds the images again and records their digests.

#### Local computer after the cleanup

On 2026-12-26 the owner removed the local assistant to free disk space. All Docker containers, volumes and images are gone, and so are the unpacked models in `tmp/l06/models`. The offline tests and the strict release render still pass.

| Item | State |
| --- | --- |
| Model archives for G02, `tmp/l06/model-cache` | Kept. All four match the manifest |
| Chart cache, `tmp/l06/charts` | Kept. The render and the tests need it |
| Original L02 data | Kept on D: until G04 ends |
| Old Docker volumes and two database dumps | Saved in `D:/vina-bim-shop-local-backup` |
| Local assistant | To use it again, repeat [Part A of the L06 brief](L06-release-preparation.md#part-a-local-agent-runtime). The model archives save the model download |
| Ansible | Not installed in WSL Ubuntu. G02 needs it for the Jenkins VM |

#### Resources

| Resource | Amount |
| --- | --- |
| Agents pool | `n2-standard-8`, Ice Lake, 0 to 2 nodes. Needs N2 quota for 16 CPUs |
| Tools pool | `e2-highmem-4`, 0 to 2 nodes. Needs E2 quota for 8 CPUs |
| Jenkins VM | `e2-standard-4`, without a public address. Needs 4 more E2 CPUs |
| Network | One reserved public address |
| Limits | [cost_envelope.yaml](../../../../configs/gke/cost_envelope.yaml): 240 USD budget, 180 USD forecast, 150 hours for each pool and for Jenkins, 24 hours of public access, 6 hours for each session |

A budget alert sends a message. It does not stop the spending.

#### Owner actions

1. Choose a project with working billing, and log in to `gcloud` with that account.
2. Ask Google for N2 quota early. A new project often starts too low.
3. Accept or change the spending limit and the shutdown time for each session.
4. Done on 2026-12-26: approve a push of this branch.

No domain purchase is needed. The addresses use `sslip.io`.

#### Checks that need the cloud

| Rubric rows | What to prove | Topic |
| --- | --- | --- |
| E48 | Terraform creates the resources | G01 |
| E49 | Ansible sets up the Jenkins VM, and a second run changes nothing | G02 |
| E35–E40 | Six real Jenkins jobs, each with a failed release that returns to the old version | G02, captured in G03 |
| E03, E04, E06, E07 | Model server, gateway settings and agent registry run on GKE | G02, captured in G03 |
| E12–E15, E18–E21, E24, E25 | Updates, scaling, sandbox limits and registry entries | G03 |
| E08–E11, E16, E17, E22, E23 | The local behavior again, on the deployed release | G03 |
| E41–E47 | Seven web addresses with login, HTTPS and a rate limit | G03 |
| E50–E55 | Dashboards, logs and traces from real questions | G03 |
| E58 | A service uses a secret from Secret Manager | G03 |
| E05, E26, E31, E56, E57 | Speed, startup, load and A/B results | G03 |

#### Open decision for G03

**E05 quality check.** Many answers stop at the 128-token limit, so the check cannot tell whether the faster setting changed the quality. Before the full run, G03 must either raise the limit or compare something other than exact quotes. A higher limit makes each request slower.
