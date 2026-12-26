# Documentation

Start with [Architecture](architecture.md). It explains the whole project with two diagrams.

| Page | What it answers |
| --- | --- |
| [Architecture](architecture.md) | Which parts exist, how data and questions move, what is proven, and what the limits are |
| [Five key classes](llm-key-classes.md) | Which code runs when an analyst asks a question |
| [LLM design](../deliverables/04.2_llm_design.md) | Why the assistant is built this way |

## Mini-coursework

| Rubric area | Explanation | Results |
| --- | --- | --- |
| Data generators | [Generator](../deliverables/01_data_generator.md) · [Drift and labels](../deliverables/03_data_generator_improvement.md) | [L02 evidence](l02-mini-coursework-evidence.md) |
| Schema design | [Tables and data dictionary](../deliverables/02_schema_design.md) | [Schema evidence](../evidence/02_schema_design/) |
| Kafka and lakehouse | [Kafka](../deliverables/03_kafka_ingestion.md) · [Lakehouse](../deliverables/04_lakehouse.md) | [L02 evidence](l02-mini-coursework-evidence.md) |
| Spark and Flink | [Spark](../deliverables/05_spark_batch.md) · [Flink](../deliverables/06_flink_streaming.md) · [Data problems](../deliverables/11_solving_data_challenges.md) | [L02 evidence](l02-mini-coursework-evidence.md) |
| Serving | [Pinot](../deliverables/07_pinot_serving.md) · [DuckDB and dbt](../deliverables/10_duckdb_dbt_local_analytics.md) | [L02 evidence](l02-mini-coursework-evidence.md) |
| Airflow and data quality | [Airflow and Great Expectations](../deliverables/08_airflow_gx_orchestration.md) | [L02 evidence](l02-mini-coursework-evidence.md) |
| DataHub | [Governance](../deliverables/09_datahub_governance.md) | [L02 evidence](l02-mini-coursework-evidence.md) |
| Novel ideas | [Two ideas](../deliverables/12_novel_ideas.md) | [L02 evidence](l02-mini-coursework-evidence.md) |
| Every row in order | [Row index](../deliverables/13_mini_coursework_rubric_evidence.md) | [File check result](../evidence/final_integration/mini_coursework_rubric_manifest.json) |

## LLM coursework

| Rubric area | Results |
| --- | --- |
| Knowledge pipeline and search index | [L03 evidence](l03-rag-knowledge-evidence.md) |
| Drift service, agents, tools and chat | [L04 evidence](l04-drift-agents-evidence.md) |
| Tests, experiments and two novel ideas | [L05 evidence](l05-tests-experiments-evidence.md) |
| Deployment, pipelines, access and monitoring | [L06 evidence](l06-release-evidence.md), local checks only |

The [rubric map](../tmp/edai2-plan/execution-v2/rubric-map.md) lists every row, its points and its state. The [roadmap](../tmp/edai2-plan/execution-v2/README.md) shows the work that remains.
