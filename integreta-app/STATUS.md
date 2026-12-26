# Status Integreta - 26 Desember 2026

Catatan lanjutan untuk sesi berikutnya. Yang tidak ada di kode ditulis di sini.

## Yang berubah 26 Desember (multi-tenant, agent, broadcast)

**612 test lolos.** Jalankan: `docker compose exec api python -m pytest -q`
(di dalam container, bukan di mesin sendiri - di situlah dependensinya lengkap).

| Bagian | Keterangan |
|---|---|
| Multi-tenant | 13 migrasi. Setiap baris milik satu tenant; repository adalah class yang terikat tenant, dirakit `container(tenant_id)` |
| Webhook | URL-nya sekarang `/webhook/{tenant_slug}` - sudah didaftarkan ulang ke Green API sebagai `/webhook/default` |
| Agent | Tanya HR, MULAI, ADAPTIF jadi baris tabel. Bisa dibuat/diubah lewat `/agents` di dashboard tanpa menyentuh Python |
| Versi agent | `agent_versions` tidak pernah diubah; peserta dipaku ke versi tempat dia memulai, jadi admin boleh menyimpan sementara orang ada di dalam alur |
| Broadcast | `/broadcast` di dashboard. Blast menggantikan pesan pemicu: penerima dapat intro agent lalu bisa langsung membalas ke dalam alur |
| Bug ADAPTIF | Hilang secara struktural - pemicu agent mana pun berlaku dari dalam alur mana pun |

**Kredensial per tenant ada di tabel `tenants`, bukan lagi `.env`.** Nilai `.env`
sudah dipindahkan ke baris tenant `default` lewat
`scripts/tenant_admin.py --import-from-env`. Yang TETAP di `.env`: koneksi
Postgres/Redis, `EMBEDDING_DIM`, `VOYAGE_MODEL`, kredensial STT, timeout.

**Belum dikerjakan:** visual flow builder (drag & drop) - alur masih diedit
sebagai JSON di `/agents/[slug]`. Halaman dashboard yang baru belum pernah
diklik di browser sungguhan; endpoint-nya sudah diuji satu per satu lewat proxy.

## Selesai dan terverifikasi (sebelum 26 Des)

| Bagian | Keterangan |
|---|---|
| Perilaku chat | `SUDAH` menutup sesi, kalimat penutup, normalisasi semua pesan keluar |
| Migrasi DB | `scripts/migrate.py` + `schema_migrations` + penjaga checksum |
| Green API | provider abstraction, parser, pengirim, poller dev |
| Webhook | aktif lewat cloudflared, verifikasi token per-provider |
| Voice note | Cloudflare Workers AI + alur konfirmasi `KIRIM` + pengamanan SSRF |
| Prompt Tanya HR | `app/core/domain/hr_prompt.py`, protokol akurasi dari Botpress |
| Ingest dokumen | 12 dokumen, 50 chunk (11 asli PT LEN + 1 contoh fiktif) |
| Konten lesson | ekstraksi dari `.bpz`, skema, validator, mesin lesson |
| Mesin lesson tersambung | `chat_service` sudah memilih mode sendiri; jalan utuh terverifikasi |
| Kirim media | `sendFileByUrl` terbukti jalan 25 Des: gambar Simulasi 01 terkirim ke nomor dev, status `sent` |
| Catatan sesi HR | tabel `hr_sessions` + tautan ke `conversation_logs`; siklus hidupnya terverifikasi |
| Ekspor laporan | berkas Excel 3 lembar dari Postgres, menimpa per tab, aman diulang |

_(Catatan lama: dulu 545 test dijalankan lewat `.venv-linux`, yang tidak pernah ada
di mesin mana pun. Sekarang lihat perintah di bagian atas.)_

## Arsitektur hexagonal (26 Des)

```
app/
  core/     domain, usecase, port   <- tidak pernah meng-import adapter/infra
  adapter/  rest, worker, postgres, redis, whatsapp, stt, llm, report, http, file, content
  infra/    config, database, redis_client, logging_config
  wiring.py satu-satunya tempat yang tahu adapter mana yang dipakai
```

- Usecase berupa kelas yang menerima port lewat constructor. Tidak ada lagi
  modul usecase yang meng-import repository langsung.
- `tests/test_architecture.py` menegakkan aturannya: core meng-import adapter
  atau membaca config = test gagal.
- Domain menerima nilai, bukan membaca `.env`: `FormatRules`, `PromptOptions`,
  `RagSettings`, ambang guardrail, daftar nomor uji.
- Dua bug ketahuan saat pindah dan sudah diperbaiki: `lesson_catalog` memanggil
  nama fungsi lama, dan `CONTENT_DIR` menunjuk folder yang tidak ada setelah
  berkasnya berpindah kedalaman. Keduanya sekarang punya test.

## Bahasa kode: Inggris (26 Des)

Komentar, docstring, nama fungsi, nama variabel, dan nama test seluruhnya
bahasa Inggris - di `app/`, `tests/`, dan `scripts/`.

Yang SENGAJA tetap bahasa Indonesia, karena itu produk dan bukan kode:

- teks yang dibaca karyawan di WhatsApp (`core/domain/messages.py`, pesan
  pelajaran, `ESCALATION_MESSAGE`, catatan dokumen contoh)
- system prompt Tanya HR - isinya menyuruh model menjawab dalam bahasa Indonesia
- `detail=` pada error HTTP dan judul kolom laporan, keduanya dibaca admin
- kata kunci yang diketik pengguna (`MULAI`, `SUDAH`, `TANYA HR`) dan daftar
  isian asal (`gatau`, `asdf`) di mesin lesson

Dokumentasi (`README.md`, `STATUS.md`, `IMPLEMENTATION_PLAN.md`) dibiarkan
bahasa Indonesia dengan alasan yang sama - dibaca tim, bukan dijalankan mesin.

## Berikutnya

1. **Lesson 2 (ADAPTIF)** belum ada. Mengetik `ADAPTIF` dibalas terus terang
   "belum tersedia", bukan didiamkan. Mesinnya sudah mendukung `free_text`,
   yang belum ada: penilaian jawaban bebas oleh LLM dan kontennya.
2. **Dashboard `integreta-web`** dikerjakan di sesi lain. Kontrak `/chat/ask`
   sudah diperbarui di `IMPLEMENTATION_PLAN.md`.

## Cara kerja mode (hasil penyambungan 25 Des)

Tidak ada penunjuk mode yang disimpan. Modenya disimpulkan tiap pesan masuk:

```
sesi HR ada di Redis            -> HR       (menang atas lesson)
attempt terbuka di Postgres     -> LESSON
keduanya tidak ada              -> NONE
```

- `MULAI` menutup sesi HR lebih dulu. Kalau tidak, modenya tetap HR dan jawaban
  A/B peserta akan dikirim ke RAG sebagai pertanyaan.
- `TANYA HR` saat pelajaran: pelajaran dijeda, barisnya tetap terbuka. Setelah
  `SUDAH`, balasannya memuat pengingat bahwa pelajaran masih menunggu.
- Teks bebas saat pelajaran diserahkan ke mesin lesson, bukan disaring router -
  hanya mesin yang tahu langkah itu sedang menunggu A/B, kata kunci, atau
  jawaban bebas.
- Voice note saat pelajaran tidak ditranskripsi (kuota untuk hasil yang hampir
  pasti tidak cocok).
- `ChatAskResponse` sekarang punya `messages[]` di samping `reply`. Pemakai
  lama tidak perlu berubah; pengirim memakai `outgoing()`.

## Pencatatan dan pelaporan (keputusan 25 Des, mengganti A2)

Postgres sumber kebenaran, Sheet hasil ekspor. Alasannya: sistem lama menulis
langsung ke Sheet, dan satu error diam di Apps Script membuat pencatatan
berhenti berhari-hari tanpa ada yang tahu. Dengan bentuk ini, kegagalan ekspor
berarti ekspor diulang, bukan data hilang.

```
hr_sessions         satu baris per sesi: mulai, selesai, sebab, jumlah pertanyaan
conversation_logs   satu baris per pertanyaan, tertaut ke session_id
lesson_attempts     satu baris per percobaan pelajaran
```

- Sesi dicatat di `greeting_service.handle_first_contact`, titik yang sama
  dengan lahirnya sesi Redis. Satu tempat, bukan dua.
- `ended_by` membedakan `user` (ketik SUDAH), `lesson` (pindah ke pelajaran),
  dan `expired` (didiamkan sampai TTL habis).
- Sesi kedaluwarsa tidak memberi tahu siapa pun, jadi ada penyapu
  `close_stale_hr_sessions()` yang dijalankan tiap kali ekspor.
- Ekspor MENIMPA tiap tab, tidak menambah baris. Dijalankan sepuluh kali pun
  hasilnya sama dengan isi database.
- Tujuan ekspor: berkas Excel `reports/laporan-integreta.xlsx`, tanpa akun
  atau layanan apa pun. Jalur Google Sheet pernah ditulis lalu DIHAPUS pada
  25 Des - tidak dipakai, dan kode yang tidak dipakai hanya jadi beban.
- Nomor WhatsApp ditulis sebagai teks di Excel. Jadi angka, nol di depannya
  hilang dan tampil 8,12346E+10.
- `--dry-run` menampilkan isinya tanpa menulis apa pun.

## Batas waktu dan penilaian jawaban (25 Des)

- `LLM_TOTAL_BUDGET_SECONDS=90` membatasi SELURUH proses menyusun jawaban,
  bukan hanya satu panggilan. Percobaan pertama tidak pernah dipotong di
  tengah - yang dibatasi adalah memulai percobaan berikutnya.
- `max_retries=1` pada klien OpenAI. Sebelumnya retry internal SDK berlipat
  dengan `MAX_ATTEMPTS` kita: 30 detik x 3 x 3 = 4,5 menit menunggu.
- `conversation_logs.outcome` memisahkan `answered` / `escalated` /
  `no_basis` / `failed`. Dipakai dashboard supaya tingkat keberhasilan yang
  dilaporkan tidak lebih tinggi dari kenyataan.
- `TEST_WHATSAPP_NUMBERS` menandai sesi HR DAN attempt lesson dari nomor
  internal sebagai data uji, ditandai saat barisnya dibuat, bukan disaring
  saat pelaporan.

## Keputusan yang sudah diambil

- Lesson ditunda saat peserta mengetik `TANYA HR`, bisa dilanjutkan
- `MULAI` sebagai pesan pertama langsung memulai lesson, tanpa sapaan dulu
- Progres lesson permanen di Postgres, bukan Redis
- Konten = data, integrasi = kode. Editor konten: Google Sheet + perintah sync
- STT: Cloudflare Workers AI untuk dev (gratis), OpenRouter sudah ditulis untuk produksi
- `RELEVANCE_THRESHOLD` = penghemat biaya (0.15), bukan penentu relevansi

## Keadaan lingkungan

```
Redis      localhost:6380 container integreta-redis (MILIK KITA SENDIRI).
           Port 6379 dipakai redis-server aplikasi lain - jangan dipakai.
Postgres   localhost:5433  container integreta-postgres (butuh sudo docker)
venv       .venv-linux/    .venv lama dibuat di Windows, tidak jalan di Linux
Green API  instance 710722867126, nomor dev 6285126041020, tier Developer
           produksi 710722796302 (akun deipan) TIDAK tersentuh
Cloudflare account 4df3576a3c9d93beed1d377224abd598 (akun Angga)
tunnel     quick tunnel - URL BERUBAH tiap cloudflared restart,
           harus didaftarkan ulang ke Green API lewat setSettings
```

## Yang perlu diputuskan

- **Dokumen asli belum memadai.** 11 dokumen PT LEN semuanya surat edaran
  pendek (316 - 9.883 huruf), tidak ada peraturan kepegawaian menyeluruh.
  Dokumen fiktif justru yang TERBESAR: 13 dari 50 chunk. Artinya topik seperti
  cuti, MCU, dan pinjaman sekarang dijawab terutama dari dokumen fiktif.
  Diperiksa ulang 25 Des: tidak ada dokumen yang gagal dibaca (0 huruf) -
  catatan sebelumnya soal "10 PDF hasil scan" keliru.

  Diukur 25 Des dengan 12 pertanyaan HR umum: 9 dari 12 chunk terbaiknya
  datang dari dokumen fiktif, 7 di antaranya dengan selisih berarti. Yang
  benar-benar tertutup dokumen asli hanya **lembur, seragam, dan parkir**.
  Tanpa dokumen fiktif, pertanyaan soal MCU, pinjaman, resign, cuti
  melahirkan, dan sanksi keterlambatan tidak punya dasar sama sekali.
- **`document_id=12` (dokumen fiktif) harus dihapus** sebelum karyawan sungguhan
  pakai. Keputusan 25 Des: DIPERTAHANKAN dulu selama pengembangan.
- **24 test butuh Redis hidup.** Ketahuan saat pindah port: test yang
  menyentuh `greeting_service` dan `session_repository` gagal kalau Redis
  mati. Idealnya ditambal, bukan butuh infrastruktur.
- **Penilaian `no_basis` sifatnya perkiraan.** Kolom `outcome` baru memisahkan
  terjawab / eskalasi / tanpa dasar / gagal, tapi `no_basis` dikenali dari
  frasa dan ada-tidaknya baris "Sumber:" - model gratis tidak konsisten
  kalimatnya. `escalated` tetap ada dan tetap pasti.
- **Model gratis OpenRouter tidak konsisten** mengikuti protokol akurasi. Pernah
  mengasumsikan level jabatan diam-diam pada perhitungan lembur. Keputusan
  25 Des: develop dulu dengan model gratis, model berbayar dicoba belakangan.
