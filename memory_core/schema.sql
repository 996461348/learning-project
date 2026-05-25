CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS technical_docs (
    id           SERIAL PRIMARY KEY,
    content      TEXT NOT NULL,
    metadata     JSONB NOT NULL DEFAULT '{}',
    embedding    vector({{EMBED_DIM}}) NOT NULL,
    content_hash TEXT UNIQUE NOT NULL,
    created_at   TIMESTAMPTZ DEFAULT now(),
    updated_at   TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS technical_docs_embedding_idx
    ON technical_docs USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS technical_docs_metadata_gin
    ON technical_docs USING gin (metadata);

CREATE INDEX IF NOT EXISTS technical_docs_project_idx
    ON technical_docs ((metadata->>'project'));
