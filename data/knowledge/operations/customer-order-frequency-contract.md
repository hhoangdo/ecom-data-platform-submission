---
document_id: customer-order-frequency-contract
category: data_contract
version: 1.0.0
effective_from: 2026-11-27T00:00:00Z
effective_to: null
---
# Customer order frequency data contract

Use `agg_feature_health_daily` for the monitored population distribution. The row identifies the monitoring date and baseline date, the seven-day feature, the customer count, the mean, PSI, and the drift status. The verified L02 bundle contains dates April 10 through May 1, 2026. Its source coverage ends May 1 at 23:59 UTC.

Use `feat_customer_unified` for an individual snapshot. The export maps `customer_id` to `id`. In the verified bundle, `event_timestamp` and `created` are both the cutoff, April 24, 2026 at 23:59 UTC. At that cutoff customer `CUS-BDG-00000004` has two 90-day orders, 3,641,000 in 90-day paid revenue, and zero 60-minute stream orders.

The future-payment label lives in the training output. Its window ends May 1, 2026 at 23:59 UTC. Customer snapshot lookups return the input features and their cutoff.

See the [verified manifest](../../../evidence/L02/20261127T042828Z/medium/rederived-v2/section03/section03_manifest.json) and [Trino readback](../../../evidence/L02/20261127T042828Z/medium/section03-handoff-trino.json).
