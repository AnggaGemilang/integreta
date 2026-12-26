# Integreta Company Regulations - WhatsApp AI Assistant

Backend FastAPI dengan layered architecture (api -> services -> repositories -> integrations)
untuk chatbot WhatsApp tanya-jawab peraturan/SOP perusahaan berbasis LLM + RAG.

## Struktur

```
app/
  api/routes/        endpoint HTTP (webhook WA, health, admin ingest)
  services/          business logic (RAG orchestration, guardrail, session, ingestion)
  repositories/      akses data (pgvector, Redis session, log Postgres)
  integrations/      klien API luar (OpenRouter, Voyage AI, WhatsApp Cloud API)
  workers/           job RQ yang diproses di background worker
  schemas/           Pydantic models
  core/              config, koneksi DB/Redis
scripts/
  ingest_documents.py   CLI ingest dokumen tanpa HTTP
sql/
  init.sql           schema Postgres + pgvector
postman/
  Integreta.postman_collection.json   import ke Postman untuk testing semua endpoint
```

## Setup awal (development, gratis)

1. **Copy env**
   ```
   cp .env.example .env
   ```

2. **Cek dimensi embedding Voyage dulu, sebelum jalanin SQL**

   Dimensi `VOYAGE_MODEL` di `.env` harus sama persis dengan `VECTOR(...)` di `sql/init.sql`.
   Test cepat:
   ```python
   import voyageai
   client = voyageai.Client(api_key="...")
   result = client.embed(["test"], model="voyage-4-lite", input_type="document")
   print(len(result.embeddings[0]))  # <- ini angka dimensinya
   ```
   Sesuaikan `EMBEDDING_DIM` di `.env` DAN angka `VECTOR(1024)` di `sql/init.sql` kalau beda.

3. **Jalankan infra lokal (Postgres+pgvector, Redis)**
   ```
   docker compose up -d
   ```

4. **Install dependency Python**
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

5. **Isi `.env`** dengan API key:
   - `OPENROUTER_API_KEY` - dari openrouter.ai, pakai model `:free` dulu
   - `VOYAGE_API_KEY` - dari voyageai.com, pakai trial credit
   - `WHATSAPP_*` - dari Meta for Developers, mode test (lihat panduan di bawah)

## Jalankan

```
# 1. Infra + worker (Postgres, Redis, worker RQ - semua via Docker)
docker compose up -d

# 2. API server (native, di terminal terpisah)
uvicorn app.main:app --reload --port 8000

# 3. Tunnel ke internet (untuk terima webhook asli dari Meta) - baru perlu di Fase 4
ngrok http 8000
```

**PENTING - jangan pernah menjalankan worker dengan `rq worker` dan mengetik nama queue atau URL Redis sendiri.** Pakai `python -m app.workers.worker` (atau container worker), yang membaca `REDIS_URL` dari `.env` dan nama queue dari kode. Nama queue atau nomor DB Redis yang diketik tangan bisa berbeda dari yang dipakai API, dan salah sambung itu TIDAK menimbulkan error di mana pun: pesan masuk di-enqueue dengan sukses, webhook membalas 200, lalu pesannya mengendap selamanya. Pengguna cuma melihat bot yang diam. Ini sudah pernah terjadi (25 Des 2026: worker menyimak queue `whatsapp`, API mengirim ke `messages`). Sekarang API mencatat peringatan kalau tidak ada worker yang menyimak.

**Di Windows, worker WAJIB jalan via Docker (`docker compose up -d worker`), BUKAN native.** RQ Worker memakai `os.fork()` dan job-timeout monitoring berbasis signal yang tidak didukung penuh di Windows - job akan diam-diam tersangkut selamanya di status "started" tanpa error apapun. Ini sudah teruji: jalan sempurna di Docker (Linux), hang kalau dipaksa native di Windows.

**Mau proses lebih banyak job paralel?** `docker compose up -d --scale worker=N`
(worker tidak punya `container_name` tetap - sengaja, supaya bisa di-scale jadi banyak
instance). Sudah teruji: 10 pertanyaan bersamaan dengan 5 worker selesai dalam ~40 detik
(dibanding berurutan dengan 1 worker yang bisa 5x lebih lama). Rule of thumb:
`waktu_total ≈ (jumlah_pertanyaan / jumlah_worker) × waktu_per_pertanyaan`.

Cek log worker (semua instance): `docker compose logs worker -f`

Daftarkan URL ngrok + `/webhook` ke dashboard Meta App (WhatsApp > Configuration > Webhook),
dengan Verify Token = nilai `WHATSAPP_VERIFY_TOKEN` di `.env`.

## Ingest dokumen SOP/peraturan pertama kali

Opsi 1 - CLI:
```
python scripts/ingest_documents.py path/ke/sop-cuti.pdf --title "SOP Cuti Tahunan"
```

Opsi 2 - HTTP endpoint (butuh header `X-Admin-Key` sesuai `ADMIN_API_KEY` di `.env`):
```
curl -X POST http://localhost:8000/admin/ingest \
  -H "X-Admin-Key: change-me-admin-key" \
  -F "file=@sop-cuti.pdf" \
  -F "title=SOP Cuti Tahunan"
```

## Dokumen sumber

```
documents/asli/     dokumen peraturan perusahaan yang asli
documents/contoh/   dokumen contoh berisi aturan FIKTIF untuk pengembangan
```

Ingest:

```bash
python scripts/ingest_documents.py documents/asli/
python scripts/ingest_documents.py "documents/contoh/<file>.md" \
    --title "[CONTOH FIKTIF] <judul>" --version "CONTOH-1.0"
```

Judul dokumen contoh WAJIB diawali `[CONTOH FIKTIF]`. Penanda itu dipakai
`app/services/source_notice.py` untuk menambahkan catatan di bawah jawaban yang
bersumber darinya. Catatannya ditambahkan di kode, bukan lewat prompt, karena
saat diuji sungguhan model membuang penanda itu dari sitasi dan jawabannya
keluar seolah mengutip peraturan resmi.

Hapus seluruh dokumen contoh sebelum dipakai karyawan sungguhan:

```bash
curl -X DELETE -H "X-Admin-Key: $ADMIN_API_KEY" http://localhost:8000/documents/<id>
```

Dua hal yang perlu diperiksa sebelum meng-ingest apa pun:

- **PDF hasil scan menghasilkan 0 karakter** dan masuk ke database sebagai
  dokumen kosong tanpa error apa pun. Bot lalu menjawab "tidak ditemukan"
  padahal aturannya ada. Periksa jumlah chunk-nya setelah ingest.
- **Jangan ingest dokumen yang memuat kredensial.** Isinya akan ter-embed dan
  bisa dikeluarkan bot ke siapa pun yang nomornya terdaftar.


## Relevansi dan eskalasi

`RELEVANCE_THRESHOLD` **bukan** penentu dijawab atau tidak. Dulu begitu, dan
tidak bisa bekerja: pada korpus nyata rentang skor pertanyaan yang layak
dijawab (0,19-0,65) bertumpang tindih penuh dengan yang seharusnya ditolak
(0,26-0,51).

```
0.511  "Siapa presiden Indonesia?"     di luar dokumen, tapi skornya TINGGI
0.190  "plafon mcu"                    pertanyaan sah, skornya RENDAH
```

Sebabnya struktural, bukan salah setel: pertanyaan pendek ter-embed buruk, dan
pada korpus kecil cosine similarity selalu menemukan sesuatu yang lumayan mirip.

Sekarang ambangnya hanya penghemat biaya (0,15) untuk menyaring kasus
benar-benar nihil. Penentuan "ditemukan atau tidak" diserahkan ke protokol
akurasi di `app/services/hr_prompt.py`, yang pada pengujian mengambil keputusan
benar di tiga kasus saat ambang mengambil yang salah.

**Jangan menaikkan nilai ini untuk "mengurangi halusinasi".** Yang terjadi
justru pertanyaan pendek dari pengguna WhatsApp berhenti dijawab, sementara
pertanyaan di luar cakupan tetap lolos.

**Keterbatasan yang diketahui:** kolom `escalated` di `conversation_logs`
sekarang hanya bernilai true kalau guardrail menghentikan sebelum LLM
dipanggil. Jawaban "tidak ditemukan" yang diputuskan LLM TIDAK tercatat sebagai
escalated, sehingga laporan celah dokumen jadi kurang lengkap.


## Flow percakapan WhatsApp (gate nomor terdaftar + sesi)

Pesan masuk dari WhatsApp (lewat `/webhook`) diproses worker dengan urutan:

1. Nomor chat pertama kali (atau sesi sebelumnya sudah expired - lihat `SESSION_TTL_SECONDS`
   di `.env`) -> worker cek nomor ke tabel `registered_numbers`:
   - Terdaftar -> balas pesan sambutan, mulai sesi baru (jam TTL mulai berjalan).
   - Tidak terdaftar -> balas pesan "nomor tidak terdaftar". Tidak ada sesi yang dibuat,
     jadi tiap pesan berikutnya dari nomor ini akan selalu dibalas pesan yang sama.
   - **Pesan yang memicu langkah ini sendiri TIDAK dijawab sebagai pertanyaan RAG.**
2. Kalau sesi sudah aktif -> pesan diproses normal lewat RAG (`app/services/chat_service.ask`),
   dan setiap pertanyaan yang dijawab memperpanjang TTL sesi (lihat `append_turn` di
   `app/repositories/session_repository.py`).
3. Kalau pesannya tepat berbunyi `SUDAH` -> sesi ditutup dan dibalas pesan penutup
   (status `session_ended`). Pencocokannya seluruh pesan, bukan substring, jadi
   "Apakah cuti saya sudah disetujui?" tetap diproses sebagai pertanyaan. Daftar
   keyword dan tabel keputusannya ada di `app/services/keyword_router.py`.
4. Begitu sesi expired, siklus balik ke langkah 1.

Setiap jawaban RAG diakhiri satu paragraf terpisah berbunyi
`Ada lagi yang mau ditanyakan? Kalau sudah cukup, ketik *SUDAH*.` Pesan sistem
(sapaan, "nomor tidak terdaftar", penutup sesi) sengaja TIDAK mendapat kalimat ini.
Matikan lewat `RESPONSE_CLOSING_ENABLED=false`.

Seluruh teks keluar dirapikan `app/services/outgoing_text.finalize()` - bold satu
asterisk, em dash jadi tanda hubung, baris kosong dirapatkan, bagian `Sumber:`
dipisah jadi paragraf sendiri. Aturannya di `app/utils/whatsapp_format.py`.

Kelola nomor terdaftar lewat endpoint admin (`X-Admin-Key` sesuai `ADMIN_API_KEY`):
```
GET    /registered-numbers
POST   /registered-numbers   {"phone_number": "6281234567890", "name": "Nama Karyawan"}
DELETE /registered-numbers/{phone_number}
```

**1 jalur:** `/chat/ask` dan `/webhook` sama-sama lewat `app.services.chat_service
.handle_incoming_message()` - gate nomor-terdaftar/sesi berlaku identik di keduanya.
Jadi kalau testing lewat Postman dengan `session_id` yang belum pernah dipakai (atau
sudah expired), response pertamanya adalah sapaan (`status: "greeted"` /
`"not_registered"`), bukan jawaban RAG untuk `question` yang kamu kirim - kirim ulang
request yang sama sekali lagi untuk dapat jawaban beneran. `session_id` yang dipakai
juga harus didaftarkan dulu lewat `POST /registered-numbers` (lihat di atas), kalau
tidak akan selalu dibalas pesan "nomor tidak terdaftar".

## Menjalankan test

```bash
docker compose exec api python -m pytest -q
```

Dijalankan di dalam container, bukan di mesin sendiri: di situlah dependensinya
lengkap, dan tidak ada venv yang perlu disamakan antar-mesin. Suite-nya tidak
menyentuh Postgres maupun Redis sama sekali (semua ketergantungan luar diganti
`Fake*`), jadi selesai dalam hitungan detik dan aman dijalankan sesering mungkin.

Kalau `tests/` baru saja berubah, image-nya perlu dibangun ulang dulu
(`docker compose up -d --build api`) - berkasnya disalin saat build, bukan
di-mount.

## Test tanpa WhatsApp dulu

Pakai `POST /chat/ask` (lihat bagian di atas). Jalurnya sama persis dengan
`/webhook`, jadi yang diuji memang alur yang sebenarnya - bukan implementasi
kedua yang bebas berperilaku lain.

## Pencatatan dan laporan

Semua dicatat di Postgres, dan itulah sumber kebenarannya:

| Tabel | Isi |
|---|---|
| `hr_sessions` | satu baris per sesi Tanya HR: mulai, selesai, sebab berhenti, jumlah pertanyaan |
| `conversation_logs` | satu baris per pertanyaan, tertaut ke `session_id` sesinya |
| `lesson_attempts` | satu baris per percobaan pelajaran: posisi, jawaban, status |

Laporan adalah **hasil ekspor**, bukan tempat penyimpanan. Konsekuensinya:
ekspor yang gagal atau terlewat tidak pernah berarti data hilang, dan
menjalankannya berkali-kali tidak menggandakan baris - tiap tab ditimpa utuh.

```bash
python scripts/export_report.py                      # semua tab
python scripts/export_report.py --dry-run            # lihat isinya, tidak menulis
python scripts/export_report.py --out /tmp/uji.xlsx  # tujuan lain
```

Hasilnya satu berkas `reports/laporan-integreta.xlsx` berisi tiga lembar.
Tidak butuh akun, kunci, maupun sambungan ke layanan mana pun - berkasnya
tinggal dibuka, dikirim lewat WhatsApp atau email, atau diseret ke Google
Sheet kalau memang perlu dibagikan daring.

Nomor WhatsApp sengaja ditulis sebagai teks, bukan angka: diubah jadi angka,
`081234567890` kehilangan nol di depannya dan tampil sebagai `8,12346E+10`.
Kolom durasi, token, dan kemiripan ditulis sebagai angka supaya bisa
dijumlah dan diurutkan.


## Catatan production (lihat deck "Risiko & Langkah Selanjutnya")

- Ganti `OPENROUTER_MODEL` dari `:free` ke tier berbayar, eval kualitas dulu
- Isi `WHATSAPP_APP_SECRET` (wajib - signature webhook tidak divalidasi kalau kosong)
- Ganti `ADMIN_API_KEY` dan `WHATSAPP_VERIFY_TOKEN` dari nilai default
- Pindahkan docker-compose ke VPS, tambah HTTPS asli (ganti ngrok)
- Tambah rate limiting per nomor WA & per endpoint webhook (belum ada di versi ini)
