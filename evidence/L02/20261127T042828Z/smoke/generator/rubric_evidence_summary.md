# Section 01 Generator Rubric Evidence Summary

- Source configuration: `configs/generator/base.yaml`
- Generated mode: `smoke` scale, `14` history days, seed `42`.
- Approximate distinct counts use DuckDB `approx_count_distinct`; uniqueness ratios are capped at `1.0` because an approximate estimate can exceed its population.

## Row 5 - Offline Skew

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| HCMC and Ha Noi customer skew target | `0.45` | `0.45125` |
| City weights | `Ho Chi Minh City=0.27; Ha Noi=0.18; Da Nang=0.09; Hai Phong=0.07; Can Tho=0.07; Binh Duong=0.07; Dong Nai=0.06; Hue=0.05; Nha Trang=0.05; Other VN=0.09` | See customer-share metric above |
| Category weights | `FMCG=0.36; ELHA=0.3; Fashion=0.2; Home & Living=0.14` | `0.66` |

## Row 6 - Offline High Cardinality

| Entity | ID column | Row count | DuckDB approximate distinct count | Uniqueness ratio |
| --- | --- | ---: | ---: | ---: |
| customers | customer_id | 800 | 695 | 0.86875 |
| products | product_id | 600 | 629 | 1.00000 |
| orders | order_id | 1,800 | 1,572 | 0.87333 |
| events | event_id | 25,413 | 31,929 | 1.00000 |

## Row 7 - Offline Schema Evolution

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| Schema evolution cutoff ratio | `0.45` | `0.425` |
| Missing brand rate | `0.02` | `0.02833` |
| Missing shipping method rate | `0.03` | `0.03056` |

| Topic | Schema version | Event rows |
| --- | ---: | ---: |
| catalog_events | 1 | 2,564 |
| commerce_events | 1 | 17,713 |
| dead_letter_events | 1 | 4 |
| fulfillment_events | 1 | 5,131 |
| ops_events | 1 | 5 |

## Row 8 - Offline Duplicates

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| Offline order-item duplicate rate | `0.02` | `0.01949` |

## Row 9 - Offline Generator Configuration

| Profile | History days | Entity counts |
| --- | ---: | --- |
| smoke | 14 | customers=800; sellers=80; products=600; orders=1800; promotions=16 |
| medium | 60 | customers=12000; sellers=600; products=6000; orders=45000; promotions=80 |
| coursework | 90 | customers=50000; sellers=2500; products=30000; orders=150000; promotions=180 |

## Row 10 - Bronze Input Storage

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| Raw output root | `data/raw` | Parquet snapshots and Kafka topic JSONL are generated under this root |
| Kafka topic inputs | `catalog_events; commerce_events; fulfillment_events; ops_events; dead_letter_events` | dead_letter_events is the Bronze quarantine input |

## Row 11 - Streaming Burst

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| Burst windows | `12:00-12:20; 20:00-20:20` | `5` ops event rows |

## Row 12 - Streaming Late Arrivals

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| Late-arrival rate | `0.12` | `0.12524` |
| Late delay minutes | `5-45` | Measured through the late-arrival issue metric |
| Missing device type rate | `0.04` | `0.03976` |

## Row 13 - Streaming Duplicates

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| Streaming duplicate rate | `0.015` | `0.01471` |

## Row 14 - Streaming Generator Configuration

| Evidence | Configured value | Observed result |
| --- | --- | --- |
| Selected scale profile | `smoke` | `14` history days |
| Source configuration | `configs/generator/base.yaml` | All reported controls above are loaded from this YAML mapping |
