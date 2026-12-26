"use client";

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardTitle,
  Field,
  Input,
  Mono,
  PageHeader,
  Problems,
  Spinner,
  Textarea,
} from "@/components/ui";
import { DocumentScope } from "@/components/DocumentScope";
import { Conversation } from "@/components/flow/Conversation";
import { FlowBuilder } from "@/components/flow/FlowBuilder";
import type { ScriptConfig } from "@/components/flow/types";
import type { AgentOut, PublishOut } from "@/lib/types";

const CONTOH_ALUR: ScriptConfig = {
  kind: "script",
  start: "SAPA",
  steps: [
    {
      id: "SAPA",
      send: [{ type: "text", text: "Halo! Ketik *SIAP* kalau sudah siap mulai." }],
      expect: { kind: "keyword", keyword: "SIAP" },
      next: "TANYA",
    },
    {
      id: "TANYA",
      send: [{ type: "text", text: "Sudah terima laptop dari IT?\n\nA. Sudah\nB. Belum" }],
      expect: { kind: "choice", options: ["A", "B"], store_as: "laptop" },
      branch: { A: "SELESAI", B: "BANTUAN", "*": "BANTUAN" },
    },
    { id: "BANTUAN", send: [{ type: "text", text: "Baik, tim IT akan menghubungi kamu." }] },
    { id: "SELESAI", send: [{ type: "text", text: "Mantap, selamat bekerja!" }] },
  ],
};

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
      typeof d === "string"
        ? d
        : `${((d as { loc?: unknown[] }).loc ?? []).slice(1).join(".")}: ${(d as { msg?: string }).msg}`,
    );
  }
  if (typeof detail === "string") return [detail];
  return [`Permintaan ditolak (${res.status})`];
}

export default function AgentDetailPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = use(params);

  const [agent, setAgent] = useState<AgentOut | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [trigger, setTrigger] = useState("");
  const [day, setDay] = useState("");
  const [savingHeader, setSavingHeader] = useState(false);
  const [headerProblems, setHeaderProblems] = useState<string[]>([]);
  const [headerSaved, setHeaderSaved] = useState(false);

  const [flow, setFlow] = useState<ScriptConfig | null>(null);
  const [ragConfig, setRagConfig] = useState(CONTOH_RAG);
  const [showJson, setShowJson] = useState(false);
  const [jsonDraft, setJsonDraft] = useState("");

  const [publishing, setPublishing] = useState(false);
  const [publishProblems, setPublishProblems] = useState<string[]>([]);
  const [published, setPublished] = useState<PublishOut | null>(null);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      const res = await fetch(`/api/agents/${slug}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat agent (${res.status})`);
      const data = (await res.json()) as AgentOut;
      setAgent(data);
      setName(data.name);
      setTrigger(data.trigger_text);
      setDay(data.day === null ? "" : String(data.day));
      // Alur yang SEDANG terbit, bukan contoh. Tanpa ini, membuka agent yang
      // sudah ada akan menampilkan contoh, dan menerbitkannya akan menimpa
      // alur asli tanpa seorang pun menyadarinya.
      if (data.current_version !== null) {
        const configRes = await fetch(`/api/agents/${slug}/config`, { cache: "no-store" });
        if (configRes.ok) {
          const config = await configRes.json();
          if (data.kind === "script") setFlow(config as ScriptConfig);
          else setRagConfig(JSON.stringify(config, null, 2));
        }
      } else if (data.kind === "script") {
        // Agent baru mulai dari contoh, supaya ada sesuatu untuk disunting
        // alih-alih kanvas kosong yang tidak memberi petunjuk apa pun.
        setFlow((current) => current ?? CONTOH_ALUR);
      }
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Gagal memuat agent");
    }
  }, [slug]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
  }, [load]);

  async function saveHeader() {
    setHeaderProblems([]);
    setHeaderSaved(false);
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
      setHeaderSaved(true);
      await load();
    } finally {
      setSavingHeader(false);
    }
  }

  async function publish() {
    setPublishProblems([]);
    setPublished(null);

    let config: unknown;
    if (agent?.kind === "rag") {
      try {
        config = JSON.parse(ragConfig);
      } catch (err) {
        setPublishProblems([
          `JSON tidak valid: ${err instanceof Error ? err.message : "tidak terbaca"}`,
        ]);
        return;
      }
    } else if (showJson) {
      try {
        config = JSON.parse(jsonDraft);
      } catch (err) {
        setPublishProblems([
          `JSON tidak valid: ${err instanceof Error ? err.message : "tidak terbaca"}`,
        ]);
        return;
      }
    } else {
      config = flow;
    }

    setPublishing(true);
    try {
      const res = await fetch(`/api/agents/${slug}/versions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config }),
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

  if (loadError) {
    return (
      <>
        <Link href="/agents" className="text-sm text-fg-muted hover:text-fg">
          &larr; Semua agent
        </Link>
        <Alert tone="danger">{loadError}</Alert>
      </>
    );
  }

  if (agent === null) {
    return (
      <p className="flex items-center gap-2 text-sm text-fg-subtle">
        <Spinner /> Memuat...
      </p>
    );
  }

  return (
    <>
      <div>
        <Link href="/agents" className="text-sm text-fg-muted transition-colors hover:text-fg">
          &larr; Semua agent
        </Link>
      </div>

      <PageHeader
        title={agent.name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Mono>{agent.slug}</Mono>
            <span>&middot;</span>
            <span>{agent.kind === "rag" ? "tanya jawab dokumen" : "alur berjenjang"}</span>
            <span>&middot;</span>
            {agent.current_version === null ? (
              <Badge tone="warning">belum ada versi terbit</Badge>
            ) : (
              <Badge tone="neutral">v{agent.current_version} terbit</Badge>
            )}
            {agent.enabled && <Badge tone="success">aktif</Badge>}
          </span>
        }
        actions={
          <Button variant="primary" onClick={() => void publish()} disabled={publishing}>
            {publishing ? "Menerbitkan..." : "Terbitkan versi baru"}
          </Button>
        }
      />

      {agent.current_version === null && (
        <Alert tone="primary" title="Agent ini belum punya alur.">
          Susun langkahnya di kanvas di bawah, lalu tekan <em>Terbitkan versi baru</em>.
          Setelah terbit, agent bisa diaktifkan dan karyawan yang mengetik{" "}
          <span className="font-mono">{agent.trigger_text}</span> akan masuk ke alurnya.
        </Alert>
      )}

      {agent.in_progress > 0 && (
        <Alert tone="warning" title={`${agent.in_progress} orang sedang di tengah alur ini.`}>
          Mereka menyelesaikannya di versi yang mereka mulai - perubahan yang kamu
          terbitkan sekarang tidak terlihat oleh mereka, dan posisi mereka tidak hilang.
        </Alert>
      )}

      {published && (
        <Alert tone="success" title={`Terbit sebagai v${published.version}.`}>
          {published.in_progress_at_publish > 0
            ? `${published.in_progress_at_publish} orang yang sedang di tengah alur tetap memakai versi lama sampai selesai.`
            : "Tidak ada yang sedang berada di tengah alur ini."}
        </Alert>
      )}

      <Problems items={publishProblems} />

      <Card>
        <CardTitle>Identitas</CardTitle>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Nama" htmlFor="name">
            <Input id="name" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Kata pemicu" htmlFor="trigger">
            <Input
              id="trigger"
              value={trigger}
              onChange={(e) => setTrigger(e.target.value)}
              className="font-mono"
            />
          </Field>
          <Field label="Hari ke- (opsional)" htmlFor="day">
            <Input
              id="day"
              value={day}
              onChange={(e) => setDay(e.target.value.replace(/\D/g, ""))}
            />
          </Field>
          <div className="flex items-end gap-2">
            <Button onClick={() => void saveHeader()} disabled={savingHeader}>
              {savingHeader ? "Menyimpan..." : "Simpan"}
            </Button>
            {headerSaved && <span className="pb-2 text-xs text-success-fg">tersimpan</span>}
          </div>
        </div>
        <div className="mt-3">
          <Problems items={headerProblems} />
        </div>
      </Card>

      {agent.kind === "rag" ? (
        <>
          <DocumentScope slug={agent.slug} />
          <Card>
            <CardTitle hint="Protokol akurasi dan privasi tetap tetapan di backend - yang diatur di sini hanya persona dan instruksi tambahan, dan keduanya dibaca model SETELAH protokolnya.">
              Pengaturan tanya jawab
            </CardTitle>
            <Textarea
              value={ragConfig}
              onChange={(e) => setRagConfig(e.target.value)}
              rows={16}
              spellCheck={false}
              className="w-full font-mono text-xs"
            />
          </Card>
        </>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-fg">Alur</h2>
              <p className="mt-0.5 text-xs text-fg-muted">
                Seret untuk menata. Tarik garis dari titik di kanan node ke langkah
                tujuannya. Klik node untuk menyunting isinya.
              </p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                if (!showJson && flow) setJsonDraft(JSON.stringify(flow, null, 2));
                if (showJson) {
                  try {
                    setFlow(JSON.parse(jsonDraft) as ScriptConfig);
                  } catch {
                    /* biarkan draft-nya; tombol Terbitkan yang akan melapor */
                  }
                }
                setShowJson((v) => !v);
              }}
            >
              {showJson ? "Kembali ke kanvas" : "Lihat JSON"}
            </Button>
          </div>

          {showJson ? (
            <Card padded={false}>
              <Textarea
                value={jsonDraft}
                onChange={(e) => setJsonDraft(e.target.value)}
                rows={24}
                spellCheck={false}
                className="w-full rounded-xl border-0 font-mono text-xs"
              />
            </Card>
          ) : (
            flow && <FlowBuilder config={flow} onChange={setFlow} />
          )}

          {flow && !showJson && (
            <Card>
              <Conversation config={flow} />
            </Card>
          )}
        </div>
      )}
    </>
  );
}
