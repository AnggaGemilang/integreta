-- Multi-tenant, langkah 1: tenant itu ada, dan setiap baris milik salah satu.
--
-- Kenapa sekarang, selagi kliennya baru satu dan isinya satu dokumen sepuluh
-- chunk: ada sekitar tiga puluh titik query di enam repository, lima index unik,
-- dan tiga join pelaporan yang semuanya harus belajar soal tenant. Mengerjakannya
-- nanti - setelah tabel agent dan broadcast berdiri di atasnya - berarti pekerjaan
-- yang sama dikerjakan dua kali, terhadap kode yang lebih banyak, dengan data
-- sungguhan di dalamnya. Hari ini backfill-nya gratis dan salahnya murah.
--
-- Migrasi ini TIDAK mengubah perilaku apa pun. Satu baris tenant dibuat
-- ('default'), semua baris lama menjadi miliknya, dan proses masih membaca .env
-- sampai kode yang membaca baris ini ikut rilis. Nilai .env yang sekarang
-- dipindahkan ke baris itu lewat scripts/tenant_admin.py --import-from-env.
--
-- Dua aturan yang sengaja dipegang file ini:
--
-- 1. tenant_id TIDAK diberi DEFAULT. Default akan membuat INSERT yang lupa
--    menyebut tenant mendarat diam-diam di tenant pertama, alih-alih gagal
--    dengan keras. Pengisian baris lama di bawah adalah UPDATE sekali jalan.
-- 2. Setiap index yang kuncinya per-orang di-DROP lalu dibuat ulang dengan
--    tenant_id di depan. CREATE INDEX IF NOT EXISTS atas NAMA yang sudah ada
--    diam-diam tidak melakukan apa pun - ia tidak memperlebar definisi lama.
--    Tanpa DROP, migrasi ini akan melapor sukses sambil meninggalkan semua
--    aturan keunikannya tetap berlaku global.

-- ---------------------------------------------------------------------------
-- Tenant
-- ---------------------------------------------------------------------------
-- Isinya adalah hal-hal yang tadinya di .env tapi sebenarnya milik satu klien,
-- bukan milik satu deployment. Yang TETAP di .env adalah yang memang global:
-- koneksi Postgres/Redis, EMBEDDING_DIM (sudah tertanam sebagai VECTOR(1024) di
-- migrasi 001), VOYAGE_MODEL (model embedding berbeda per tenant = vektor yang
-- tidak sebanding dalam satu kolom dan satu index), kredensial STT, dan timeout.
CREATE TABLE IF NOT EXISTS tenants (
    id            BIGSERIAL PRIMARY KEY,
    -- Dipakai di URL webhook (/webhook/{slug}), jadi harus URL-safe dan stabil:
    -- menggantinya berarti mengganti URL yang sudah didaftarkan di konsol
    -- gerbang WhatsApp pihak ketiga.
    slug          TEXT NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
    display_name  TEXT NOT NULL,
    -- Masuk ke system prompt Tanya HR sebagai nama perusahaan.
    company_name  TEXT NOT NULL DEFAULT 'perusahaan',
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,

    -- --- Autentikasi admin --------------------------------------------------
    -- Digest SHA-256 heksadesimal dari X-Admin-Key, bukan kuncinya sendiri.
    -- UNIQUE karena kolom ini sekaligus jalur pencariannya: satu probe index
    -- memetakan kunci yang masuk ke tenant pemiliknya, dan kegagalan tidak
    -- membocorkan apa pun selain "tidak ketemu". NULL berarti tenant itu belum
    -- punya akses admin - bukan berarti kunci apa pun diterima.
    admin_api_key_hash TEXT UNIQUE CHECK (admin_api_key_hash ~ '^[0-9a-f]{64}$'),

    -- --- Gerbang WhatsApp ---------------------------------------------------
    -- Ini memang kredensial yang duduk di kolom tabel. Bukan perbaikan atas
    -- .env, tapi juga tidak lebih buruk darinya, dan inilah yang membuat klien
    -- baru bisa dipasang tanpa menyunting berkas lalu me-restart proses. Jangan
    -- pernah memasukkan kolom-kolom ini ke SELECT yang hasilnya dikirim ke API.
    whatsapp_provider       TEXT NOT NULL DEFAULT 'green_api'
                                 CHECK (whatsapp_provider IN ('green_api', 'meta_cloud')),
    green_api_url           TEXT NOT NULL DEFAULT 'https://api.green-api.com',
    green_api_id_instance   TEXT,
    green_api_token         TEXT,
    green_api_webhook_token TEXT,
    whatsapp_phone_number_id TEXT,
    whatsapp_access_token    TEXT,
    whatsapp_verify_token    TEXT,
    whatsapp_app_secret      TEXT,

    -- --- Angka yang merupakan penilaian per klien, bukan tetapan global ------
    retrieval_top_k     INTEGER NOT NULL DEFAULT 5 CHECK (retrieval_top_k BETWEEN 1 AND 50),
    relevance_threshold REAL    NOT NULL DEFAULT 0.15
                                CHECK (relevance_threshold >= 0 AND relevance_threshold <= 1),
    session_ttl_seconds INTEGER NOT NULL DEFAULT 1800 CHECK (session_ttl_seconds > 0),
    max_history_turns   INTEGER NOT NULL DEFAULT 4 CHECK (max_history_turns >= 0),
    -- Dipisah koma, bentuknya sama persis dengan TEST_WHATSAPP_NUMBERS di .env.
    test_whatsapp_numbers TEXT NOT NULL DEFAULT '',

    response_structure_enabled        BOOLEAN NOT NULL DEFAULT TRUE,
    response_wa_normalization_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    response_closing_enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    response_bold_char                TEXT    NOT NULL DEFAULT '*',
    response_italic_char              TEXT    NOT NULL DEFAULT '_',
    response_max_chars                INTEGER NOT NULL DEFAULT 0 CHECK (response_max_chars >= 0),
    report_timezone                   TEXT    NOT NULL DEFAULT 'Asia/Jakarta',

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Deployment yang sudah berjalan hari ini. Nilainya sengaja dibiarkan default:
-- migrasi ini tidak boleh mengubah perilaku, dan yang dibaca proses masih .env
-- sampai kodenya ikut berubah.
INSERT INTO tenants (slug, display_name)
VALUES ('default', 'Default')
ON CONFLICT (slug) DO NOTHING;

-- ---------------------------------------------------------------------------
-- documents + document_chunks
-- ---------------------------------------------------------------------------
ALTER TABLE documents       ADD COLUMN IF NOT EXISTS tenant_id BIGINT REFERENCES tenants (id);
ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS tenant_id BIGINT REFERENCES tenants (id);

UPDATE documents       SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default') WHERE tenant_id IS NULL;
UPDATE document_chunks SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default') WHERE tenant_id IS NULL;

ALTER TABLE documents       ALTER COLUMN tenant_id SET NOT NULL;
ALTER TABLE document_chunks ALTER COLUMN tenant_id SET NOT NULL;

-- tenant_id di document_chunks adalah denormalisasi, dan itu disengaja:
-- pencarian vektor harus menyaring di TABEL YANG SAMA dengan index HNSW-nya.
-- Kalau predikatnya menempel di documents, penyaringan baru terjadi setelah
-- index scan selesai, dan hasilnya diam-diam berkurang dari top_k yang diminta.
-- Kolom denormal akan melenceng kecuali database yang menolaknya - itulah tugas
-- foreign key gabungan di bawah: "chunk yang dokumennya milik tenant lain"
-- menjadi tidak bisa diwakili, bukan sekadar tidak boleh terjadi.
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_tenant_id_id_key;
ALTER TABLE documents ADD  CONSTRAINT documents_tenant_id_id_key UNIQUE (tenant_id, id);

ALTER TABLE document_chunks DROP CONSTRAINT IF EXISTS document_chunks_document_id_fkey;
ALTER TABLE document_chunks DROP CONSTRAINT IF EXISTS document_chunks_document_fkey;
ALTER TABLE document_chunks ADD  CONSTRAINT document_chunks_document_fkey
    FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS document_chunks_tenant_idx ON document_chunks (tenant_id);

-- ---------------------------------------------------------------------------
-- registered_numbers
-- ---------------------------------------------------------------------------
ALTER TABLE registered_numbers ADD COLUMN IF NOT EXISTS tenant_id BIGINT REFERENCES tenants (id);
UPDATE registered_numbers SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default') WHERE tenant_id IS NULL;
ALTER TABLE registered_numbers ALTER COLUMN tenant_id SET NOT NULL;

-- Satu orang bisa menjadi karyawan dua klien - kontraktor, atau yang baru
-- pindah kerja. Nomor telepon berhenti menjadi identitas, dan menjadi
-- "identitas di dalam satu tenant". Tidak ada tabel lain yang punya foreign key
-- ke sini, jadi primary key-nya bisa langsung diganti.
ALTER TABLE registered_numbers DROP CONSTRAINT IF EXISTS registered_numbers_pkey;
ALTER TABLE registered_numbers ADD  CONSTRAINT registered_numbers_pkey
    PRIMARY KEY (tenant_id, phone_number);

-- Employee id adalah penomoran milik klien sendiri. Cepat atau lambat dua klien
-- sama-sama punya E-001; unik per tenant memang yang selalu dimaksud.
DROP INDEX IF EXISTS registered_numbers_employee_id_idx;
CREATE UNIQUE INDEX registered_numbers_employee_id_idx
    ON registered_numbers (tenant_id, employee_id) WHERE employee_id IS NOT NULL;

DROP INDEX IF EXISTS registered_numbers_active_idx;
CREATE INDEX registered_numbers_active_idx
    ON registered_numbers (tenant_id, phone_number) WHERE is_active;

-- ---------------------------------------------------------------------------
-- lesson_attempts
-- ---------------------------------------------------------------------------
ALTER TABLE lesson_attempts ADD COLUMN IF NOT EXISTS tenant_id BIGINT REFERENCES tenants (id);
UPDATE lesson_attempts SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default') WHERE tenant_id IS NULL;
ALTER TABLE lesson_attempts ALTER COLUMN tenant_id SET NOT NULL;

-- Satu alur terbuka per nomor (aturan dari 008), sekarang per tenant.
DROP INDEX IF EXISTS lesson_attempts_open_idx;
CREATE UNIQUE INDEX lesson_attempts_open_idx
    ON lesson_attempts (tenant_id, whatsapp) WHERE status = 'in_progress';

DROP INDEX IF EXISTS lesson_attempts_whatsapp_idx;
CREATE INDEX lesson_attempts_whatsapp_idx
    ON lesson_attempts (tenant_id, whatsapp, started_at DESC);

DROP INDEX IF EXISTS lesson_attempts_reporting_idx;
CREATE INDEX lesson_attempts_reporting_idx
    ON lesson_attempts (tenant_id, lesson_id, completed_at DESC)
    WHERE status = 'completed' AND is_test = FALSE;

-- ---------------------------------------------------------------------------
-- hr_sessions
-- ---------------------------------------------------------------------------
ALTER TABLE hr_sessions ADD COLUMN IF NOT EXISTS tenant_id BIGINT REFERENCES tenants (id);
UPDATE hr_sessions SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default') WHERE tenant_id IS NULL;
ALTER TABLE hr_sessions ALTER COLUMN tenant_id SET NOT NULL;

DROP INDEX IF EXISTS hr_sessions_open_idx;
CREATE UNIQUE INDEX hr_sessions_open_idx
    ON hr_sessions (tenant_id, whatsapp) WHERE status = 'active';

DROP INDEX IF EXISTS hr_sessions_started_idx;
CREATE INDEX hr_sessions_started_idx ON hr_sessions (tenant_id, started_at DESC);

DROP INDEX IF EXISTS hr_sessions_reporting_idx;
CREATE INDEX hr_sessions_reporting_idx
    ON hr_sessions (tenant_id, started_at DESC) WHERE is_test = FALSE;

-- ---------------------------------------------------------------------------
-- conversation_logs (terakhir: foreign key-nya butuh tenant_id di kedua tabel)
-- ---------------------------------------------------------------------------
ALTER TABLE conversation_logs ADD COLUMN IF NOT EXISTS tenant_id BIGINT REFERENCES tenants (id);
UPDATE conversation_logs SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default') WHERE tenant_id IS NULL;
ALTER TABLE conversation_logs ALTER COLUMN tenant_id SET NOT NULL;

DROP INDEX IF EXISTS conversation_logs_sender_idx;
CREATE INDEX conversation_logs_sender_idx
    ON conversation_logs (tenant_id, sender_id, created_at DESC);

DROP INDEX IF EXISTS conversation_logs_outcome_idx;
CREATE INDEX conversation_logs_outcome_idx
    ON conversation_logs (tenant_id, outcome, created_at DESC);

DROP INDEX IF EXISTS conversation_logs_session_idx;
CREATE INDEX conversation_logs_session_idx ON conversation_logs (tenant_id, session_id);

-- session_id tetap menjadi primary key sendirian: bentuknya HR-<utc>-<8 hex>,
-- unik secara konstruksi, jadi menjadikannya gabungan hanya akan mengaduk setiap
-- query tanpa menghasilkan apa pun. Yang memang perlu dilebarkan adalah tautan
-- dari conversation_logs: sebagai referensi satu kolom, baris log milik tenant A
-- bisa menunjuk sesi milik tenant B dan database akan menerimanya.
--
-- MATCH SIMPLE (bawaan) yang membuat ini aman untuk baris lama: ketika
-- session_id NULL, constraint dianggap terpenuhi apa pun isi tenant_id - persis
-- riwayat pra-sesi yang sudah ada di tabel.
--
-- ON DELETE SET NULL (session_id) menyebut kolomnya dengan sengaja. SET NULL
-- polos akan mencoba meng-NULL-kan tenant_id juga, yang NOT NULL, sehingga
-- menghapus satu hr_session akan gagal. Daftar kolom butuh Postgres 15; image
-- yang dipakai pgvector/pgvector:pg16.
ALTER TABLE hr_sessions DROP CONSTRAINT IF EXISTS hr_sessions_tenant_id_session_id_key;
ALTER TABLE hr_sessions ADD  CONSTRAINT hr_sessions_tenant_id_session_id_key
    UNIQUE (tenant_id, session_id);

ALTER TABLE conversation_logs DROP CONSTRAINT IF EXISTS conversation_logs_session_id_fkey;
ALTER TABLE conversation_logs DROP CONSTRAINT IF EXISTS conversation_logs_session_fkey;
ALTER TABLE conversation_logs ADD  CONSTRAINT conversation_logs_session_fkey
    FOREIGN KEY (tenant_id, session_id) REFERENCES hr_sessions (tenant_id, session_id)
    ON DELETE SET NULL (session_id);
