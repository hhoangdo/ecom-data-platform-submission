# DuckDB ART Index Benchmark

The benchmark database is an isolated copy of `gold.fact_order`; the canonical dbt database was read-only.

| Variant | Median ms | Result hash |
| --- | ---: | --- |
| Baseline | 2.806 | 023af07d61318d4239e58cdfc1ed59b955d95a5329585f4421e0f2283f887991 |
| Indexed | 0.995 | 023af07d61318d4239e58cdfc1ed59b955d95a5329585f4421e0f2283f887991 |

Observed scan types for baseline and indexed runs: {'baseline': ['Sequential Scan'], 'indexed': ['Index Scan']}.
Local timings are observed evidence and do not promise an index speedup.
