-- Agent mana yang menyambut pesan pertama.
--
-- Hari ini jawabannya tersirat dan cuma ada satu: pesan pertama dari nomor
-- terdaftar otomatis membuka sesi Tanya HR, dan pesan berikutnya diperlakukan
-- sebagai pertanyaan. Dengan alur yang bisa dibuat admin, "pesan yang tidak
-- cocok trigger mana pun diapakan" berhenti menjadi tersirat dan menjadi
-- keputusan - jadi keputusannya ditulis, bukan ditebak dari urutan baris.
--
-- Diisi ke agent TANYA_HR oleh scripts/seed_agents.py, supaya perilakunya
-- sama persis seperti sebelumnya. NULL berarti tidak ada yang dibuka otomatis;
-- peserta disambut dan diberi tahu kata kunci apa yang tersedia.

ALTER TABLE tenants ADD COLUMN IF NOT EXISTS default_agent_id BIGINT REFERENCES agents (id);
