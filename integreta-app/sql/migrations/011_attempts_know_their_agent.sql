-- Peserta diselesaikan di versi alur tempat dia memulai.
--
-- Tanpa ini, memperbarui sebuah agent akan mengubah alur di bawah kaki setiap
-- orang yang sedang berjalan di dalamnya. Dengan ini, current_step milik satu
-- percobaan selalu dibaca terhadap config yang sama sejak awal, dan Postgres
-- menolak menghapus versi yang masih ditempati seseorang (ON DELETE RESTRICT
-- di 010) alih-alih meninggalkan penunjuk menggantung.
--
-- lesson_id SENGAJA dibiarkan di tempatnya di samping agent_id. Isinya sama
-- dengan agents.slug, dan laporan serta attempt_id yang sudah terbit berkunci
-- padanya - menghapusnya berarti menulis ulang riwayat untuk kerapian saja.

ALTER TABLE lesson_attempts ADD COLUMN IF NOT EXISTS agent_id      BIGINT REFERENCES agents (id);
ALTER TABLE lesson_attempts ADD COLUMN IF NOT EXISTS agent_version INTEGER;

ALTER TABLE lesson_attempts DROP CONSTRAINT IF EXISTS lesson_attempts_version_fk;
ALTER TABLE lesson_attempts ADD  CONSTRAINT lesson_attempts_version_fk
    FOREIGN KEY (agent_id, agent_version) REFERENCES agent_versions (agent_id, version);

-- Baris lama dari sebelum ada agent dibiarkan NULL: percobaannya memang berjalan
-- di berkas JSON, bukan di sebuah versi, dan mengarang nilai untuknya akan
-- mengaku tahu sesuatu yang tidak diketahui siapa pun.
CREATE INDEX IF NOT EXISTS lesson_attempts_agent_idx
    ON lesson_attempts (agent_id, status);

-- Sesi HR juga menyebut agent-nya. Ini untuk pelaporan: yang menentukan routing
-- adalah nilai sesi di Redis, yang dibaca setiap pesan masuk - baris Postgres
-- ini tidak pernah dikonsultasi untuk itu.
ALTER TABLE hr_sessions ADD COLUMN IF NOT EXISTS agent_id BIGINT REFERENCES agents (id);

-- 'agent' untuk "pindah ke alur lain". 'lesson' tetap ada karena baris lama
-- memakainya dan riwayat tidak ditulis ulang.
ALTER TABLE hr_sessions DROP CONSTRAINT IF EXISTS hr_sessions_ended_by_check;
ALTER TABLE hr_sessions ADD  CONSTRAINT hr_sessions_ended_by_check
    CHECK (ended_by IS NULL OR ended_by IN ('user', 'expired', 'lesson', 'agent'));
