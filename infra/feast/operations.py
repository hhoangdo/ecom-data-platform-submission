"""Feast definitions used by the Airflow operational knowledge pipeline."""

from vina_bim_shop.llm.adapters.feast_online import feature_objects

rag_entities, customer, rag_chunks, customer_snapshot, rag_chunk_lookup, customer_snapshot_lookup = feature_objects()
rag_index, rag_chunk = rag_entities
