-- Jumlah percobaan ulang berturut-turut pada langkah yang sedang ditunggu.
--
-- Mesin lesson memberi peserta beberapa kali kesempatan sebelum mengambil
-- cabang "jawaban lain". Hitungannya harus ikut tersimpan bersama posisi:
-- kalau hanya ada di memori, peserta yang menjawab salah lalu menyela dengan
-- TANYA HR (atau kembali besok) akan mengulang hitungan dari nol dan tidak
-- pernah sampai ke cabang fallback - persis bug "tersangkut selamanya" yang
-- batas percobaan ini dibuat untuk mencegah.
--
-- Nilainya kembali ke 0 setiap kali jawaban terbaca.

ALTER TABLE lesson_attempts
    ADD COLUMN IF NOT EXISTS retry_count INTEGER NOT NULL DEFAULT 0;

ALTER TABLE lesson_attempts
    DROP CONSTRAINT IF EXISTS lesson_attempts_retry_count_wajar;

ALTER TABLE lesson_attempts
    ADD CONSTRAINT lesson_attempts_retry_count_wajar
        CHECK (retry_count >= 0 AND retry_count <= 100);
