-- Agent tanya jawab menjawab dari dokumen tertentu, bukan dari semuanya.
--
-- Sampai sekarang search_similar_chunks menyapu SELURUH dokumen milik tenant,
-- yang benar selama cuma ada satu agent tanya jawab. Begitu ada dua - katakanlah
-- satu untuk peraturan kepegawaian dan satu untuk SOP teknis - keduanya akan
-- menjawab dari korpus yang sama persis, dan yang satu akan mengutip dokumen
-- yang bukan urusannya. Kegagalannya tidak berisik: jawabannya tetap keluar,
-- rapi, dan bersumber - hanya saja dari dokumen yang salah.
--
-- Tidak ada baris untuk sebuah agent berarti "semua dokumen tenant ini". Itu
-- yang membuat migrasi ini tidak mengubah perilaku apa pun hari ini, dan yang
-- membuat agent baru langsung bisa menjawab sebelum seseorang sempat memilihkan
-- dokumennya.

CREATE TABLE IF NOT EXISTS agent_documents (
    tenant_id   BIGINT NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
    agent_id    BIGINT NOT NULL REFERENCES agents (id) ON DELETE CASCADE,
    document_id BIGINT NOT NULL,
    added_at    TIMESTAMPTZ NOT NULL DEFAULT now(),

    PRIMARY KEY (agent_id, document_id),

    -- Lewat kunci gabungan, bukan documents(id) saja: tanpa tenant_id di dalam
    -- referensinya, satu agent bisa ditautkan ke dokumen milik klien lain dan
    -- database akan menerimanya. Menghapus dokumen ikut melepas tautannya.
    CONSTRAINT agent_documents_document_fkey
        FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS agent_documents_document_idx
    ON agent_documents (tenant_id, document_id);
