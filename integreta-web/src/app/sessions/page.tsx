"use client";

import { useCallback, useEffect, useState } from "react";
import type { SessionOut, SessionSummary } from "@/lib/types";

function formatTtl(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return `${minutes}m ${rest}s`;
}

export default function SessionsPage() {
  const [sessions, setSessions] = useState<SessionSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<SessionOut | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [closingId, setClosingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch("/api/sessions", { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat sesi aktif (${res.status})`);
      setSessions((await res.json()) as SessionSummary[]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat sesi aktif");
      setSessions([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
    const interval = setInterval(load, 15000);
    return () => clearInterval(interval);
  }, [load]);

  async function openDetail(senderId: string) {
    setSelected(senderId);
    setDetail(null);
    setDetailError(null);
    try {
      const res = await fetch(`/api/sessions/${senderId}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat riwayat sesi (${res.status})`);
      setDetail((await res.json()) as SessionOut);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Gagal memuat riwayat sesi");
    }
  }

  async function closeSession(senderId: string) {
    if (!confirm(`Tutup paksa sesi ${senderId}?`)) return;
    setClosingId(senderId);
    try {
      const res = await fetch(`/api/sessions/${senderId}`, { method: "DELETE" });
      if (!res.ok) throw new Error(`Gagal menutup sesi (${res.status})`);
      if (selected === senderId) {
        setSelected(null);
        setDetail(null);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menutup sesi");
    } finally {
      setClosingId(null);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">Sesi Aktif</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-fg-muted">
            Sesi percakapan WhatsApp yang sedang berlangsung di Redis. Hilang
            sendiri setelah TTL habis - daftar ini berubah tanpa ada yang
            melakukan apa-apa.
          </p>
        </div>

        {error && (
          <p className="rounded-md bg-danger-subtle px-3 py-2 text-sm text-danger-fg">{error}</p>
        )}

        <div className="overflow-hidden rounded-lg border border-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="bg-bg-subtle text-xs uppercase tracking-wide text-fg-muted">
              <tr>
                <th className="px-4 py-2 font-medium">Nomor</th>
                <th className="px-4 py-2 font-medium">Giliran</th>
                <th className="px-4 py-2 font-medium">Sisa TTL</th>
                <th className="px-4 py-2 font-medium" />
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {sessions === null && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-fg-subtle">
                    Memuat...
                  </td>
                </tr>
              )}
              {sessions?.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-fg-subtle">
                    Tidak ada sesi aktif.
                  </td>
                </tr>
              )}
              {sessions?.map((s) => (
                <tr
                  key={s.sender_id}
                  onClick={() => openDetail(s.sender_id)}
                  className={`cursor-pointer hover:bg-bg-subtle ${
                    selected === s.sender_id ? "bg-bg-subtle" : ""
                  }`}
                >
                  <td className="px-4 py-2 font-mono text-xs text-fg">{s.sender_id}</td>
                  <td className="px-4 py-2 text-fg-muted">{s.turn_count}</td>
                  <td className="px-4 py-2 text-fg-muted">{formatTtl(s.ttl_seconds)}</td>
                  <td className="px-4 py-2 text-right">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        closeSession(s.sender_id);
                      }}
                      disabled={closingId === s.sender_id}
                      className="text-sm font-medium text-danger-fg hover:underline disabled:opacity-50"
                    >
                      {closingId === s.sender_id ? "Menutup..." : "Tutup"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-5 shadow-sm">
        <span className="text-xs font-medium uppercase tracking-wide text-fg-subtle">
          Riwayat sesi
        </span>
        {!selected && <p className="text-sm text-fg-subtle">Pilih sesi di tabel kiri.</p>}
        {selected && detailError && (
          <p className="rounded-md bg-danger-subtle px-3 py-2 text-sm text-danger-fg">{detailError}</p>
        )}
        {selected && !detail && !detailError && (
          <p className="text-sm text-fg-subtle">Memuat...</p>
        )}
        {detail && detail.history.length === 0 && (
          <p className="text-sm text-fg-subtle">Belum ada riwayat pada sesi ini.</p>
        )}
        {detail && detail.history.length > 0 && (
          <ul className="flex flex-col gap-2">
            {detail.history.map((turn, i) => (
              <li
                key={i}
                className={`rounded p-2 text-sm whitespace-pre-wrap ${
                  turn.role === "user" ? "bg-bg-subtle text-fg" : "bg-primary-subtle text-sky-900"
                }`}
              >
                <span className="mb-1 block text-xs font-medium uppercase tracking-wide opacity-60">
                  {turn.role === "user" ? "Pengguna" : "Bot"}
                </span>
                {turn.text}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
