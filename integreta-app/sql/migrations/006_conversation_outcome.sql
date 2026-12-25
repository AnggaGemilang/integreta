-- Hasil sebenarnya dari satu pertanyaan.
--
-- Kolom `escalated` yang sudah ada hanya bernilai true kalau guardrail
-- berhenti SEBELUM LLM dipanggil. Kasus yang jauh lebih sering - LLM
-- dipanggil, lalu menjawab bahwa ketentuannya tidak ada di dokumen - selama
-- ini tercatat sama seperti pertanyaan yang benar-benar terjawab. Akibatnya
-- laporan tingkat keberhasilan lebih tinggi daripada kenyataannya.
--
-- `escalated` sengaja TIDAK dihapus: artinya tetap jelas dan pasti (guardrail
-- berhenti duluan), dan dashboard yang sudah memakainya tidak ikut rusak.
--
--   answered   terjawab dari dokumen
--   escalated  guardrail berhenti sebelum LLM
--   no_basis   LLM menjawab, tapi dasarnya tidak ada di dokumen (perkiraan)
--   failed     jawaban gagal disusun
--
-- NULL untuk baris lama yang dicatat sebelum kolom ini ada. Dibiarkan NULL,
-- bukan ditebak mundur - menebak akan membuat laporan lama terlihat pasti
-- padahal tidak.

ALTER TABLE conversation_logs
    ADD COLUMN IF NOT EXISTS outcome TEXT
        CHECK (outcome IN ('answered', 'escalated', 'no_basis', 'failed'));

CREATE INDEX IF NOT EXISTS conversation_logs_outcome_idx
    ON conversation_logs (outcome, created_at DESC);
