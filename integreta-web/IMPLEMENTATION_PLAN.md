# Integreta Web - Rencana Implementasi

Dashboard admin untuk backend **Integreta Company Regulations**
(`~/Documents/integreta-app`), chatbot WhatsApp tanya-jawab peraturan
perusahaan berbasis RAG.

Dokumen ini ditulis supaya bisa dikerjakan di sesi terpisah, paralel dengan
pekerjaan backend. Seluruh kontrak API di bawah diambil langsung dari kode
backend per 25 Desember 2026, bukan dari ingatan atau asumsi.

---

## 1. Untuk siapa aplikasi ini

Bukan untuk karyawan umum - mereka memakai WhatsApp. Penggunanya tim HR dan
admin, dengan empat kebutuhan:

1. Mengelola nomor karyawan yang boleh memakai bot
2. Mengelola dokumen peraturan yang di-ingest
3. Memeriksa riwayat percakapan untuk audit dan evaluasi kualitas jawaban
4. Menguji pertanyaan tanpa harus lewat WhatsApp

---

## 2. Keputusan teknologi

**Next.js (App Router) + TypeScript + Tailwind.**

Alasan utamanya bukan selera, tapi keamanan: backend hanya punya satu
shared secret `X-Admin-Key` untuk SELURUH endpoint admin. Kalau frontend
memanggil FastAPI langsung dari browser, kunci itu ikut terkirim dari sisi
klien dan bisa dibaca siapa pun lewat devtools - artinya siapa pun yang
pernah membuka dashboard bisa menghapus dokumen dan membaca seluruh log
percakapan selamanya.

Next.js Route Handler dipakai sebagai proxy tipis: browser memanggil
`/api/*` milik Next, Next yang memanggil FastAPI sambil menyisipkan
`X-Admin-Key` dari environment server. Kunci tidak pernah sampai ke browser.

Kalau nanti backend sudah punya autentikasi per-pengguna, lapisan proxy ini
tinggal dilepas - bukan pekerjaan yang terbuang.

Pilihan lain yang ditolak dan alasannya:
- **React + Vite murni**: tidak punya sisi server, jadi `X-Admin-Key` pasti
  bocor ke browser. Baru layak kalau backend sudah punya auth sungguhan.
- **Jinja/HTMX di dalam FastAPI**: paling hemat, tapi mencampur frontend ke
  repo backend yang sedang aktif berubah dan menyulitkan kerja paralel.

---

## 3. Kontrak API backend

Base URL default: `http://localhost:8000`.
Semua endpoint bertanda ADMIN memerlukan header `X-Admin-Key`.

### Health
```
GET /health  ->  {"status": "ok"}
```

### Nomor terdaftar (ADMIN)
```
GET    /registered-numbers        -> [{phone_number, name, created_at}]
POST   /registered-numbers        <- {phone_number, name?}        -> 201
DELETE /registered-numbers/{phone_number}                          -> 204 | 404
```

### Dokumen (ADMIN)
```
GET    /documents                 -> [{id, title, source_path, version,
                                        uploaded_at, chunk_count}]
GET    /documents/{id}            -> DocumentOut | 404
POST   /documents                 <- multipart: file, title?, version?
                                   -> 201 {document_id, status}
                                   format: .pdf .docx .txt .md
DELETE /documents/{id}                                             -> 204 | 404
```

### Log percakapan (ADMIN)
```
GET /conversations?sender_id=&limit=50&offset=0
    -> [{id, sender_id, question, answer, escalated, top_similarity,
         model_used, prompt_tokens, completion_tokens, reasoning_tokens,
         created_at}]
    limit maksimum 200
GET /conversations/{log_id}       -> ConversationLogOut | 404
```

### Sesi (ADMIN)
```
GET    /sessions/{session_id}     -> {sender_id, history: [{role, text}]}
DELETE /sessions/{session_id}     -> 204
```
`session_id` adalah nomor WhatsApp pengirim.

### Uji tanya-jawab
```
POST /chat/ask   <- {session_id, question}
                 -> {reply, messages[], status, escalated?, top_similarity?,
                     matched_chunks[], usage?}
     status: "greeted" | "not_registered" | "answered" | "session_ended"
           | "lesson_started" | "lesson_step" | "lesson_completed"
```
Endpoint ini melewati gate yang sama dengan WhatsApp. Jadi pesan pertama pada
sebuah `session_id` SELALU dibalas sapaan, bukan jawaban - itu perilaku yang
benar, bukan bug. Pertanyaan sungguhan baru dijawab pada pesan kedua.

**Perubahan 25 Des 2026 (menambah, tidak merusak).** Mesin pelajaran sudah
tersambung, dan satu giliran pelajaran bisa berupa BEBERAPA pesan sekaligus -
gambar soal lalu pertanyaannya.

- `reply` tetap ada dan tetap satu string berisi gabungan teksnya. Kode yang
  sudah menampilkan `reply` tidak perlu diubah sama sekali.
- `messages[]` berisi bentuk aslinya dan boleh kosong. Isinya salah satu dari:
  `{type: "text", text}` atau `{type: "image"|"video", url, caption?}`.
  Kosong berarti balasannya memang cuma satu teks biasa.
- Tiga `status` baru di atas muncul kalau pesan uji memicu pelajaran (kata
  kunci `MULAI`). Perlakukan status yang tidak dikenal sebagai teks biasa,
  jangan dijadikan error.

Untuk halaman uji tanya-jawab, tampilkan `messages[]` kalau ada (supaya gambar
soal ikut terlihat) dan jatuhkan ke `reply` kalau kosong.

---

## 4. Yang harus disiapkan backend lebih dulu

> **STATUS 25 Des 2026: KEEMPATNYA SUDAH SELESAI DI BACKEND.**
> Seluruh blokir di bawah sudah dikerjakan dan diverifikasi terhadap Postgres
> dan Redis sungguhan. Bagian ini dibiarkan sebagai catatan sejarah; kontrak
> terbarunya ada di Bagian 3 dan Bagian 4.5.

### 4.1 CORS - BLOKIR TOTAL
`app/main.py` belum memasang `CORSMiddleware`. Tanpa itu, panggilan dari
browser ditolak. Catatan: dengan pola proxy di Bagian 2, yang memanggil
FastAPI adalah server Next, bukan browser - jadi CORS hanya dibutuhkan kalau
nanti memutuskan memanggil langsung. Pastikan dulu polanya sebelum meminta
perubahan ini.

### 4.2 Field karyawan belum terekspos - BLOKIR layar Karyawan
Tabel `registered_numbers` sudah punya kolom `employee_id`, `department`,
`cohort`, `area`, `is_active` (migrasi `002_employee_fields.sql`), tetapi
`app/schemas/employee.py` dan `app/repositories/employee_repository.py`
**belum membacanya**. API masih mengembalikan tiga kolom lama saja.

Yang diminta ke backend: ekspos kelima kolom itu di `RegisteredNumberIn` /
`RegisteredNumberOut`, dan tambahkan endpoint ubah (`PATCH`) - sekarang hanya
ada create dan delete, jadi mengubah departemen seseorang mustahil tanpa
menghapus lalu membuat ulang.

### 4.3 Tidak ada total count - BLOKIR paginasi
`GET /conversations` mengembalikan array polos tanpa jumlah total, sehingga
frontend tidak bisa menampilkan "halaman 3 dari 12". Minta backend membungkus
responsnya, atau sementara pakai paginasi gaya "muat lebih banyak" yang tidak
butuh total.

### 4.4 Tidak ada daftar sesi aktif - BLOKIR layar Sesi
Hanya ada `GET /sessions/{id}`, tidak ada `GET /sessions`. Dashboard tidak bisa
menampilkan siapa saja yang sedang punya sesi aktif. Sesi disimpan di Redis
dengan prefix `session:`, jadi backend perlu endpoint daftar.

### 4.5 Kontrak final setelah perubahan

```
GET   /registered-numbers?include_inactive=true
      -> [{phone_number, name, employee_id, department, cohort, area,
           is_active, created_at}]
GET   /registered-numbers/{phone_number}    -> RegisteredNumberOut | 404
POST  /registered-numbers                   <- seluruh field, phone_number wajib
PATCH /registered-numbers/{phone_number}    <- sebagian field  -> 200 | 404
      field yang tidak dikirim DIBIARKAN, tidak di-set null
DELETE /registered-numbers/{phone_number}   -> 204 | 404

GET   /conversations?sender_id=&limit=50&offset=0
      -> {items: [...], total: int, limit: int, offset: int}
      PERHATIAN: bentuknya berubah dari array polos jadi objek berpembungkus.

GET   /sessions   -> [{sender_id, turn_count, ttl_seconds}]
      Daftar berubah sendiri seiring TTL habis, tanpa ada yang melakukan apa pun.
```

CORS tersedia lewat `CORS_ALLOW_ORIGINS` di `.env` backend (dipisah koma),
**mati secara default**. Biarkan mati kalau memakai pola proxy sisi server
seperti Bagian 2 - itu pilihan yang lebih aman.

Catatan perilaku yang perlu dipegang frontend:
- Menonaktifkan karyawan memakai `PATCH {is_active: false}`, **bukan** DELETE.
  Riwayat percakapan dan attempt lesson masih merujuk orang itu.
- Karyawan dengan `is_active=false` tidak lolos gate bot: pesannya dibalas
  "nomor tidak terdaftar".
- `phone_number` tidak bisa diubah lewat PATCH. Itu primary key sekaligus
  kunci pencocokan pesan masuk.

---

## 5. Cakupan per fase

### Fase 1 - kerangka dan hal yang tidak terblokir
- Inisialisasi Next.js + TypeScript + Tailwind
- Proxy `/api/*` ke FastAPI dengan penyisipan `X-Admin-Key` di sisi server
- Layout dashboard: sidebar, header, status koneksi backend dari `/health`
- Halaman **Dokumen**: daftar, unggah, hapus. Tidak terblokir apa pun.
- Halaman **Uji Chat**: form `session_id` + pertanyaan, tampilkan balasan,
  `top_similarity`, status, dan chunk yang terambil. Tidak terblokir.

### Fase 2 - butuh 4.2
- Halaman **Karyawan**: tabel nomor terdaftar, tambah, ubah, nonaktifkan.
  Pakai `is_active` untuk menonaktifkan, bukan menghapus - riwayat percakapan
  dan attempt lesson masih merujuk orang itu.

### Fase 3 - butuh 4.3
- Halaman **Log Percakapan**: tabel, filter nomor, paginasi, detail satu baris.
  Tandai jelas baris `escalated=true` - itu pertanyaan yang TIDAK terjawab
  dokumen dan merupakan masukan paling berharga untuk melengkapi korpus.

### Fase 4 - butuh 4.4
- Halaman **Sesi Aktif**: daftar, lihat riwayat, tutup paksa.

### Di luar cakupan untuk sekarang
- Manajemen konten lesson (microlearning). Arsitekturnya belum diputuskan -
  rencana saat ini memakai Google Sheet sebagai editor dengan perintah sync,
  bukan form web. Jangan dibangun sampai keputusan itu final.
- Autentikasi per-pengguna. Belum ada di backend.
- Grafik dan analitik. Tunggu sampai ada data sungguhan.

---

## 6. Catatan desain yang tidak boleh dilewatkan

**Nomor WhatsApp wajib format internasional.** `6283195008217`, bukan
`083195008217`. Nomor pengirim dari webhook berformat internasional, jadi
nomor berawalan `0` tidak akan pernah cocok dan orangnya selalu dibalas
"nomor tidak terdaftar". Validasi ini harus ada di form, dengan pesan yang
menjelaskan alasannya - bukan sekadar "format salah".

**Dokumen hasil scan menghasilkan 0 chunk.** PDF berisi gambar lolos unggah
tanpa error apa pun, lalu bot menjawab "tidak ditemukan" padahal aturannya
ada. Tampilkan `chunk_count` di daftar dokumen dan beri peringatan mencolok
kalau nilainya 0. Ini satu-satunya petunjuk yang dipunyai admin.

**Dokumen contoh diberi penanda `[CONTOH FIKTIF]` di judulnya.** Isinya aturan
karangan untuk pengembangan. Tandai berbeda di daftar dokumen, dan ingatkan
bahwa semuanya harus dihapus sebelum karyawan sungguhan memakai sistem.

**Jangan pernah menampilkan `X-Admin-Key` di antarmuka**, termasuk di halaman
pengaturan atau pesan error.

**Balasan bot memakai format WhatsApp, bukan Markdown.** Tebal memakai satu
asterisk `*begini*`. Kalau balasan dirender di web, perlu konversi khusus -
renderer Markdown biasa akan menampilkannya sebagai miring, bukan tebal.

---

## 7. Yang perlu diputuskan pemilik project

1. **Dashboard ini diakses dari mana?** Hanya laptop admin di jaringan kantor,
   atau dari internet? Jawabannya mengubah kebutuhan autentikasi secara
   mendasar - proxy tanpa login cukup untuk yang pertama, sama sekali tidak
   cukup untuk yang kedua.
2. **Siapa yang memakai?** Kalau lebih dari satu orang dan jejak audit penting,
   `X-Admin-Key` bersama tidak memadai: semua tindakan tercatat sebagai pelaku
   yang sama.
3. **Bahasa antarmuka** - Indonesia atau Inggris. Backend berbahasa Indonesia,
   termasuk pesan ke pengguna.
4. **Apakah unggah dokumen lewat web memang diinginkan?** Sekarang ingest
   dilakukan lewat CLI oleh orang teknis. Membuka unggah ke admin HR berarti
   menerima risiko dokumen berisi kredensial ikut ter-ingest - ini sudah
   pernah hampir terjadi.

---

## 8. Cara kerja paralel tanpa bentrok

- Repo ini (`integreta-web`) terpisah dari `integreta-app`. Sesi web sebaiknya
  **tidak mengubah file backend**.
- Kebutuhan perubahan backend dicatat sebagai permintaan di Bagian 4, lalu
  dikerjakan sesi backend.
- Untuk menghindari saling tunggu, Fase 1 dikerjakan lebih dulu - dua
  halamannya tidak bergantung perubahan backend apa pun.
- Backend dijalankan lokal: Postgres di port **5433** (container `integreta-postgres`),
  Redis di **6379**, API `uvicorn app.main:app --reload` di **8000**.
  Virtualenv Linux ada di `integreta-app/.venv-linux` - `.venv` yang lama
  dibuat di Windows dan tidak jalan di Linux.
