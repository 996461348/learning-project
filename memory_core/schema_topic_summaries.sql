CREATE TABLE IF NOT EXISTS topic_summaries (
    id           SERIAL PRIMARY KEY,
    project      TEXT NOT NULL,
    topic        TEXT NOT NULL,
    content      TEXT NOT NULL,
    metadata     JSONB NOT NULL DEFAULT '{}',
    embedding    vector({{EMBED_DIM}}) NOT NULL,
    is_active    BOOLEAN NOT NULL DEFAULT true,
    supersedes_id INTEGER REFERENCES topic_summaries(id),
    created_at   TIMESTAMPTZ DEFAULT now(),
    updated_at   TIMESTAMPTZ DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS topic_summaries_active_project_topic_idx
    ON topic_summaries (project, topic)
    WHERE is_active = true;

CREATE INDEX IF NOT EXISTS topic_summaries_embedding_idx
    ON topic_summaries USING hnsw (embedding vector_cosine_ops);
