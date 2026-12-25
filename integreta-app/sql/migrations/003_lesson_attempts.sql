-- Progres dan hasil pengerjaan lesson.
--
-- Tabel ini menyimpan DUA hal sekaligus dengan sengaja: posisi peserta saat
-- ini (current_step) dan hasil akhirnya. Memisahkannya jadi "state sementara
-- di Redis" dan "hasil di Postgres" akan membuat keduanya bisa tidak sinkron -
-- peserta tercatat selesai di satu tempat tapi masih di tengah di tempat lain.
--
-- Karena progresnya permanen, peserta bisa melanjutkan kapan pun: besok,
-- minggu depan, atau setelah menyela dengan pertanyaan ke Tanya HR.

CREATE TABLE IF NOT EXISTS lesson_attempts (
    attempt_id       TEXT        PRIMARY KEY
                                 CHECK (attempt_id ~ '^[A-Za-z0-9_-]{8,128}$'),
    whatsapp         TEXT        NOT NULL,
    employee_id      TEXT,
    lesson_id        TEXT        NOT NULL,
    day              INTEGER,

    -- Langkah yang sedang ditunggu jawabannya. NULL kalau sudah selesai.
    current_step     TEXT,
    answers          JSONB       NOT NULL DEFAULT '{}'::JSONB,

    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at     TIMESTAMPTZ,
    last_updated     TIMESTAMPTZ NOT NULL DEFAULT now(),

    status           TEXT        NOT NULL DEFAULT 'in_progress'
                                 CHECK (status IN ('in_progress', 'completed', 'abandoned')),
    is_test          BOOLEAN     NOT NULL DEFAULT FALSE,

    CONSTRAINT lesson_attempts_completed_consistent
        CHECK ((status = 'completed') = (completed_at IS NOT NULL)),
    -- Attempt yang masih jalan harus tahu posisinya; yang sudah selesai tidak.
    CONSTRAINT lesson_attempts_step_consistent
        CHECK ((status = 'in_progress') = (current_step IS NOT NULL))
);

-- Mencari attempt terbuka milik satu nomor adalah query terpanas: dijalankan
-- pada SETIAP pesan masuk untuk menentukan mode. Partial unique index sekaligus
-- mencegah satu nomor punya dua attempt terbuka pada lesson yang sama.
CREATE UNIQUE INDEX IF NOT EXISTS lesson_attempts_open_idx
    ON lesson_attempts (whatsapp, lesson_id)
    WHERE status = 'in_progress';

CREATE INDEX IF NOT EXISTS lesson_attempts_whatsapp_idx
    ON lesson_attempts (whatsapp, started_at DESC);

-- Baris uji tidak boleh mencemari laporan.
CREATE INDEX IF NOT EXISTS lesson_attempts_reporting_idx
    ON lesson_attempts (lesson_id, completed_at DESC)
    WHERE status = 'completed' AND is_test = FALSE;
