CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS reels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform TEXT NOT NULL DEFAULT 'unknown',
    source_url TEXT,
    title TEXT NOT NULL DEFAULT 'Untitled Reel',
    status TEXT NOT NULL DEFAULT 'analyzing' CHECK (status IN ('analyzing', 'ready', 'incomplete')),
    error_message TEXT,
    transcript TEXT NOT NULL DEFAULT '',
    visual_summary TEXT NOT NULL DEFAULT '',
    ai_summary TEXT,
    embedding vector(384),
    search_tsv tsvector,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reel_frames (
    id SERIAL PRIMARY KEY,
    reel_id UUID NOT NULL REFERENCES reels(id) ON DELETE CASCADE,
    timestamp_sec DOUBLE PRECISION NOT NULL DEFAULT 0,
    image_path TEXT NOT NULL,
    ocr_text TEXT NOT NULL DEFAULT '',
    visual_note TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_reels_embedding
    ON reels USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_reels_search_tsv
    ON reels USING gin (search_tsv);

CREATE INDEX IF NOT EXISTS idx_reel_frames_reel_id
    ON reel_frames (reel_id);
