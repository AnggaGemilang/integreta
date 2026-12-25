-- Tandai sesi dari nomor internal, sama seperti lesson_attempts.
--
-- Tanpa ini laporan jadi timpang: percobaan kita sendiri tidak terhitung di
-- laporan pelajaran, tapi tetap terhitung di laporan sesi Tanya HR. Dua angka
-- yang berasal dari sumber yang sama tapi tidak bisa dibandingkan adalah
-- laporan yang lebih buruk daripada tidak ada laporan.

ALTER TABLE hr_sessions
    ADD COLUMN IF NOT EXISTS is_test BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS hr_sessions_reporting_idx
    ON hr_sessions (started_at DESC) WHERE is_test = FALSE;
