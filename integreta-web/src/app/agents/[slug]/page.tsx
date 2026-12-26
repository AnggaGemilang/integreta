"use client";

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import type { AgentOut, PublishOut } from "@/lib/types";

const CONTOH_SCRIPT = `{
  "kind": "script",
  "start": "SAPA",
  "steps": [
    {
      "id": "SAPA",
      "send": [{ "type": "text", "text": "Halo! Ketik *SIAP* kalau sudah siap." }],
      "expect": { "kind": "keyword", "keyword": "SIAP" },
      "next": "TANYA"
    },
    {
      "id": "TANYA",
      "send": [{ "type": "text", "text": "Sudah terima laptop?\\n\\nA. Sudah\\nB. Belum" }],
      "expect": { "kind": "choice", "options": ["A", "B"], "store_as": "laptop" },
      "branch": { "A": "SELESAI", "B": "BANTUAN", "*": "BANTUAN" }
    },
    { "id": "BANTUAN", "send": [{ "type": "text", "text": "Tim IT akan menghubungi kamu." }] },
    { "id": "SELESAI", "send": [{ "type": "text", "text": "Selamat bekerja!" }] }
  ]
}`;

const CONTOH_RAG = `{
  "kind": "rag",
  "greeting": "Selamat datang. Silakan ketik pertanyaan Anda.",
  "end_message": "Terima kasih sudah bertanya.",
  "persona": "Kamu Tanya HR, asisten kebijakan SDM {perusahaan}. Jawab ringkas dan ramah.",
  "extra_instructions": "",
  "top_k": 5,
  "relevance_threshold": 0.15
}`;

async function problemsFrom(res: Response): Promise<string[]> {
  const payload = (await res.json().catch(() => null)) as { detail?: unknown } | null;
  const detail = payload?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d) =>
      typeof d === "string" ? d : `${(d as { loc?: unknown[] }).loc?.join(".")}: ${(d as { msg?: string }).msg}`,
    );
  }
  if (typeof detail === "string") return [detail];
  return [`Permintaan ditolak (${res.status})`];
}

export default function AgentDetailPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = use(params);

  const [agent, setAgent] = useState<AgentOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [trigger, setTrigger] = useState("");
  const [day, setDay] = useState("");
  const [savingHeader, setSavingHeader] = useState(false);
  const [headerProblems, setHeaderProblems] = useState<string[]>([]);

  const [config, setConfig] = useState("");
  const [publishing, setPublishing] = useState(false);
  const [publishProblems, setPublishProblems] = useState<string[]>([]);
  const [published, setPublished] = useState<PublishOut | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch(`/api/agents/${slug}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat agent (${res.status})`);
      const data = (await res.json()) as AgentOut;
      setAgent(data);
      setName(data.name);
      setTrigger(data.trigger_text);
      setDay(data.day === null ? "" : String(data.day));
      setConfig((current) =>
        current || (data.kind === "rag" ? CONTOH_RAG : CONTOH_SCRIPT),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat agent");
    }
  }, [slug]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
  }, [load]);

  async function saveHeader() {
    setHeaderProblems([]);
    setSavingHeader(true);
    try {
      const res = await fetch(`/api/agents/${slug}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          trigger_text: trigger.trim(),
          day: day === "" ? null : Number(day),
        }),
      });
      if (!res.ok) {
        setHeaderProblems(await problemsFrom(res));
        return;
      }
      await load();
    } finally {
      setSavingHeader(false);
    }
  }

  async function publish() {
    setPublishProblems([]);
    setPublished(null);

    let parsed: unknown;
    try {
      parsed = JSON.parse(config);
    } catch (err) {
      setPublishProblems([
        `JSON tidak valid: ${err instanceof Error ? err.message : "tidak bisa dibaca"}`,
      ]);
      return;
    }

    setPublishing(true);
    try {
      const res = await fetch(`/api/agents/${slug}/versions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config: parsed }),
      });
      if (!res.ok) {
        setPublishProblems(await problemsFrom(res));
        return;
      }
      setPublished((await res.json()) as PublishOut);
      await load();
    } finally {
      setPublishing(false);
    }
  }

  if (error) {
    return (
      <div className="flex flex-col gap-4">
        <Link href="/agents" className="text-sm text-slate-600 hover:underline">
          &larr; Semua agent
        </Link>
        <div className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>
      </div>
    );
  }

  if (agent === null) {
    return <p className="text-sm text-slate-400">Memuat...</p>;
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Link href="/agents" className="text-sm text-slate-600 hover:underline">
          &larr; Semua agent
        </Link>
        <h1 className="mt-2 text-xl font-semibold text-slate-900">{agent.name}</h1>
        <p className="text-sm text-slate-500">
          <span className="font-mono">{agent.slug}</span> &middot; {agent.kind} &middot;{" "}
          {agent.current_version === null
            ? "belum punya versi terbit"
            : `versi terbit v${agent.current_version}`}
        </p>
      </div>

      {agent.current_version === null && (
        <div className="rounded-md border border-slate-900 bg-slate-900 px-4 py-3 text-sm text-white">
          <strong>Agent ini belum punya alur.</strong> Isi kotak &ldquo;Alur&rdquo; di
          bawah - tekan <em>Isi dengan contoh</em> untuk mendapat kerangka yang bisa
          langsung diubah - lalu tekan <em>Terbitkan versi baru</em>. Setelah itu agent
          bisa diaktifkan, dan karyawan yang mengetik{" "}
          <span className="font-mono">{agent.trigger_text}</span> akan masuk ke alurnya.
        </div>
      )}

      {agent.in_progress > 0 && (
        <div className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">
          <strong>{agent.in_progress} orang</strong> sedang berada di tengah alur ini.
          Mereka akan menyelesaikannya di versi yang mereka mulai - perubahan yang kamu
          terbitkan sekarang tidak akan terlihat oleh mereka, dan posisi mereka tidak
          hilang.
        </div>
      )}

      <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-semibold text-slate-900">Identitas</h2>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="name" className="text-xs font-medium text-slate-600">
              Nama
            </label>
            <input
              id="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-64 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="trigger" className="text-xs font-medium text-slate-600">
              Kata pemicu
            </label>
            <input
              id="trigger"
              value={trigger}
              onChange={(e) => setTrigger(e.target.value)}
              className="w-44 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="day" className="text-xs font-medium text-slate-600">
              Hari ke- (opsional)
            </label>
            <input
              id="day"
              value={day}
              onChange={(e) => setDay(e.target.value.replace(/\D/g, ""))}
              className="w-28 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <button
            onClick={() => void saveHeader()}
            disabled={savingHeader}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {savingHeader ? "Menyimpan..." : "Simpan"}
          </button>
        </div>
        {headerProblems.length > 0 && (
          <ul className="flex list-inside list-disc flex-col gap-1 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {headerProblems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Alur</h2>
          <p className="text-xs text-slate-500">
            Setiap kali diterbitkan, isinya menjadi versi baru yang tidak pernah diubah
            lagi. Teks tebal memakai satu bintang (*begini*), bukan dua - ini dikirim
            mentah ke WhatsApp.
          </p>
        </div>
        <textarea
          value={config}
          onChange={(e) => setConfig(e.target.value)}
          spellCheck={false}
          rows={22}
          className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-xs"
        />
        <div className="flex items-center gap-3">
          <button
            onClick={() => void publish()}
            disabled={publishing}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {publishing ? "Menerbitkan..." : "Terbitkan versi baru"}
          </button>
          <button
            onClick={() => setConfig(agent.kind === "rag" ? CONTOH_RAG : CONTOH_SCRIPT)}
            className="text-sm font-medium text-slate-700 hover:underline"
          >
            Isi dengan contoh
          </button>
        </div>
        {published && (
          <div className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            Terbit sebagai v{published.version}.{" "}
            {published.in_progress_at_publish > 0
              ? `${published.in_progress_at_publish} orang yang sedang di tengah alur tetap memakai versi lama sampai selesai.`
              : "Tidak ada yang sedang di tengah alur ini."}
          </div>
        )}
        {publishProblems.length > 0 && (
          <ul className="flex list-inside list-disc flex-col gap-1 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            {publishProblems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
