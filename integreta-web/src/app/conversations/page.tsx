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
        <h1 className="text-xl font-semibold text-slate-900">Log Percakapan</h1>
        <p className="text-sm text-slate-500">
          Riwayat tanya-jawab bot. Baris bertanda <span className="font-medium text-red-700">di-escalate</span>{" "}
          adalah pertanyaan yang TIDAK terjawab dokumen - masukan paling berharga untuk melengkapi korpus.
        </p>
      </div>

      <div className="flex items-end gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="senderFilter" className="text-xs font-medium text-slate-600">
            Filter nomor pengirim
          </label>
          <input
            id="senderFilter"
            value={senderFilter}
            onChange={(e) => setSenderFilter(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && applyFilter()}
            className="w-56 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            placeholder="628123456789"
          />
        </div>
        <button
          onClick={applyFilter}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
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
            className="text-sm font-medium text-slate-500 hover:underline"
          >
            Bersihkan filter
          </button>
        )}
      </div>

      {error && (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 font-medium">Waktu</th>
              <th className="px-4 py-2 font-medium">Nomor</th>
              <th className="px-4 py-2 font-medium">Pertanyaan</th>
              <th className="px-4 py-2 font-medium">Jawaban</th>
              <th className="px-4 py-2 font-medium">Similarity</th>
              <th className="px-4 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {page === null && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                  Memuat...
                </td>
              </tr>
            )}
            {page?.items.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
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
                  className={`cursor-pointer hover:bg-slate-50 ${log.escalated ? "bg-red-50/50" : ""}`}
                >
                  <td className="px-4 py-2 whitespace-nowrap text-slate-600">
                    {formatDate(log.created_at)}
                  </td>
                  <td className="px-4 py-2 font-mono text-xs text-slate-700">{log.sender_id}</td>
                  <td className="px-4 py-2 text-slate-900">
                    {expanded ? log.question : truncate(log.question)}
                  </td>
                  <td className="px-4 py-2 text-slate-700">
                    {expanded ? log.answer ?? "-" : truncate(log.answer)}
                  </td>
                  <td className="px-4 py-2 text-slate-600">
                    {log.top_similarity != null ? log.top_similarity.toFixed(3) : "-"}
                  </td>
                  <td className="px-4 py-2">
                    {log.escalated ? (
                      <span className="rounded bg-red-100 px-1.5 py-0.5 text-xs font-medium text-red-700">
                        Di-escalate
                      </span>
                    ) : (
                      <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-medium text-emerald-700">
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

      <div className="flex items-center justify-between text-sm text-slate-600">
        <span>
          Halaman {currentPage} dari {totalPages} - total {total} log
        </span>
        <div className="flex gap-2">
          <button
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            disabled={offset === 0}
            className="rounded-md border border-slate-300 px-3 py-1.5 font-medium disabled:opacity-40"
          >
            Sebelumnya
          </button>
          <button
            onClick={() => setOffset(offset + PAGE_SIZE)}
            disabled={offset + PAGE_SIZE >= total}
            className="rounded-md border border-slate-300 px-3 py-1.5 font-medium disabled:opacity-40"
          >
            Berikutnya
          </button>
        </div>
      </div>
    </div>
  );
}
