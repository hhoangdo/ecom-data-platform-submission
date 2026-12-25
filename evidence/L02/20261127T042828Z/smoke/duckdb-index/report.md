# DuckDB ART Index Benchmark

The benchmark database is an isolated copy of `gold.fact_order`; the canonical dbt database was read-only.

| Variant | Median ms | Result hash |
| --- | ---: | --- |
| Baseline | 1.392 | 9b03bc1e94360abeb6d4cc7b0da706cb1f2a82986f478667ae2214a0e80a82d2 |
| Indexed | 1.026 | 9b03bc1e94360abeb6d4cc7b0da706cb1f2a82986f478667ae2214a0e80a82d2 |

Observed scan types for baseline and indexed runs: {'baseline': ['Sequential Scan'], 'indexed': ['Index Scan']}.
Local timings are observed evidence and do not promise an index speedup.
