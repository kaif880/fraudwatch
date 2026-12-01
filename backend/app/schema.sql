CREATE TABLE IF NOT EXISTS users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'analyst', 'ingestor')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS events (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    external_id      TEXT,
    source           TEXT NOT NULL CHECK (source IN ('api', 'csv')),
    batch_id         UUID,
    amount           DOUBLE PRECISION NOT NULL,
    features         JSONB NOT NULL,
    risk_score       DOUBLE PRECISION NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    is_anomaly       BOOLEAN NOT NULL,
    risk_level       TEXT NOT NULL CHECK (risk_level IN ('low', 'medium', 'high', 'critical')),
    unusual_features JSONB NOT NULL DEFAULT '[]',
    model_version    TEXT NOT NULL,
    created_by       BIGINT NOT NULL REFERENCES users(id),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at  TIMESTAMPTZ,
    acknowledged_by  BIGINT REFERENCES users(id),
    -- Idempotency key, scoped per sender. NULLs never collide.
    UNIQUE (created_by, external_id)
);

CREATE INDEX IF NOT EXISTS events_created_idx ON events (created_at DESC);
CREATE INDEX IF NOT EXISTS events_alerts_idx ON events (created_at DESC) WHERE is_anomaly;
