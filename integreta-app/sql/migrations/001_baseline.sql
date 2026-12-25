CREATE EXTENSION IF NOT EXISTS vector;

-- Metadata dokumen sumber (SOP/peraturan)
CREATE TABLE IF NOT EXISTS documents (
    id          BIGSERIAL PRIMARY KEY,
    title       TEXT NOT NULL,
    source_path TEXT,
    version     TEXT,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Potongan (chunk) dokumen + embedding-nya
-- PENTING: ganti angka 1024 di bawah agar sama dengan dimensi output VOYAGE_MODEL
-- yang kamu pakai (cek via 1x panggilan test embedding sebelum run SQL ini).
CREATE TABLE IF NOT EXISTS document_chunks (
    id          BIGSERIAL PRIMARY KEY,
    document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    content     TEXT NOT NULL,
    embedding   VECTOR(1024) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
    ON document_chunks USING hnsw (embedding vector_cosine_ops);

-- Log percakapan untuk audit & evaluasi
CREATE TABLE IF NOT EXISTS conversation_logs (
    id                  BIGSERIAL PRIMARY KEY,
    sender_id           TEXT NOT NULL,
    question            TEXT NOT NULL,
    answer              TEXT,
    escalated           BOOLEAN NOT NULL DEFAULT false,
    top_similarity      REAL,
    matched_chunks      JSONB,
    -- Usage LLM - buat analisis model mana yang kepilih, pola reasoning_tokens,
    -- dan validasi estimasi COGS vs pemakaian aktual (lihat deck cost structure).
    -- NULL kalau escalated=true (tidak ada panggilan LLM sama sekali).
    model_used          TEXT,
    prompt_tokens       INT,
    completion_tokens   INT,
    reasoning_tokens    INT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS conversation_logs_sender_idx ON conversation_logs (sender_id, created_at);

-- Nomor WA yang diizinkan memakai bot (dicek saat kontak pertama / sesi baru)
CREATE TABLE IF NOT EXISTS registered_numbers (
    phone_number TEXT PRIMARY KEY,
    name         TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
