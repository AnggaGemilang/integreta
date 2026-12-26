-- Kolom karyawan: tambah position (jabatan), hapus cohort.
--
-- Diputuskan lewat diskusi langsung dengan pemilik produk (bukan tebakan):
-- cohort (batch/angkatan training) tidak relevan untuk perusahaan ini - tidak
-- ada pembagian karyawan per gelombang pelatihan, dan kolomnya memang belum
-- pernah dipakai di satu baris pun (lihat app/adapter/postgres/
-- employee_repository.py - tidak ada query yang menjoinnya ke mana pun).
-- Dicek dulu sebelum DROP: 0 dari seluruh baris registered_numbers yang
-- punya nilai di cohort, jadi tidak ada data yang hilang.
--
-- position (jabatan) ditambah sebagai gantinya - dimensi breakdown yang
-- memang akan dipakai laporan visualisasi lesson (staff/supervisor/manager,
-- dst), bersama department dan area yang sudah ada.

ALTER TABLE registered_numbers
    DROP COLUMN IF EXISTS cohort,
    ADD COLUMN IF NOT EXISTS position TEXT;
