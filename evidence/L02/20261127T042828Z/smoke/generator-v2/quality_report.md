# Section 01 Data Generator Quality Report

## Run Context

- Platform: `vina-bim-shop`
- Scale: `smoke`
- History days: `14`
- Seed: `42`

## Row Counts

- `bad_snapshots`: 4 rows
- `customers`: 800 rows
- `inventory_snapshots`: 1,800 rows
- `order_items`: 6,824 rows
- `orders`: 1,800 rows
- `payments`: 1,800 rows
- `product_category_map`: 729 rows
- `products`: 600 rows
- `promotions`: 16 rows
- `sellers`: 80 rows
- `shipments`: 1,800 rows
- `kafka_topics`: 25,417 rows

## Quality Metrics

- `hcmc_hanoi_customer_share`: 0.45125
- `fmcg_elha_product_share`: 0.66
- `missing_brand_rate`: 0.02833
- `missing_shipping_method_rate`: 0.03056
- `order_session_link_rate`: 1.0
- `offline_order_item_duplicate_rate`: 0.01949
- `issue_order_items_exact_duplicate_payload`: 0.01949
- `issue_products_missing_brand`: 0.02833
- `issue_orders_missing_shipping_method`: 0.03056
- `issue_products_schema_evolution_category_attributes`: 0.425
- `issue_bad_snapshots_invalid_json`: 0.25
- `issue_bad_snapshots_invalid_timestamp`: 0.25
- `issue_bad_snapshots_missing_required_key`: 0.25
- `issue_bad_snapshots_unknown_schema_version`: 0.25
- `issue_commerce_events_exact_duplicate_event_payload`: 0.01471
- `issue_commerce_events_missing_device_type`: 0.03976
- `issue_commerce_events_late_arrival`: 0.12524
- `issue_dead_letter_events_invalid_json`: 0.25
- `issue_dead_letter_events_invalid_timestamp`: 0.25
- `issue_dead_letter_events_missing_required_key`: 0.25
- `issue_dead_letter_events_unknown_schema_version`: 0.25

## Kafka Topic Row Counts

- `catalog_events`: 2,564 events
- `commerce_events`: 17,713 events
- `dead_letter_events`: 4 events
- `fulfillment_events`: 5,131 events
- `ops_events`: 5 events

## Schema Version Summary

- `catalog_events` schema `1`: 2,564 events
- `commerce_events` schema `1`: 17,713 events
- `dead_letter_events` schema `1`: 4 events
- `fulfillment_events` schema `1`: 5,131 events
- `ops_events` schema `1`: 5 events

## Issue Manifest Summary

- `order_items` / `exact_duplicate_payload`: 133 rows, observed rate 0.01949
- `products` / `missing_brand`: 17 rows, observed rate 0.02833
- `orders` / `missing_shipping_method`: 55 rows, observed rate 0.03056
- `products` / `schema_evolution_category_attributes`: 255 rows, observed rate 0.425
- `bad_snapshots` / `invalid_json`: 1 rows, observed rate 0.25
- `bad_snapshots` / `invalid_timestamp`: 1 rows, observed rate 0.25
- `bad_snapshots` / `missing_required_key`: 1 rows, observed rate 0.25
- `bad_snapshots` / `unknown_schema_version`: 1 rows, observed rate 0.25
- `commerce_events` / `exact_duplicate_event_payload`: 185 rows, observed rate 0.01471
- `commerce_events` / `missing_device_type`: 500 rows, observed rate 0.03976
- `commerce_events` / `late_arrival`: 1,575 rows, observed rate 0.12524
- `dead_letter_events` / `invalid_json`: 1 rows, observed rate 0.25
- `dead_letter_events` / `invalid_timestamp`: 1 rows, observed rate 0.25
- `dead_letter_events` / `missing_required_key`: 1 rows, observed rate 0.25
- `dead_letter_events` / `unknown_schema_version`: 1 rows, observed rate 0.25

## Rubric Evidence

- Consolidated rows 5-14 evidence: [rubric_evidence_summary.md](rubric_evidence_summary.md)
