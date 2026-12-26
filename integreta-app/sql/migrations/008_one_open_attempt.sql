-- Satu alur terbuka per nomor, bukan satu per (nomor, lesson).
--
-- Index dari 003 adalah UNIQUE (whatsapp, lesson_id) WHERE status='in_progress',
-- jadi satu nomor boleh punya beberapa attempt terbuka sekaligus - satu per
-- lesson. Ketik MULAI, jawab satu langkah, lalu ketik ADAPTIF: dua baris
-- in_progress berdiri selamanya, dan "peserta ini sedang di alur mana"
-- diputuskan oleh ORDER BY last_updated DESC di get_open_attempt. Tiebreak
-- timestamp bukan aturan yang bisa dijelaskan ke siapa pun, dan laporan
-- "selesai vs ditinggalkan" ikut keracunan karena baris yang ditinggalkan
-- tidak pernah ditandai begitu.
--
-- Dengan tiga lesson ini keanehan. Begitu agent bisa dibuat admin lewat web,
-- jumlah alurnya tidak lagi terbatas dan ini jadi sumber bug tetap. Maka:
-- satu attempt terbuka per nomor, titik. Memulai alur apa pun meninggalkan
-- alur yang sedang terbuka - perilaku yang memang sudah berlaku untuk lesson
-- yang sama, sekarang berlaku untuk semuanya.
--
-- Pasangannya di kode ada di lesson_repository.start_attempt, yang harus
-- meng-abandon SEMUA attempt terbuka milik nomor itu, bukan hanya yang
-- lesson_id-nya sama. Tanpa perubahan itu, memulai lesson kedua akan
-- melanggar index baru ini dan gagal dengan unique violation.

-- Rapikan baris lama dulu: tanpa ini CREATE UNIQUE INDEX di bawah gagal pada
-- database mana pun yang sudah terlanjur punya dua attempt terbuka. Yang
-- dipertahankan adalah yang terakhir disentuh - itu yang paling mungkin sedang
-- dikerjakan peserta. attempt_id ikut dibandingkan supaya hasilnya tetap
-- deterministik kalau last_updated-nya kebetulan sama persis.
UPDATE lesson_attempts a
   SET status = 'abandoned',
       current_step = NULL
 WHERE a.status = 'in_progress'
   AND EXISTS (
       SELECT 1
         FROM lesson_attempts b
        WHERE b.whatsapp = a.whatsapp
          AND b.status = 'in_progress'
          AND (b.last_updated, b.attempt_id) > (a.last_updated, a.attempt_id)
   );

-- DROP lalu CREATE, bukan CREATE IF NOT EXISTS: atas nama index yang sudah
-- ada, IF NOT EXISTS diam-diam tidak melakukan apa pun - ia tidak memperlebar
-- atau mempersempit definisi yang lama. Migrasi akan melapor sukses sambil
-- meninggalkan aturan lamanya utuh.
DROP INDEX IF EXISTS lesson_attempts_open_idx;

CREATE UNIQUE INDEX lesson_attempts_open_idx
    ON lesson_attempts (whatsapp)
    WHERE status = 'in_progress';
