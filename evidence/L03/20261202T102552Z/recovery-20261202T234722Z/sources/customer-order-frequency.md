---
document_id: customer-order-frequency
category: metric_definition
version: 1.0.0
effective_from: 2026-11-27T00:00:00Z
effective_to: null
---
# Customer order frequency

The monitored feature `f_customer_order_frequency_7d` counts valid placed Gold orders for each customer over seven UTC calendar days. Count each order ID once. A placed order with a failed payment still counts when it meets the other eligibility rules.

Use the same customer cohort for the baseline and comparison. Include customers with a non-null customer ID who were created before midnight at the end of the baseline day. Record a zero for a cohort customer with no eligible order.

On April 30, 2026, include orders placed on or after April 24 at 00:00 UTC and before May 1 at 00:00 UTC. The order must also have been known before May 1 at 00:00 UTC, using its creation timestamp. An eligible failed-payment order at the opening boundary counts. An order placed at the closing boundary and an order first known one millisecond after the closing boundary are excluded.

See the [L02 feature contract](../../../tmp/edai2-plan/execution-v2/local/L02-mini-coursework-pipelines.md#feature-contracts-for-l03-l04-and-l06) and [boundary results](../../../evidence/L02/20261127T042828Z/medium/window-boundary-trino.json).
