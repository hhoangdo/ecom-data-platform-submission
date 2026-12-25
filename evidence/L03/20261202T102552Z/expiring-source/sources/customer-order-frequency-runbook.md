---
document_id: customer-order-frequency-runbook
category: runbook
version: 1.0.1
effective_from: 2026-11-27T00:00:00Z
effective_to: 2026-12-31T00:00:00Z
---
# Customer order frequency investigation runbook

1. Confirm the metric definition, source coverage, and the UTC bounds of the baseline and comparison. Check the placement and creation timestamps for orders around the window boundaries.
2. Confirm that both distributions use the same fixed customer cohort, including customers with zero eligible orders.
3. Compare the frequency buckets and the mean, then read the PSI and drift status in the daily health output. Investigate changes in order eligibility and source completeness before drawing a conclusion about the cause.

In the L02 example the April 10 baseline had 11,966 customers and 8,064 zero-order customers. The April 30 comparison had the same cohort size and 7,490 zero-order customers. PSI peaked at 0.120527 on April 30, a warning. It measures a change in the distribution. Use individual customer snapshots for context when the investigation calls for them.

See the [distribution readback](../../../evidence/L02/20261127T042828Z/medium/frequency-distributions.json) and [execution review](../../../tmp/edai2-plan/execution-v2/local/L02-mini-coursework-pipelines.md#execution-review-and-next-action).
