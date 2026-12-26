"use client";

import { useCallback, useEffect, useState } from "react";
import type { ConversationLogPage } from "@/lib/types";

const PAGE_SIZE = 20;

function formatDate(iso: string) {
  return new Date(iso).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
}

function truncate(text: string | null, max = 80) {
  if (!text) return "-";
  return text.length > max ? `${text.slice(0, max)}...` : text;
}

export default function ConversationsPage() {
  const [senderFilter, setSenderFilter] = useState("");
  const [appliedSender, setAppliedSender] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<ConversationLogPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (appliedSender) params.set("sender_id", appliedSender);
      const res = await fetch(`/api/conversations?${params}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat log percakapan (${res.status})`);
      setPage((await res.json()) as ConversationLogPage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat log percakapan");
      setPage({ items: [], total: 0, limit: PAGE_SIZE, offset: 0 });
    }
  }, [appliedSender, offset]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on filter/page change
    void load();
  }, [load]);

  function applyFilter() {
    setOffset(0);
    setAppliedSender(senderFilter.trim());
  }

  const total = page?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">Log Percakapan</h1>
        <p className="mt-1.5 text-sm leading-relaxed text-fg-muted">
          Riwayat tanya-jawab bot. Baris bertanda <span className="font-medium text-danger-fg">di-escalate</span>{" "}
          adalah pertanyaan yang TIDAK terjawab dokumen - masukan paling berharga untuk melengkapi korpus.
        </p>
      </div>

      <div className="flex items-end gap-3 rounded-xl border border-border bg-surface p-5 shadow-sm">
        <div className="flex flex-col gap-1">
          <label htmlFor="senderFilter" className="text-xs font-medium text-fg-muted">
            Filter nomor pengirim
          </label>
          <input
            id="senderFilter"
            value={senderFilter}
            onChange={(e) => setSenderFilter(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && applyFilter()}
            className="w-56 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            placeholder="628123456789"
          />
        </div>
        <button
          onClick={applyFilter}
          className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-fg hover:bg-primary-hover"
        >
          Terapkan
        </button>
        {appliedSender && (
          <button
            onClick={() => {
              setSenderFilter("");
              setAppliedSender("");
              setOffset(0);
            }}
            className="text-sm font-medium text-fg-muted hover:underline"
          >
            Bersihkan filter
          </button>
        )}
      </div>

      {error && (
        <p className="rounded-md bg-danger-subtle px-3 py-2 text-sm text-danger-fg">{error}</p>
      )}

      <div className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full text-left text-sm">
          <thead className="bg-bg-subtle text-xs uppercase tracking-wide text-fg-muted">
            <tr>
              <th className="px-4 py-2 font-medium">Waktu</th>
              <th className="px-4 py-2 font-medium">Nomor</th>
              <th className="px-4 py-2 font-medium">Pertanyaan</th>
              <th className="px-4 py-2 font-medium">Jawaban</th>
              <th className="px-4 py-2 font-medium">Similarity</th>
              <th className="px-4 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {page === null && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-fg-subtle">
                  Memuat...
                </td>
              </tr>
            )}
            {page?.items.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-fg-subtle">
                  Tidak ada log percakapan.
                </td>
              </tr>
            )}
            {page?.items.map((log) => {
              const expanded = expandedId === log.id;
              return (
                <tr
                  key={log.id}
                  onClick={() => setExpandedId(expanded ? null : log.id)}
                  className={`cursor-pointer hover:bg-bg-subtle ${log.escalated ? "bg-danger-subtle/50" : ""}`}
                >
                  <td className="px-4 py-2 whitespace-nowrap text-fg-muted">
                    {formatDate(log.created_at)}
                  </td>
                  <td className="px-4 py-2 font-mono text-xs text-fg">{log.sender_id}</td>
                  <td className="px-4 py-2 text-fg">
                    {expanded ? log.question : truncate(log.question)}
                  </td>
                  <td className="px-4 py-2 text-fg">
                    {expanded ? log.answer ?? "-" : truncate(log.answer)}
                  </td>
                  <td className="px-4 py-2 text-fg-muted">
                    {log.top_similarity != null ? log.top_similarity.toFixed(3) : "-"}
                  </td>
                  <td className="px-4 py-2">
                    {log.escalated ? (
                      <span className="rounded bg-danger-subtle px-1.5 py-0.5 text-xs font-medium text-danger-fg">
                        Di-escalate
                      </span>
                    ) : (
                      <span className="rounded bg-success-subtle px-1.5 py-0.5 text-xs font-medium text-success-fg">
                        Terjawab
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-sm text-fg-muted">
        <span>
          Halaman {currentPage} dari {totalPages} - total {total} log
        </span>
        <div className="flex gap-2">
          <button
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            disabled={offset === 0}
            className="rounded-md border border-border px-3 py-1.5 font-medium disabled:opacity-40"
          >
            Sebelumnya
          </button>
          <button
            onClick={() => setOffset(offset + PAGE_SIZE)}
            disabled={offset + PAGE_SIZE >= total}
            className="rounded-md border border-border px-3 py-1.5 font-medium disabled:opacity-40"
          >
            Berikutnya
          </button>
        </div>
      </div>
    </div>
  );
}
