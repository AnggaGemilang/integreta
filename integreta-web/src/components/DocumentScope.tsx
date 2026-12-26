"use client";

/**
 * Dokumen mana yang boleh dibaca satu agent tanya jawab.
 *
 * Tidak mencentang apa pun berarti SELURUH dokumen, bukan tidak satu pun.
 * Itu yang berguna: agent yang baru dibuat harus bisa menjawab sebelum ada
 * yang sempat memilihkan sumbernya. Bacaan sebaliknya akan menghasilkan agent
 * yang menjawab "tidak ditemukan di dokumen" untuk semua pertanyaan sambil
 * terlihat sehat-sehat saja - jadi perbedaannya ditulis di layar, bukan
 * dibiarkan ditebak.
 */

import { useCallback, useEffect, useState } from "react";
import { Alert, Badge, Button, Card, CardTitle, Problems, Spinner, cx } from "@/components/ui";
import type { DocumentOut } from "@/lib/types";

export function DocumentScope({ slug }: { slug: string }) {
  const [documents, setDocuments] = useState<DocumentOut[] | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [saved, setSaved] = useState<Set<number>>(new Set());
  const [problems, setProblems] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(false);

  const load = useCallback(async () => {
    setProblems([]);
    try {
      const [docsRes, scopeRes] = await Promise.all([
        fetch("/api/documents", { cache: "no-store" }),
        fetch(`/api/agents/${slug}/documents`, { cache: "no-store" }),
      ]);
      if (!docsRes.ok || !scopeRes.ok) throw new Error("Gagal memuat daftar dokumen");
      setDocuments((await docsRes.json()) as DocumentOut[]);
      const ids = new Set((await scopeRes.json()) as number[]);
      setSelected(ids);
      setSaved(ids);
    } catch (err) {
      setProblems([err instanceof Error ? err.message : "Gagal memuat daftar dokumen"]);
      setDocuments([]);
    }
  }, [slug]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
  }, [load]);

  function toggle(id: number) {
    setDone(false);
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function save() {
    setProblems([]);
    setDone(false);
    setSaving(true);
    try {
      const res = await fetch(`/api/agents/${slug}/documents`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ document_ids: [...selected] }),
      });
      if (!res.ok) {
        const payload = (await res.json().catch(() => null)) as { detail?: unknown } | null;
        const detail = payload?.detail;
        setProblems(
          Array.isArray(detail) ? detail.map(String) : [String(detail ?? `Gagal (${res.status})`)],
        );
        return;
      }
      setSaved(new Set(selected));
      setDone(true);
    } finally {
      setSaving(false);
    }
  }

  const dirty =
    selected.size !== saved.size || [...selected].some((id) => !saved.has(id));
  const all = selected.size === 0;

  return (
    <Card>
      <CardTitle hint="Agent ini hanya akan menjawab dari dokumen yang dicentang. Biarkan kosong kalau boleh membaca semuanya.">
        Sumber pengetahuan
      </CardTitle>

      {documents === null ? (
        <p className="flex items-center gap-2 text-sm text-fg-subtle">
          <Spinner /> Memuat dokumen...
        </p>
      ) : documents.length === 0 ? (
        <Alert tone="warning" title="Belum ada dokumen.">
          Unggah dulu di halaman Dokumen - tanpa itu agent ini tidak punya apa pun untuk
          dijadikan dasar jawaban.
        </Alert>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col divide-y divide-border overflow-hidden rounded-lg border border-border">
            {documents.map((doc) => {
              const checked = selected.has(doc.id);
              return (
                <label
                  key={doc.id}
                  className={cx(
                    "flex cursor-pointer items-center gap-3 px-3 py-2.5 transition-colors",
                    checked ? "bg-primary-subtle/40" : "hover:bg-surface-hover",
                  )}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggle(doc.id)}
                    className="h-4 w-4 shrink-0"
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm text-fg">{doc.title}</span>
                    <span className="text-xs text-fg-subtle">
                      {doc.chunk_count} potongan
                    </span>
                  </span>
                  {doc.chunk_count === 0 && (
                    <Badge tone="danger">tidak terbaca</Badge>
                  )}
                </label>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Button variant="primary" onClick={() => void save()} disabled={saving || !dirty}>
              {saving ? "Menyimpan..." : "Simpan sumber"}
            </Button>
            {selected.size > 0 && (
              <Button variant="ghost" onClick={() => { setSelected(new Set()); setDone(false); }}>
                Kosongkan
              </Button>
            )}
            <span className="text-xs text-fg-muted">
              {all
                ? "Tidak ada yang dicentang - agent membaca SEMUA dokumen."
                : `${selected.size} dari ${documents.length} dokumen.`}
            </span>
            {done && <span className="text-xs text-success-fg">tersimpan</span>}
          </div>

          {selected.size > 0 &&
            documents
              .filter((d) => selected.has(d.id))
              .every((d) => d.chunk_count === 0) && (
              <Alert tone="danger" title="Semua dokumen yang dipilih kosong.">
                Agent ini akan menjawab &ldquo;tidak ditemukan di dokumen&rdquo; untuk setiap
                pertanyaan. Biasanya penyebabnya PDF hasil pindai - isinya gambar, bukan teks.
              </Alert>
            )}

          <Problems items={problems} />
        </div>
      )}
    </Card>
  );
}
