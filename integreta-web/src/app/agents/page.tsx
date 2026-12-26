"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import type { AgentKind, AgentOut } from "@/lib/types";

const TRIGGER_HELP =
  "Kata yang diketik karyawan untuk memulai alur ini. Minimal 3 huruf dan tidak boleh sama dengan trigger agent lain - kata pendek seperti \"YA\" akan menelan jawaban pilihan di alur lain.";

async function problemsFrom(res: Response): Promise<string[]> {
  const payload = (await res.json().catch(() => null)) as { detail?: unknown } | null;
  const detail = payload?.detail;
  if (Array.isArray(detail)) return detail.map(String);
  if (typeof detail === "string") return [detail];
  return [`Permintaan ditolak (${res.status})`];
}

export default function AgentsPage() {
  const router = useRouter();
  const [rows, setRows] = useState<AgentOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busySlug, setBusySlug] = useState<string | null>(null);

  const [formSlug, setFormSlug] = useState("");
  const [formName, setFormName] = useState("");
  const [formKind, setFormKind] = useState<AgentKind>("script");
  const [formTrigger, setFormTrigger] = useState("");
  const [formProblems, setFormProblems] = useState<string[]>([]);
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch("/api/agents", { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat daftar agent (${res.status})`);
      setRows((await res.json()) as AgentOut[]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar agent");
      setRows([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
  }, [load]);

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    setFormProblems([]);
    setAdding(true);
    try {
      const res = await fetch("/api/agents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          slug: formSlug.trim().toUpperCase(),
          name: formName.trim(),
          kind: formKind,
          trigger_text: formTrigger.trim(),
        }),
      });
      if (!res.ok) {
        setFormProblems(await problemsFrom(res));
        return;
      }
      // Langsung ke editor alurnya. Agent tanpa alur belum bisa apa-apa, dan
      // membiarkan orang kembali ke daftar berarti membiarkan mereka menebak
      // langkah berikutnya - yang memang sempat terjadi.
      const created = (await res.json()) as AgentOut;
      router.push(`/agents/${created.slug}`);
    } finally {
      setAdding(false);
    }
  }

  async function toggleEnabled(agent: AgentOut) {
    setBusySlug(agent.slug);
    setError(null);
    try {
      const res = await fetch(`/api/agents/${agent.slug}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: !agent.enabled }),
      });
      if (!res.ok) setError((await problemsFrom(res)).join(" "));
      await load();
    } finally {
      setBusySlug(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Agent</h1>
        <p className="text-sm text-slate-500">
          Alur percakapan yang bisa dimulai karyawan dengan mengetik kata pemicunya.
          Membuat agent dan menerbitkan alurnya adalah dua langkah: agent yang aktif
          tapi belum punya versi terbit akan cocok dengan pemicunya lalu diam.
        </p>
      </div>

      <form
        onSubmit={handleAdd}
        className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="slug" className="text-xs font-medium text-slate-600">
              Slug
            </label>
            <input
              id="slug"
              value={formSlug}
              onChange={(e) => setFormSlug(e.target.value.toUpperCase())}
              className="w-40 rounded-md border border-slate-300 px-3 py-1.5 font-mono text-sm"
              placeholder="ONBOARDING"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="name" className="text-xs font-medium text-slate-600">
              Nama
            </label>
            <input
              id="name"
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
              className="w-56 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              placeholder="Onboarding Karyawan Baru"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="kind" className="text-xs font-medium text-slate-600">
              Jenis
            </label>
            <select
              id="kind"
              value={formKind}
              onChange={(e) => setFormKind(e.target.value as AgentKind)}
              className="w-40 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="script">script (alur berjenjang)</option>
              <option value="rag">rag (tanya jawab dokumen)</option>
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="trigger" className="text-xs font-medium text-slate-600">
              Kata pemicu
            </label>
            <input
              id="trigger"
              value={formTrigger}
              onChange={(e) => setFormTrigger(e.target.value)}
              className="w-40 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              placeholder="ONBOARDING"
            />
          </div>
          <button
            type="submit"
            disabled={adding || !formSlug || !formName || !formTrigger}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {adding ? "Menyimpan..." : "Tambah agent"}
          </button>
        </div>
        <p className="text-xs text-slate-500">{TRIGGER_HELP}</p>
        {formProblems.length > 0 && (
          <ul className="flex list-inside list-disc flex-col gap-1 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {formProblems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
      </form>

      {error && (
        <div className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2">Agent</th>
              <th className="px-4 py-2">Jenis</th>
              <th className="px-4 py-2">Pemicu</th>
              <th className="px-4 py-2">Versi</th>
              <th className="px-4 py-2">Sedang di dalam</th>
              <th className="px-4 py-2">Status</th>
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows === null && (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-slate-400">
                  Memuat...
                </td>
              </tr>
            )}
            {rows?.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-6 text-center text-slate-400">
                  Belum ada agent.
                </td>
              </tr>
            )}
            {rows?.map((agent) => (
              <tr key={agent.slug}>
                <td className="px-4 py-2">
                  <Link
                    href={`/agents/${agent.slug}`}
                    className="font-medium text-slate-900 hover:underline"
                  >
                    {agent.name}
                  </Link>
                  <div className="font-mono text-xs text-slate-400">{agent.slug}</div>
                </td>
                <td className="px-4 py-2 text-slate-600">{agent.kind}</td>
                <td className="px-4 py-2 font-mono text-slate-700">{agent.trigger_text}</td>
                <td className="px-4 py-2 text-slate-600">
                  {agent.current_version === null ? (
                    <span className="rounded bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-700">
                      belum terbit
                    </span>
                  ) : (
                    `v${agent.current_version}`
                  )}
                </td>
                <td className="px-4 py-2 text-slate-600">
                  {agent.in_progress > 0 ? `${agent.in_progress} orang` : "-"}
                </td>
                <td className="px-4 py-2">
                  {agent.enabled ? (
                    <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-medium text-emerald-700">
                      aktif
                    </span>
                  ) : (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-600">
                      nonaktif
                    </span>
                  )}
                </td>
                <td className="px-4 py-2">
                  <div className="flex items-center justify-end gap-3">
                    <Link
                      href={`/agents/${agent.slug}`}
                      className={
                        agent.current_version === null
                          ? "rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700"
                          : "text-sm font-medium text-slate-700 hover:underline"
                      }
                    >
                      {agent.current_version === null ? "Atur alur" : "Ubah alur"}
                    </Link>
                    <button
                      onClick={() => void toggleEnabled(agent)}
                      disabled={busySlug === agent.slug || agent.current_version === null}
                      title={
                        agent.current_version === null
                          ? "Atur alurnya dulu - agent aktif tanpa alur akan cocok dengan pemicunya lalu diam"
                          : undefined
                      }
                      className="text-sm font-medium text-slate-700 hover:underline disabled:opacity-40"
                    >
                      {agent.enabled ? "Nonaktifkan" : "Aktifkan"}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
