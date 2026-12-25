-- Perluas registered_numbers jadi data master karyawan.
--
-- Sistem lama menyimpan ini di tab Google Sheet "Employee_Master" dengan kolom
-- WhatsApp, Employee ID, Nama, Area, Status. Kolom-kolom itu dibutuhkan oleh
-- pencatatan sesi dan attempt lesson, jadi dipindahkan ke sini.

ALTER TABLE registered_numbers
    ADD COLUMN IF NOT EXISTS employee_id TEXT,
    ADD COLUMN IF NOT EXISTS department  TEXT,
    ADD COLUMN IF NOT EXISTS cohort      TEXT,
    ADD COLUMN IF NOT EXISTS area        TEXT,
    -- Padanan kolom Status di Employee_Master. Karyawan nonaktif tetap
    -- disimpan datanya (riwayat lesson dan pertanyaannya masih dirujuk),
    -- tapi tidak boleh lagi memakai bot.
    ADD COLUMN IF NOT EXISTS is_active   BOOLEAN NOT NULL DEFAULT TRUE;

-- Employee ID dipakai sebagai kunci pencarian di laporan, jadi tidak boleh
-- dipakai dua nomor. NULL dibiarkan bebas karena kolomnya opsional.
CREATE UNIQUE INDEX IF NOT EXISTS registered_numbers_employee_id_idx
    ON registered_numbers (employee_id)
    WHERE employee_id IS NOT NULL;

-- Gate nomor terdaftar hanya melihat yang aktif - ini query terpanas.
CREATE INDEX IF NOT EXISTS registered_numbers_active_idx
    ON registered_numbers (phone_number)
    WHERE is_active;
