# L03 RAG knowledge lifecycle evidence

On December 2, 2026, the local Airflow DAG `rag_index_pipeline` built and validated a candidate from three operational documents. The run used BGE on CPU, PostgreSQL with pgvector for ranking, Feast with Valkey for keyed lookups, and DataHub GMS for catalog publication and readback. The original Airflow run was `l03-20261202T102552Z`. All nine tasks succeeded. The final two tasks recorded that promotion was skipped. PostgreSQL recorded zero activation events and an empty active pointer. [Run receipt][receipt] · [Airflow task states][states] · [Final store state][final-store]

## E08 Local ingestion, retrieval, and persistence

| Expected | Observed | Original output and native view |
| --- | --- | --- |
| Parse the metric definition, data contract, and runbook, then prepare and store their candidate. | Three document versions produced four chunks and four 384-coordinate vectors. | [Sources][sources] · [Build report][build] · [Airflow graph][graph] · [Feast task log view][task-shot] · [Original task logs][task-logs] |
| Retrieve cited passages for the opening question, plus the category-specific definition and runbook queries. | All three checks passed. pgvector ranked the candidate and Feast returned the exact passages and citation hashes. The combined query returned the definition, runbook, and contract. | [Validation][validation] · [Original queries and responses][before] |
| Immediately read persisted data after a normal restart. | Restarted scoped PostgreSQL, Valkey, and Airflow. Before any rebuild or materialization, all four content and vector hashes, all three cited responses, and both customer lookup outcomes matched. Valkey ran with append-only persistence. | [Restart log][restart] · [Valkey persistence setting][aof] · [Before][before] · [After][after] · [Comparison][comparison] |
| Build an identical corpus and configuration again. | The build report was byte-identical. One index, four chunks, four embeddings, four memberships, and 11,996 customer snapshots remained before and after the repeat. | [Repeat Airflow states][repeat-states] · [Repeat build report][repeat-build] · [Counts before][repeat-before] · [Counts after][repeat-after] |
| Reject incomplete source inventories before indexing. | Airflow identified the omitted runbook on both attempts. `parse_sources` failed after its retry and the other eight tasks were marked `upstream_failed`. | [Native failed task][negative-shot] · [Final task states][negative-states] · [Original attempt 1][negative-first] · [Original attempt 2][negative-final] |
| Preserve eligible documents when one version expires. | The runbook-only revision produced a second candidate and retained three unchanged chunk IDs. At its exact expiry, the runbook-only query returned `no_matching_knowledge`. The combined query kept the eligible metric definition and contract. A separate pre-effective query set returned the same typed abstention for all three queries. | [Revision comparison][expiry] · [Responses at expiry][expiry-responses] · [Empty responses][empty] |

## E09 Local lineage, schema, and contracts

GMS returned the Airflow DataFlow and jobs, the source inventory and its hashes, the PostgreSQL chunk and embedding datasets, and the versioned Feast dataset. The DataHub Feast schema contains 11 columns. The dataset's Data Contract reported Passing for the same run, with `stored_identity`, `feast_readback`, and `cited_search` recorded as successful. The original run still passed catalog readback after restarting the scoped stores and after indexing the runbook revision. [Candidate publication][catalog-candidate] · [GMS readback and URNs][catalog] · [GMS after restart][catalog-after] · [GMS after a new revision][catalog-later] · [Source lineage view][source-lineage] · [Feast lineage view][lineage] · [Schema view][schema] · [Contract view][contract]

On December 3, 2026 (Asia/Saigon), the same Compose project resumed with DataHub initially stopped. Airflow run `l03-20261202T234722Z-datahub-recovery` used the original corpus and produced a byte-identical build report. The real DataHub endpoint was unavailable and `publish_candidate_governance` failed on attempt one. PostgreSQL still had an empty active pointer, zero activation events, and zero governance rows for the run. The earlier transport probe and its result remain available. [GMS unavailable][drill-unavailable] · [Failed Airflow attempt][drill-failed-log] · [Airflow failure view][drill-failed-shot] · [Store at failure][drill-failed-store] · [Earlier transport probe][transport]

DataHub returned HTTP 200 before Airflow’s scheduled retry. Attempt two succeeded and the run finished with all nine tasks successful. The six upstream tasks kept their original timestamps, attempt numbers, and outputs. Independent DataHub readback confirmed the same lineage, schema, contract, and three successful assertions for the recovery run. PostgreSQL recorded exactly one governance row with the same validation hash. The active pointer remained empty and the activation count stayed zero. [GMS restored][drill-health] · [Successful retry log][drill-retry] · [Airflow task states][drill-state] · [DataHub readback][drill-gms] · [Store after recovery][drill-store] · [Closeout verification][drill-verification]

## Activation and recovery after activation

The candidate is now the active index on this computer. The L06 run `l06-20261225T163515Z-activate` switched the empty pointer to it after the stored checks and the DataHub readback passed. [Active state](../evidence/L06/20261225T163515Z/a4-active-state.txt) · [Airflow results](../evidence/L06/20261225T163515Z/index/airflow/)

On December 26, 2026, the last step of that run was repeated with DataHub stopped, and then again with DataHub running.

| DataHub | Publish step | Active index |
| --- | --- | --- |
| Stopped | Failed, because DataHub could not be reached | Did not change |
| Running again | Succeeded, and DataHub returned the active record for the same run | Did not change |

Only the publish step ran again. The index was not rebuilt or activated a second time. [Both attempts and the pointer](../evidence/L03/20261226T064126Z/post-activation-retry.txt) · [Error](../evidence/L03/20261226T064126Z/failed-attempt-error.txt) · [DataHub record after the retry](../evidence/L03/20261226T064126Z/active-lineage-after-retry.json)

## L04 lookup handoff

| Interface | Key and result |
| --- | --- |
| Feast `customer_snapshot_lookup` | String `id` maps to `customer_id`. Returns `event_timestamp` and `created` as Feast `UnixTimestamp`, a string `manifest_sha256`, and the numeric features below. A missing ID returns null. A row bound to a different manifest raises a validation error. |
| Feast `rag_chunk_lookup` | String `index_version` and `chunk_id`. Strings `content`, `content_sha256`, `document_id`, `version`, `category`, and `source_path`. The string bounds `effective_from` and nullable `effective_to` represent UTC instants, with an exclusive end. `embedding` is `Array(Float32)` with 384 values. A missing direct key yields no row. A missing or mismatched Feast passage for a ranked citation fails integrity validation. |

The customer count fields use `Int64`: `f_customer_total_orders_90d`, `f_customer_distinct_categories_90d`, `f_stream_views_60m`, `f_stream_add_to_cart_60m`, `f_stream_checkout_started_60m`, and `f_stream_order_placed_60m`. The `Float64` fields are `f_customer_paid_revenue_90d`, `f_customer_avg_order_value_90d`, and `f_stream_cart_to_purchase_ratio_60m`. `CUS-BDG-00000004` returned two 90-day orders and 3,641,000 paid revenue with both cutoff timestamps at `2026-04-24T23:59:00Z`. `CUS-L02-UNKNOWN` returned null. The future-payment label stays in the training output. [Feast definitions][feast-def] · [Customer readback][after] · [Verified L02 manifest][l02-manifest] · [Verify-only response][l02-verify] · [Final selected and historical manifest hashes][l02-final]

The opening question returned the metric definition and the **Customer order frequency investigation runbook**. The definition counts valid placed orders once per order ID across seven UTC calendar days. Eligible failed-payment orders count, and customers with zero eligible orders stay in the fixed cohort. The runbook starts by checking the UTC baseline and comparison bounds, order eligibility, and cohort before examining PSI. [Metric citation and runbook passage][after] · [L02 boundary and date contract][l02-handoff]

| Verified runbook citation | Value |
| --- | --- |
| Index version | `rag-02c576560355c146a5012eb0260e3fb6df675cbc7cb2ce0e8d23e2ed13d00cb3` |
| Chunk ID | `6c82e0edbc01cfbd382ee5c58082ec75f812396495d2e4780c91e89fd8a7ecb0` |
| Content SHA-256 | `716b7a8095dc5b1425705e671dfcab7a5e1c8948e85767e149bb5742aeb8d392` |
| Document | `customer-order-frequency-runbook` version `1.0.0`, category `runbook`, effective from `2026-11-27T00:00:00Z`, open-ended |
| Source path | `data/knowledge/operations/customer-order-frequency-runbook.md` |

Treat eligible empty retrieval as `no_matching_knowledge`. A citation integrity error or a failed PostgreSQL or Feast dependency is an error and must stay distinguishable from an empty result. Direct test coverage exercises those mappings. The real candidate run demonstrated expiry, empty retrieval, and an unknown customer. L04 owns analyst responses, drift readiness and dates, and the Agent, MCP, and API acceptance proof. L02 daily health lives in `agg_feature_health_daily` and spans April 10 through May 1, 2026. April 30 PSI was 0.120527 against the April 10 baseline for 11,966 customers. This seven-day population measure and the individual 90-day snapshot answer different questions. [Retrieval error contract][errors] · [L02 daily health and boundary evidence][l02-handoff]

## G02 reproducibility handoff

- Build the Airflow `rag` image target and use the recorded run config and three Markdown snapshots. The build report contains the source, version, chunk, vector, and embedding-configuration digests. The run receipt identifies the checkout revision and dirty runtime file bytes. [Run configuration][config] · [Sources][sources] · [Build report][build] · [Run receipt][receipt] · [Image identities][images]
- Mount the verified `BAAI/bge-small-en-v1.5` revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. Use its pinned tokenizer, 400-token maximum, and 320-token stride (80-token overlap). Mount the selected Section03 data and model read-only and provide writable, separate handoff and evidence directories. [Model file digests][model] · [Index configuration][index-config] · [Verified Section03 manifest][l02-manifest]
- Use scoped pgvector PostgreSQL for ranking and the Feast SQL registry and source projections, Valkey with append-only persistence for the Feast online store, and DataHub GMS for catalog readback. Resolve the Feast chart's bundled ephemeral Redis and empty registry during deployment. Locally the Airflow UI is on `127.0.0.1:8082`, DataHub UI on `127.0.0.1:9002`, and GMS on `127.0.0.1:8087` or `datahub-gms:8080` inside Compose. [Compose configuration][compose] · [Feast connection configuration][feast-config] · [DataHub URNs][catalog]
- Promotion requires separate authorization, recorded candidate validation and DataHub readback, and compare-and-swap against the expected active index. Live retrieval works in the [L04 rehearsal](l04-drift-agents-evidence.md), and the retry after activation is shown above. G03 owns canonical cloud proof for E08–E09. [Activation plan][plan]

## Windows Terminal captures

The three Windows Terminal images use the saved Feast responses and the actual Airflow failure and store readback. [Feast before restart][terminal-before] · [Feast after restart][terminal-after] · [Governance failure readback][terminal-failure]

To reproduce the Feast views, render the original responses in a foreground terminal from the checkout root.

```powershell
$proof = (Resolve-Path 'evidence/L03/20261202T102552Z').Path
foreach ($phase in 'before', 'after') {
    $data = Get-Content "$proof/lookup-$phase.json" -Raw | ConvertFrom-Json
    $data.index_version
    $data.customers.known | Select-Object id, event_timestamp, f_customer_total_orders_90d
    $runbook = $data.cases[0].matches | Where-Object { $_.citation.category -eq 'runbook' }
    $runbook.citation | Select-Object source_path, version, chunk_id, content_sha256 | Format-List
    Read-Host "Capture the $phase lookup with Win+Shift+S, then press Enter"
}
Get-Content "$proof/recovery-20261202T234722Z/store-at-failure.json"
Get-Content "$proof/recovery-20261202T234722Z/airflow/publish_candidate_governance-failure-1.json"
```

The original JSON and logs remain the source for the reported observations.

[receipt]: ../evidence/L03/20261202T102552Z/run-manifest.json
[states]: ../evidence/L03/20261202T102552Z/airflow-final-states.json
[final-store]: ../evidence/L03/20261202T102552Z/final-store-state.json
[sources]: ../evidence/L03/20261202T102552Z/sources/
[build]: ../evidence/L03/20261202T102552Z/build-report.json
[graph]: ../evidence/L03/20261202T102552Z/shots/01-airflow-graph.png
[task-shot]: ../evidence/L03/20261202T102552Z/shots/02-airflow-task-logs.png
[task-logs]: ../evidence/L03/20261202T102552Z/airflow/task-logs/
[validation]: ../evidence/L03/20261202T102552Z/validation.json
[before]: ../evidence/L03/20261202T102552Z/lookup-before.json
[after]: ../evidence/L03/20261202T102552Z/lookup-after.json
[restart]: ../evidence/L03/20261202T102552Z/restart.log
[aof]: ../evidence/L03/20261202T102552Z/valkey-appendonly.txt
[comparison]: ../evidence/L03/20261202T102552Z/restart-comparison.json
[repeat-states]: ../evidence/L03/20261202T102552Z/repeat/task-states.json
[repeat-build]: ../evidence/L03/20261202T102552Z/repeat/build-report.json
[repeat-before]: ../evidence/L03/20261202T102552Z/row-counts-before-repeat.json
[repeat-after]: ../evidence/L03/20261202T102552Z/row-counts-after-repeat.json
[negative-shot]: ../evidence/L03/20261202T102552Z/shots/08-airflow-negative.png
[negative-states]: ../evidence/L03/20261202T102552Z/missing-source/final-states.json
[negative-first]: ../evidence/L03/20261202T102552Z/missing-source/task-logs/task_id=parse_sources/attempt=1.log
[negative-final]: ../evidence/L03/20261202T102552Z/missing-source/task-logs/task_id=parse_sources/attempt=2.log
[expiry]: ../evidence/L03/20261202T102552Z/expiring-source/comparison.json
[expiry-responses]: ../evidence/L03/20261202T102552Z/expiring-source/at-expiry.json
[empty]: ../evidence/L03/20261202T102552Z/lookup-empty.json
[catalog-candidate]: ../evidence/L03/20261202T102552Z/datahub/candidate.json
[catalog]: ../evidence/L03/20261202T102552Z/datahub/before-restart/readback.json
[catalog-after]: ../evidence/L03/20261202T102552Z/datahub/after-restart/readback.json
[catalog-later]: ../evidence/L03/20261202T102552Z/datahub/after-new-revision/readback.json
[source-lineage]: ../evidence/L03/20261202T102552Z/shots/05b-datahub-source-lineage.png
[lineage]: ../evidence/L03/20261202T102552Z/shots/05-datahub-lineage.png
[schema]: ../evidence/L03/20261202T102552Z/shots/06-datahub-schema.png
[contract]: ../evidence/L03/20261202T102552Z/shots/07b-datahub-contract-checks.png
[transport]: ../evidence/L03/20261202T102552Z/datahub/unreachable-endpoint.json
[drill-unavailable]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/gms-before.json
[drill-failed-log]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/first-attempt-logs/attempt=1.log
[drill-failed-shot]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/airflow-governance-failure.png
[drill-failed-store]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/store-at-failure.json
[drill-health]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/gms-after.json
[drill-retry]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/airflow-task-logs/task_id=publish_candidate_governance/attempt=2.log
[drill-state]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/airflow-recovered-state.json
[drill-gms]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/gms-verify/readback.json
[drill-store]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/store-after-retry.json
[drill-verification]: ../evidence/L03/20261202T102552Z/recovery-20261202T234722Z/closeout-verification.json
[terminal-before]: ../evidence/L03/20261202T102552Z/shots/03-feast-lookup.png
[terminal-after]: ../evidence/L03/20261202T102552Z/shots/04-feast-after-restart.png
[terminal-failure]: ../evidence/L03/20261202T102552Z/shots/09-failure-readback.png
[feast-def]: ../src/vina_bim_shop/llm/adapters/feast_online.py
[l02-manifest]: ../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json
[l02-verify]: ../evidence/L03/20261202T102552Z/section03-verify-only.json
[l02-final]: ../evidence/L03/20261202T102552Z/section03-final-hashes.json
[l02-handoff]: l02-mini-coursework-evidence.md
[errors]: ../src/vina_bim_shop/llm/retrieval.py
[config]: ../evidence/L03/20261202T102552Z/airflow-run-config.json
[images]: ../evidence/L03/20261202T102552Z/runtime-images.txt
[model]: ../evidence/L03/20261202T102552Z/model-sha256.json
[index-config]: ../src/vina_bim_shop/llm/indexing.py
[compose]: ../compose/rag.local.yml
[feast-config]: ../infra/feast/feature_store.yaml
[plan]: ../tmp/edai2-plan/execution-v2/local/L03-rag-knowledge-lifecycle.md
