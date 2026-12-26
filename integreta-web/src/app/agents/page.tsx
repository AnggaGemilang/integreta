"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Badge,
  Button,
  Card,
  CardTitle,
  Field,
  Input,
  LinkButton,
  Mono,
  PageHeader,
  Problems,
  Select,
  Table,
  TableState,
  Tbody,
  Td,
  Th,
} from "@/components/ui";
import type { AgentKind, AgentOut } from "@/lib/types";

const TRIGGER_HELP =
  'Kata yang diketik karyawan untuk memulai alur ini. Minimal 3 huruf dan tidak boleh sama dengan trigger agent lain - kata pendek seperti "YA" akan menelan jawaban pilihan di alur lain.';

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

export default function AgentsPage() {
  const router = useRouter();
  const [rows, setRows] = useState<AgentOut[] | null>(null);
  const [error, setError] = useState<string[]>([]);
  const [busySlug, setBusySlug] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  const [formSlug, setFormSlug] = useState("");
  const [formName, setFormName] = useState("");
  const [formKind, setFormKind] = useState<AgentKind>("script");
  const [formTrigger, setFormTrigger] = useState("");
  const [formProblems, setFormProblems] = useState<string[]>([]);
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    setError([]);
    try {
      const res = await fetch("/api/agents", { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat daftar agent (${res.status})`);
      setRows((await res.json()) as AgentOut[]);
    } catch (err) {
      setError([err instanceof Error ? err.message : "Gagal memuat daftar agent"]);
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
    setError([]);
    try {
      const res = await fetch(`/api/agents/${agent.slug}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: !agent.enabled }),
      });
      if (!res.ok) setError(await problemsFrom(res));
      await load();
    } finally {
      setBusySlug(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Agent"
        description="Alur percakapan yang dimulai karyawan dengan mengetik kata pemicunya. Membuat agent dan menyusun alurnya adalah dua langkah - agent tanpa alur akan cocok dengan pemicunya lalu diam."
        actions={
          <Button variant="primary" onClick={() => setShowForm((v) => !v)}>
            {showForm ? "Tutup" : "Agent baru"}
          </Button>
        }
      />

      {showForm && (
        <Card>
          <CardTitle hint={TRIGGER_HELP}>Agent baru</CardTitle>
          <form onSubmit={handleAdd} className="flex flex-col gap-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Field label="Slug" htmlFor="slug" hint="Huruf kapital, angka, garis bawah.">
                <Input
                  id="slug"
                  value={formSlug}
                  onChange={(e) => setFormSlug(e.target.value.toUpperCase())}
                  className="font-mono"
                  placeholder="ONBOARDING"
                />
              </Field>
              <Field label="Nama" htmlFor="name">
                <Input
                  id="name"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  placeholder="Onboarding Karyawan Baru"
                />
              </Field>
              <Field label="Jenis" htmlFor="kind">
                <Select
                  id="kind"
                  value={formKind}
                  onChange={(e) => setFormKind(e.target.value as AgentKind)}
                >
                  <option value="script">Alur berjenjang</option>
                  <option value="rag">Tanya jawab dokumen</option>
                </Select>
              </Field>
              <Field label="Kata pemicu" htmlFor="trigger">
                <Input
                  id="trigger"
                  value={formTrigger}
                  onChange={(e) => setFormTrigger(e.target.value)}
                  placeholder="ONBOARDING"
                />
              </Field>
            </div>
            <Problems items={formProblems} />
            <div>
              <Button
                type="submit"
                variant="primary"
                disabled={adding || !formSlug || !formName || !formTrigger}
              >
                {adding ? "Menyimpan..." : "Buat lalu susun alurnya"}
              </Button>
            </div>
          </form>
        </Card>
      )}

      <Problems items={error} />

      <Table>
        <thead>
          <tr>
            <Th>Agent</Th>
            <Th>Pemicu</Th>
            <Th>Alur</Th>
            <Th>Di dalam</Th>
            <Th>Status</Th>
            <Th className="text-right">Aksi</Th>
          </tr>
        </thead>
        <Tbody>
          {(rows === null || rows.length === 0) && (
            <TableState colSpan={6} loading={rows === null} empty="Belum ada agent." />
          )}
          {rows?.map((agent) => (
            <tr key={agent.slug} className="transition-colors hover:bg-surface-hover">
              <Td>
                <p className="font-medium text-fg">{agent.name}</p>
                <p className="mt-0.5 flex items-center gap-2">
                  <Mono>{agent.slug}</Mono>
                  <span className="text-xs text-fg-subtle">
                    {agent.kind === "rag" ? "tanya jawab" : "berjenjang"}
                  </span>
                </p>
              </Td>
              <Td>
                <Mono>{agent.trigger_text}</Mono>
              </Td>
              <Td>
                {agent.current_version === null ? (
                  <Badge tone="warning">belum ada</Badge>
                ) : (
                  <Badge tone="neutral">v{agent.current_version}</Badge>
                )}
              </Td>
              <Td className="text-fg-muted">
                {agent.in_progress > 0 ? `${agent.in_progress} orang` : "-"}
              </Td>
              <Td>
                {agent.enabled ? (
                  <Badge tone="success">aktif</Badge>
                ) : (
                  <Badge tone="neutral">nonaktif</Badge>
                )}
              </Td>
              <Td>
                <div className="flex items-center justify-end gap-2">
                  <LinkButton
                    href={`/agents/${agent.slug}`}
                    size="sm"
                    variant={agent.current_version === null ? "primary" : "secondary"}
                  >
                    {agent.current_version === null ? "Susun alur" : "Ubah alur"}
                  </LinkButton>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => void toggleEnabled(agent)}
                    disabled={busySlug === agent.slug || agent.current_version === null}
                    title={
                      agent.current_version === null
                        ? "Susun alurnya dulu - agent aktif tanpa alur akan cocok dengan pemicunya lalu diam"
                        : undefined
                    }
                  >
                    {agent.enabled ? "Nonaktifkan" : "Aktifkan"}
                  </Button>
                </div>
              </Td>
            </tr>
          ))}
        </Tbody>
      </Table>
    </>
  );
}
