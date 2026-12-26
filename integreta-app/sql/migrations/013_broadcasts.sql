-- Blast: memulai alur dari sisi server, bukan menunggu peserta mengetik.
--
-- Hari ini sebuah agent hanya mulai kalau pesertanya mengetik kata pemicunya.
-- Blast menggantikan pesan pemicu itu: admin memilih nomor-nomornya, dan tiap
-- penerima langsung menerima pesan intro agent tersebut seolah-olah dia sendiri
-- yang mengetik triggernya. Balasan berikutnya ("1" atau "LANJUT") masuk ke alur
-- seperti biasa, karena baris lesson_attempts-nya sudah ada.
--
-- Dua tabel supaya statusnya per penerima, bukan per blast. Kiriman ke 300 nomor
-- yang 7 di antaranya gagal harus bisa menjawab "tujuh yang mana", kalau tidak
-- satu-satunya pemulihan adalah mengirim ulang ke semuanya.

CREATE TABLE IF NOT EXISTS broadcasts (
    id          BIGSERIAL PRIMARY KEY,
    tenant_id   BIGINT NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,

    kind        TEXT NOT NULL CHECK (kind IN ('text', 'agent')),
    -- Untuk kind='agent'. ON DELETE RESTRICT: riwayat blast menyebut agent mana
    -- yang dikirim, dan laporan yang menunjuk agent terhapus tidak ada artinya.
    agent_id    BIGINT REFERENCES agents (id) ON DELETE RESTRICT,
    -- Untuk kind='text'.
    message     TEXT,

    status      TEXT NOT NULL DEFAULT 'queued'
                     CHECK (status IN ('queued', 'running', 'done', 'failed')),
    created_by  TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at  TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,

    -- Isi harus cocok dengan jenisnya. Tanpa ini, blast 'agent' tanpa agent_id
    -- akan diterima lalu gagal di worker, setelah admin terlanjur yakin terkirim.
    CONSTRAINT broadcasts_payload_matches_kind CHECK (
        (kind = 'agent' AND agent_id IS NOT NULL AND message IS NULL) OR
        (kind = 'text'  AND message  IS NOT NULL AND agent_id IS NULL)
    ),
    CONSTRAINT broadcasts_finished_consistent CHECK (
        (status IN ('done', 'failed')) = (finished_at IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS broadcasts_tenant_idx
    ON broadcasts (tenant_id, created_at DESC);

CREATE TABLE IF NOT EXISTS broadcast_recipients (
    broadcast_id BIGINT NOT NULL REFERENCES broadcasts (id) ON DELETE CASCADE,
    phone_number TEXT   NOT NULL,

    status       TEXT NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending', 'sent', 'failed', 'skipped')),
    -- Alasan gagal atau dilewati, apa adanya. Admin yang melihat "7 gagal"
    -- butuh tahu apakah itu nomor mati atau gerbangnya yang menolak.
    detail       TEXT,
    sent_at      TIMESTAMPTZ,

    PRIMARY KEY (broadcast_id, phone_number)
);

CREATE INDEX IF NOT EXISTS broadcast_recipients_status_idx
    ON broadcast_recipients (broadcast_id, status);
