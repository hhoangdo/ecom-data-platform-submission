CREATE TABLE IF NOT EXISTS edai2_feature_outbox (
    consumer_group TEXT NOT NULL,
    event_id TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (consumer_group, event_id)
);

CREATE TABLE IF NOT EXISTS edai2_feature_dedup (
    consumer_group TEXT NOT NULL,
    event_id TEXT NOT NULL,
    acknowledged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (consumer_group, event_id)
);

CREATE TABLE IF NOT EXISTS edai2_consumer_checkpoints (
    consumer_group TEXT NOT NULL,
    source_topic TEXT NOT NULL,
    source_partition INTEGER NOT NULL CHECK (source_partition >= 0),
    source_offset BIGINT NOT NULL CHECK (source_offset >= 0),
    acknowledged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (consumer_group, source_topic, source_partition)
);

-- The offline destination. Every event stays, so Feast can read the value known at any past time.
CREATE TABLE IF NOT EXISTS edai2_customer_feature_update (
    event_id TEXT PRIMARY KEY,
    manifest_sha256 TEXT NOT NULL,
    id TEXT NOT NULL,
    feature_name TEXT NOT NULL,
    event_timestamp TIMESTAMPTZ NOT NULL,
    feature_value DOUBLE PRECISION NOT NULL,
    source_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS edai2_customer_feature_update_history
    ON edai2_customer_feature_update (id, feature_name, event_timestamp);
