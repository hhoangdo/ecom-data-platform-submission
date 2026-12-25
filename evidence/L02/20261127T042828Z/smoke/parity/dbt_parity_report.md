# dbt Parity Report

Overall success: PASS

| Check | DuckDB | Spark/Trino | Delta | Success |
| --- | ---: | ---: | ---: | --- |
| dim_customer.row_count | 800 | 800 | 0 | PASS |
| dim_seller.row_count | 80 | 80 | 0 | PASS |
| dim_product.row_count | 600 | 600 | 0 | PASS |
| dim_product_price_history.row_count | 48 | 48 | 0 | PASS |
| dim_category.row_count | 20 | 20 | 0 | PASS |
| dim_date.row_count | 14 | 14 | 0 | PASS |
| dim_payment_method.row_count | 5 | 5 | 0 | PASS |
| dim_order_status.row_count | 2 | 2 | 0 | PASS |
| dim_shipment_status.row_count | 4 | 4 | 0 | PASS |
| dim_shipping_method.row_count | 5 | 5 | 0 | PASS |
| dim_promotion.row_count | 17 | 17 | 0 | PASS |
| bridge_product_category.row_count | 729 | 729 | 0 | PASS |
| fact_order.row_count | 1800 | 1800 | 0 | PASS |
| fact_order_item.row_count | 6691 | 6691 | 0 | PASS |
| fact_payment_attempt.row_count | 1800 | 1800 | 0 | PASS |
| fact_shipment.row_count | 1800 | 1800 | 0 | PASS |
| fact_inventory_snapshot.row_count | 1800 | 1800 | 0 | PASS |
| fact_promotion_application.row_count | 2089 | 2089 | 0 | PASS |
| obt_order_performance.row_count | 1800 | 1800 | 0 | PASS |
| agg_hourly_reconciled_kpi.row_count | 287 | 287 | 0 | PASS |
| feat_customer_90d.row_count | 799 | 799 | 0 | PASS |
| feat_stream_60m.row_count | 10 | 10 | 0 | PASS |
| feat_customer_unified.row_count | 799 | 799 | 0 | PASS |
| ml_customer_label.row_count | 799 | 799 | 0 | PASS |
| agg_feature_health_daily.row_count | 6 | 6 | 0 | PASS |
| feature_drift_alerts.row_count | 3 | 3 | 0 | PASS |
| ml_customer_purchase_training.row_count | 799 | 799 | 0 | PASS |
| fact_order.official_paid_revenue | 5974288811.0 | 5974288811.0 | 0.0 | PASS |
| fact_order.gross_merchandise_value | 6352535000.0 | 6352535000.0 | 0.0 | PASS |
| fact_order_item.estimated_cost | 4457879357.63 | 4457879357.63 | 0.0 | PASS |
| fact_order_item.estimated_margin | 1516409453.37 | 1516409453.37 | 0.0 | PASS |
| agg_hourly_reconciled_kpi.official_paid_revenue | 5974288811.0 | 5974288811.0 | 0.0 | PASS |
| ml_customer_label.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| ml_customer_purchase_training.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| agg_feature_health_daily.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| feature_drift_alerts.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| ml_customer_label.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| ml_customer_purchase_training.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| agg_feature_health_daily.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| feature_drift_alerts.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| ml_customer_label.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| ml_customer_purchase_training.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| agg_feature_health_daily.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |
| feature_drift_alerts.keyed_row_mismatch_count | 0 | 0 | 0 | PASS |

## Keyed comparison families

- generator_vs_dbt: 4/4 PASS
- generator_vs_spark: 4/4 PASS
- dbt_vs_spark: 4/4 PASS