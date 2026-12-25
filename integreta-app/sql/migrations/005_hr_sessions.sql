-- Catatan sesi Tanya HR.
--
-- Sesi hidup di Redis supaya cepat dan hilang sendiri setelah TTL habis. Itu
-- bagus untuk menjalankan percakapan, tapi berarti tidak ada jejak apa pun
-- setelahnya: berapa orang bertanya hari ini, berapa lama sesinya, berapa
-- pertanyaan per sesi. Tabel ini yang menyimpan jejak itu.
--
-- Sistem lama menyimpannya di tab Sheet "HR_Sessions" dan "HR_Questions" yang
-- terpisah, karena Botpress memang tidak punya database. Bentuk dua tabel
-- dipertahankan - satu sesi memang memuat banyak pertanyaan - tapi tempatnya
-- pindah ke sini, dan Sheet menjadi hasil ekspor, bukan tempat penyimpanan.

CREATE TABLE IF NOT EXISTS hr_sessions (
    session_id       TEXT        PRIMARY KEY
                                 CHECK (session_id ~ '^[A-Za-z0-9_-]{8,128}$'),
    whatsapp         TEXT        NOT NULL,
    -- Disalin saat sesi dimulai, bukan dilihat lewat join saat pelaporan:
    -- karyawan bisa ganti nomor, dan riwayatnya harus tetap menempel pada
    -- orang yang bertanya.
    employee_id      TEXT,

    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Dipakai penyapu sesi terbengkalai: sesi yang kedaluwarsa di Redis tidak
    -- memberi tahu siapa pun, jadi penutupannya dihitung dari sini.
    last_activity_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at         TIMESTAMPTZ,

    -- 'user'    : peserta mengetik SUDAH
    -- 'expired' : didiamkan sampai TTL Redis habis
    -- 'lesson'  : peserta pindah ke pelajaran dengan mengetik MULAI
    ended_by         TEXT        CHECK (ended_by IN ('user', 'expired', 'lesson')),
    question_count   INTEGER     NOT NULL DEFAULT 0 CHECK (question_count >= 0),

    status           TEXT        NOT NULL DEFAULT 'active'
                                 CHECK (status IN ('active', 'ended')),

    CONSTRAINT hr_sessions_ended_consistent
        CHECK ((status = 'ended') = (ended_at IS NOT NULL)),
    -- Sesi yang sudah ditutup harus menyebutkan sebabnya. Tanpa syarat ini,
    -- laporan "berapa yang ditinggalkan begitu saja" tidak bisa dipercaya.
    CONSTRAINT hr_sessions_ended_by_consistent
        CHECK ((status = 'ended') = (ended_by IS NOT NULL))
);

-- Satu nomor hanya boleh punya satu sesi terbuka. Sekaligus membuat pencarian
-- sesi berjalan milik satu nomor murah - dipanggil tiap pertanyaan.
CREATE UNIQUE INDEX IF NOT EXISTS hr_sessions_open_idx
    ON hr_sessions (whatsapp) WHERE status = 'active';

CREATE INDEX IF NOT EXISTS hr_sessions_started_idx
    ON hr_sessions (started_at DESC);

-- Tautkan pertanyaan ke sesinya. NULL untuk baris lama yang dicatat sebelum
-- tabel ini ada, dan untuk pertanyaan di luar sesi mana pun.
ALTER TABLE conversation_logs
    ADD COLUMN IF NOT EXISTS session_id TEXT
        REFERENCES hr_sessions (session_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS conversation_logs_session_idx
    ON conversation_logs (session_id);
