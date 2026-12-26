"use client";

import { useCallback, useEffect, useState } from "react";
import type {
  AgentOut,
  BroadcastOut,
  BroadcastPreview,
  RecipientOut,
  RegisteredNumberOut,
  RegisteredNumberPage,
} from "@/lib/types";

/** Backend memaginasi /registered-numbers (lihat employees/page.tsx - tenant
 * bisa punya 500-1000 karyawan), tapi daftar pilih penerima di sini memang
 * butuh SEMUANYA sekaligus - tidak ada versi "pilih dari sebagian" yang masuk
 * akal untuk broadcast. Jadi diambil per 200 (batas maksimum API) sampai
 * habis, bukan satu payload raksasa sekaligus atau diam-diam terpotong di
 * baris ke-50 (default limit) tanpa orangnya sadar sisanya tidak ikut
 * terkirim. */
async function fetchAllActiveNumbers(): Promise<RegisteredNumberOut[]> {
  const items: RegisteredNumberOut[] = [];
  let offset = 0;
  for (;;) {
    const res = await fetch(
      `/api/registered-numbers?include_inactive=false&limit=200&offset=${offset}`,
      { cache: "no-store" },
    );
    if (!res.ok) throw new Error("Gagal memuat data broadcast");
    const page = (await res.json()) as RegisteredNumberPage;
    items.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0 || offset >= page.total) break;
  }
  return items;
}

async function problemsFrom(res: Response): Promise<string[]> {
  const payload = (await res.json().catch(() => null)) as { detail?: unknown } | null;
  const detail = payload?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d) =>
      typeof d === "string" ? d : ((d as { msg?: string }).msg ?? JSON.stringify(d)),
    );
  }
  if (typeof detail === "string") return [detail];
  return [`Permintaan ditolak (${res.status})`];
}

function when(iso: string | null) {
  return iso ? new Date(iso).toLocaleString("id-ID", { dateStyle: "short", timeStyle: "short" }) : "-";
}

export default function BroadcastPage() {
  const [numbers, setNumbers] = useState<RegisteredNumberOut[] | null>(null);
  const [agents, setAgents] = useState<AgentOut[]>([]);
  const [history, setHistory] = useState<BroadcastOut[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [kind, setKind] = useState<"agent" | "text">("agent");
  const [agentSlug, setAgentSlug] = useState("");
  const [message, setMessage] = useState("");

  const [preview, setPreview] = useState<BroadcastPreview | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);
  const [recipients, setRecipients] = useState<RecipientOut[]>([]);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [numberRows, a, h] = await Promise.all([
        fetchAllActiveNumbers(),
        fetch("/api/agents", { cache: "no-store" }),
        fetch("/api/broadcasts?limit=20", { cache: "no-store" }),
      ]);
      if (!a.ok || !h.ok) throw new Error("Gagal memuat data broadcast");
      setNumbers(numberRows);
      const agentRows = (await a.json()) as AgentOut[];
      setAgents(agentRows.filter((x) => x.enabled && x.current_version !== null));
      setHistory((await h.json()) as BroadcastOut[]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat data broadcast");
      setNumbers([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
  }, [load]);

  function toggle(phone: string) {
    setPreview(null);
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(phone)) next.delete(phone);
      else next.add(phone);
      return next;
    });
  }

  function toggleAll() {
    setPreview(null);
    setSelected((current) =>
      current.size === (numbers?.length ?? 0)
        ? new Set()
        : new Set((numbers ?? []).map((n) => n.phone_number)),
    );
  }

  function body() {
    return {
      kind,
      agent_slug: kind === "agent" ? agentSlug : undefined,
      message: kind === "text" ? message : undefined,
      recipients: [...selected],
      created_by: "dashboard",
    };
  }

  async function runPreview() {
    setProblems([]);
    setBusy(true);
    try {
      const res = await fetch("/api/broadcasts/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body()),
      });
      if (!res.ok) {
        setProblems(await problemsFrom(res));
        return;
      }
      setPreview((await res.json()) as BroadcastPreview);
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    setProblems([]);
    setBusy(true);
    try {
      const res = await fetch("/api/broadcasts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body()),
      });
      if (!res.ok) {
        setProblems(await problemsFrom(res));
        return;
      }
      setSelected(new Set());
      setPreview(null);
      await load();
    } finally {
      setBusy(false);
    }
  }

  async function openRecipients(id: number) {
    if (openId === id) {
      setOpenId(null);
      return;
    }
    const res = await fetch(`/api/broadcasts/${id}/recipients`, { cache: "no-store" });
    setRecipients(res.ok ? ((await res.json()) as RecipientOut[]) : []);
    setOpenId(id);
  }

  const canSend = selected.size > 0 && (kind === "text" ? message.trim() !== "" : agentSlug !== "");

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">Broadcast</h1>
        <p className="mt-1.5 text-sm leading-relaxed text-fg-muted">
          Memulai alur dari sisi kita, menggantikan pesan pemicu yang biasanya diketik
          karyawan. Penerima langsung menerima pesan intro agent, lalu tinggal membalas
          seperti biasa. Pengiriman diberi jeda - jangan tutup halaman ini kalau ingin
          melihat kemajuannya, tapi prosesnya tetap jalan di latar.
        </p>
      </div>

      {error && <div className="rounded-md bg-danger-subtle px-3 py-2 text-sm text-danger-fg">{error}</div>}

      <section className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-5 shadow-sm">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="kind" className="text-xs font-medium text-fg-muted">
              Kirim apa
            </label>
            <select
              id="kind"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value as "agent" | "text");
                setPreview(null);
              }}
              className="w-52 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            >
              <option value="agent">Mulai agent</option>
              <option value="text">Pesan teks biasa</option>
            </select>
          </div>
          {kind === "agent" ? (
            <div className="flex flex-col gap-1">
              <label htmlFor="agent" className="text-xs font-medium text-fg-muted">
                Agent
              </label>
              <select
                id="agent"
                value={agentSlug}
                onChange={(e) => setAgentSlug(e.target.value)}
                className="w-72 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
              >
                <option value="">- pilih agent -</option>
                {agents.map((a) => (
                  <option key={a.slug} value={a.slug}>
                    {a.name} ({a.trigger_text})
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div className="flex flex-1 flex-col gap-1">
              <label htmlFor="message" className="text-xs font-medium text-fg-muted">
                Pesan (format WhatsApp: *tebal*, _miring_)
              </label>
              <textarea
                id="message"
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                rows={3}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
              />
            </div>
          )}
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => void runPreview()}
            disabled={busy || !canSend}
            className="rounded-md border border-border px-4 py-2 text-sm font-medium text-fg hover:bg-bg-subtle disabled:opacity-50"
          >
            Pratinjau
          </button>
          <button
            onClick={() => void send()}
            disabled={busy || !canSend || preview === null}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-fg hover:bg-primary-hover disabled:opacity-50"
            title={preview === null ? "Pratinjau dulu sebelum mengirim" : undefined}
          >
            {busy ? "Mengirim..." : `Kirim ke ${selected.size} nomor`}
          </button>
          <span className="text-xs text-fg-muted">{selected.size} nomor dipilih</span>
        </div>

        {preview && (
          <div className="rounded-md bg-bg-subtle px-3 py-2 text-sm text-fg">
            <strong>{preview.will_send}</strong> dari {preview.total} nomor akan menerima.
            {preview.inactive.length > 0 && (
              <div className="text-warning-fg">
                {preview.inactive.length} dilewati karena nonaktif:{" "}
                {preview.inactive.slice(0, 5).join(", ")}
                {preview.inactive.length > 5 && " ..."}
              </div>
            )}
            {preview.in_another_flow.length > 0 && (
              <div className="text-warning-fg">
                {preview.in_another_flow.length} sedang di tengah alur lain dan dilewati
                supaya kemajuannya tidak hilang:{" "}
                {preview.in_another_flow.slice(0, 5).join(", ")}
                {preview.in_another_flow.length > 5 && " ..."}
              </div>
            )}
          </div>
        )}

        {problems.length > 0 && (
          <ul className="flex list-inside list-disc flex-col gap-1 rounded-md bg-danger-subtle px-3 py-2 text-sm text-danger-fg">
            {problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
      </section>

      <section className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full text-left text-sm">
          <thead className="bg-bg-subtle text-xs uppercase tracking-wide text-fg-muted">
            <tr>
              <th className="px-4 py-2">
                <input
                  type="checkbox"
                  checked={numbers !== null && numbers.length > 0 && selected.size === numbers.length}
                  onChange={toggleAll}
                  aria-label="Pilih semua"
                />
              </th>
              <th className="px-4 py-2">Nomor</th>
              <th className="px-4 py-2">Nama</th>
              <th className="px-4 py-2">Departemen</th>
              <th className="px-4 py-2">Jabatan</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {numbers === null && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-fg-subtle">
                  Memuat...
                </td>
              </tr>
            )}
            {numbers?.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-fg-subtle">
                  Belum ada nomor aktif.
                </td>
              </tr>
            )}
            {numbers?.map((n) => (
              <tr key={n.phone_number}>
                <td className="px-4 py-2">
                  <input
                    type="checkbox"
                    checked={selected.has(n.phone_number)}
                    onChange={() => toggle(n.phone_number)}
                    aria-label={`Pilih ${n.phone_number}`}
                  />
                </td>
                <td className="px-4 py-2 font-mono text-fg">{n.phone_number}</td>
                <td className="px-4 py-2 text-fg">{n.name ?? "-"}</td>
                <td className="px-4 py-2 text-fg-muted">{n.department ?? "-"}</td>
                <td className="px-4 py-2 text-fg-muted">{n.position ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-semibold text-fg">Riwayat</h2>
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="bg-bg-subtle text-xs uppercase tracking-wide text-fg-muted">
              <tr>
                <th className="px-4 py-2">Waktu</th>
                <th className="px-4 py-2">Jenis</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">Hasil</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {history.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-fg-subtle">
                    Belum ada broadcast.
                  </td>
                </tr>
              )}
              {history.map((b) => (
                <tr key={b.id}>
                  <td className="px-4 py-2 text-fg-muted">{when(b.created_at)}</td>
                  <td className="px-4 py-2 text-fg-muted">{b.kind}</td>
                  <td className="px-4 py-2">
                    <span
                      className={
                        b.status === "done"
                          ? "rounded bg-success-subtle px-1.5 py-0.5 text-xs font-medium text-success-fg"
                          : b.status === "failed"
                            ? "rounded bg-danger-subtle px-1.5 py-0.5 text-xs font-medium text-danger-fg"
                            : "rounded bg-warning-subtle px-1.5 py-0.5 text-xs font-medium text-warning-fg"
                      }
                    >
                      {b.status}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-fg-muted">
                    {b.counts.sent} terkirim
                    {b.counts.skipped > 0 && `, ${b.counts.skipped} dilewati`}
                    {b.counts.failed > 0 && `, ${b.counts.failed} gagal`}
                    {b.counts.pending > 0 && `, ${b.counts.pending} menunggu`}
                  </td>
                  <td className="px-4 py-2 text-right">
                    <button
                      onClick={() => void openRecipients(b.id)}
                      className="text-sm font-medium text-fg hover:underline"
                    >
                      {openId === b.id ? "Tutup" : "Rincian"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {openId !== null && (
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-left text-sm">
              <thead className="bg-bg-subtle text-xs uppercase tracking-wide text-fg-muted">
                <tr>
                  <th className="px-4 py-2">Nomor</th>
                  <th className="px-4 py-2">Status</th>
                  <th className="px-4 py-2">Keterangan</th>
                  <th className="px-4 py-2">Terkirim</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {recipients.map((r) => (
                  <tr key={r.phone_number}>
                    <td className="px-4 py-2 font-mono text-fg">{r.phone_number}</td>
                    <td className="px-4 py-2 text-fg-muted">{r.status}</td>
                    <td className="px-4 py-2 text-fg-muted">{r.detail ?? "-"}</td>
                    <td className="px-4 py-2 text-fg-muted">{when(r.sent_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
