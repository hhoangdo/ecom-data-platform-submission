ALTER TABLE edai2_rag_source DROP CONSTRAINT edai2_rag_source_source_path_key;
ALTER TABLE edai2_rag_candidate_version
    DROP CONSTRAINT edai2_rag_candidate_version_document_count_check,
    DROP CONSTRAINT edai2_rag_candidate_version_document_version_count_check,
    ADD CONSTRAINT edai2_rag_candidate_counts_check CHECK (
        (document_count = 8 AND document_version_count = 9)
        OR (document_count = 3 AND document_version_count = 3)
    ),
    ADD COLUMN embedding_config TEXT NOT NULL DEFAULT 'legacy';

ALTER TABLE edai2_rag_embedding
    ADD COLUMN embedding_config TEXT NOT NULL DEFAULT 'legacy',
    DROP CONSTRAINT edai2_rag_embedding_pkey,
    ADD PRIMARY KEY (chunk_id, embedding_config);

CREATE OR REPLACE VIEW edai2_rag_feast_document_feature AS
SELECT release.index_version, chunk.chunk_id, chunk.document_id, chunk.category,
       chunk.version, chunk.effective_from, chunk.effective_to, embedding.embedding,
       release.created_at AS event_timestamp
FROM edai2_rag_active_alias active
JOIN edai2_rag_candidate_version release ON release.index_version = active.index_version
JOIN edai2_rag_candidate_chunk member ON member.index_version = release.index_version
JOIN edai2_rag_chunk chunk ON chunk.chunk_id = member.chunk_id
JOIN edai2_rag_embedding embedding
  ON embedding.chunk_id = chunk.chunk_id AND embedding.embedding_config = release.embedding_config
WHERE active.alias_name = 'active';

CREATE VIEW edai2_rag_candidate_feature AS
SELECT release.index_version, chunk.chunk_id::text AS chunk_id, chunk.document_id,
       chunk.category, chunk.version, chunk.effective_from, chunk.effective_to,
       source.source_path, chunk.content, chunk.content_sha256::text,
       embedding.embedding::real[] AS embedding, embedding.embedding_sha256::text,
       release.created_at AS observed_at
FROM edai2_rag_candidate_version release
JOIN edai2_rag_candidate_chunk member ON member.index_version = release.index_version
JOIN edai2_rag_chunk chunk ON chunk.chunk_id = member.chunk_id
JOIN edai2_rag_source source ON source.source_sha256 = chunk.source_sha256
JOIN edai2_rag_embedding embedding
  ON embedding.chunk_id = chunk.chunk_id AND embedding.embedding_config = release.embedding_config
WHERE release.document_count = 3;

CREATE TABLE edai2_rag_customer_snapshot (
    id TEXT PRIMARY KEY,
    manifest_sha256 TEXT NOT NULL,
    event_timestamp TIMESTAMPTZ NOT NULL,
    created TIMESTAMPTZ NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    f_customer_total_orders_90d BIGINT NOT NULL,
    f_customer_paid_revenue_90d DOUBLE PRECISION NOT NULL,
    f_customer_avg_order_value_90d DOUBLE PRECISION NOT NULL,
    f_customer_distinct_categories_90d BIGINT NOT NULL,
    f_stream_views_60m BIGINT NOT NULL,
    f_stream_add_to_cart_60m BIGINT NOT NULL,
    f_stream_checkout_started_60m BIGINT NOT NULL,
    f_stream_order_placed_60m BIGINT NOT NULL,
    f_stream_cart_to_purchase_ratio_60m DOUBLE PRECISION NOT NULL
);

CREATE TABLE edai2_rag_governance (
    run_id TEXT PRIMARY KEY,
    index_version TEXT NOT NULL REFERENCES edai2_rag_candidate_version,
    validation_sha256 TEXT NOT NULL
);

CREATE TABLE edai2_rag_activation (
    run_id TEXT PRIMARY KEY REFERENCES edai2_rag_governance,
    index_version TEXT NOT NULL REFERENCES edai2_rag_candidate_version,
    previous_index_version TEXT REFERENCES edai2_rag_candidate_version
);

ALTER TABLE edai2_rag_active_alias
    ADD COLUMN activation_run_id TEXT REFERENCES edai2_rag_activation(run_id);
