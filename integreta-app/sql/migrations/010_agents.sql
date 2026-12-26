-- Agent: alur percakapan sebagai data, bukan sebagai kode.
--
-- Hari ini ada tiga mode yang di-hardcode di Python - TANYA HR, MULAI, ADAPTIF.
-- Menambah satu alur berarti menyunting keyword_router.py, menambah berkas JSON,
-- lalu deploy ulang. Setelah ini, alur adalah baris tabel: dibuat, dinyalakan,
-- dimatikan, dan diubah dari web tanpa developer.
--
-- Dua tabel, bukan satu, dan itu bagian terpenting file ini.
--
-- lesson_attempts.current_step menyimpan penunjuk ke id step di dalam config.
-- Selama config hanya berubah saat deploy, penunjuk itu cuma bisa basi sesekali
-- (karena itu ada LESSON_CHANGED_MESSAGE). Begitu admin bisa mengganti nama step
-- lewat formulir web, SETIAP simpan akan diam-diam memutus semua peserta yang
-- sedang parkir di step itu: pesertanya kehilangan kemajuannya, admin tidak
-- melihat apa-apa, dan keluhannya baru datang dua hari kemudian - tanpa ada yang
-- menghubungkannya dengan tombol simpan itu.
--
-- Maka: agents menyimpan header yang boleh berubah, agent_versions menyimpan
-- config yang TIDAK PERNAH berubah. Peserta dipaku ke versi tempat dia memulai
-- (migrasi 011), dan Postgres menolak menghapus versi yang masih ditempati orang.
-- Efek sampingnya gratis: config boleh di-cache selamanya di setiap worker,
-- karena kunci (agent_id, version) tidak mungkin basi - publish baru adalah
-- kunci baru, bukan invalidasi.

CREATE TABLE IF NOT EXISTS agents (
    id           BIGSERIAL PRIMARY KEY,
    tenant_id    BIGINT NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,

    -- Dipakai sebagai lesson_id di lesson_attempts, jadi tidak diubah setelah
    -- dibuat: laporan dan riwayat percobaan berkunci padanya.
    slug         TEXT NOT NULL CHECK (slug ~ '^[A-Z0-9_]{2,64}$'),
    name         TEXT NOT NULL CHECK (length(btrim(name)) > 0),
    kind         TEXT NOT NULL CHECK (kind IN ('rag', 'script')),

    -- Kata yang diketik peserta untuk memulai alur ini.
    trigger_text TEXT NOT NULL CHECK (length(btrim(trigger_text)) >= 3),
    -- Cerminan domain.keyword_router.normalize(). Dibuat database, bukan kode,
    -- supaya tidak ada jalur tulis mana pun yang bisa menyimpan trigger yang
    -- bentuk ternormalisasinya berbeda dari yang dicocokkan saat routing.
    trigger_norm TEXT GENERATED ALWAYS AS
                 (upper(regexp_replace(btrim(trigger_text), '\s+', ' ', 'g'))) STORED,

    day          INTEGER,
    enabled      BOOLEAN NOT NULL DEFAULT FALSE,
    current_version INTEGER,

    -- --- Blast lewat Meta Cloud -------------------------------------------
    -- Pesan yang dimulai server, di luar jendela 24 jam sejak pesan terakhir
    -- peserta, ditolak Meta kecuali berupa template yang sudah disetujui.
    -- Yang perlu disetujui hanya pesan PERTAMA: begitu peserta membalas, jendela
    -- terbuka dan sisa alurnya bebas. Kolomnya disiapkan sekarang supaya pindah
    -- ke Meta nanti tidak perlu memigrasi bentuk datanya lagi. Green API tidak
    -- memakainya.
    blast_template_name     TEXT,
    blast_template_language TEXT NOT NULL DEFAULT 'id',

    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Agent yang aktif tapi belum punya versi terbit akan mencocoki trigger
    -- lalu tidak punya alur untuk dijalankan: pesertanya menerima kebisuan.
    CONSTRAINT agents_enabled_needs_version CHECK (NOT enabled OR current_version IS NOT NULL),
    CONSTRAINT agents_tenant_slug_key UNIQUE (tenant_id, slug)
);

-- Dua agent aktif dengan trigger sama bukan ambiguitas yang diselesaikan saat
-- baca, melainkan kesalahan yang ditolak saat tulis.
DROP INDEX IF EXISTS agents_trigger_idx;
CREATE UNIQUE INDEX agents_trigger_idx
    ON agents (tenant_id, trigger_norm) WHERE enabled;

CREATE INDEX IF NOT EXISTS agents_enabled_idx ON agents (tenant_id) WHERE enabled;

CREATE TABLE IF NOT EXISTS agent_versions (
    agent_id     BIGINT  NOT NULL REFERENCES agents (id) ON DELETE RESTRICT,
    version      INTEGER NOT NULL CHECK (version > 0),
    kind         TEXT    NOT NULL CHECK (kind IN ('rag', 'script')),
    -- Untuk 'script': {start, steps[]} - persis graf langkah berkas lesson JSON
    -- hari ini, dikurangi trigger/nama/day yang sudah menjadi kolom. Trigger
    -- yang tersimpan di dua tempat adalah trigger yang cepat atau lambat akan
    -- berselisih dengan dirinya sendiri.
    -- Untuk 'rag': sapaan, kata penutup, persona, dan angka-angka retrieval.
    config       JSONB   NOT NULL,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_by TEXT,

    PRIMARY KEY (agent_id, version)
);

ALTER TABLE agents DROP CONSTRAINT IF EXISTS agents_current_version_fk;
ALTER TABLE agents ADD  CONSTRAINT agents_current_version_fk
    FOREIGN KEY (id, current_version) REFERENCES agent_versions (agent_id, version);
