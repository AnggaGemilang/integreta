"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardTitle,
  Field,
  Input,
  PageHeader,
  Problems,
  Table,
  TableState,
  Tbody,
  Td,
  Th,
} from "@/components/ui";
import type { DocumentOut } from "@/lib/types";

const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md"];

function isSample(title: string) {
  return title.toUpperCase().includes("CONTOH FIKTIF");
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" });
}

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentOut[] | null>(null);
  const [error, setError] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [formError, setFormError] = useState<string[]>([]);

  const load = useCallback(async () => {
    setError([]);
    try {
      const res = await fetch("/api/documents", { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat daftar dokumen (${res.status})`);
      setDocuments((await res.json()) as DocumentOut[]);
    } catch (err) {
      setError([err instanceof Error ? err.message : "Gagal memuat daftar dokumen"]);
      setDocuments([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
  }, [load]);

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError([]);

    const form = event.currentTarget;
    const fileInput = form.elements.namedItem("file") as HTMLInputElement;
    const file = fileInput.files?.[0];
    if (!file) {
      setFormError(["Pilih berkas dulu."]);
      return;
    }

    const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      setFormError([`Format tidak didukung. Gunakan: ${ACCEPTED_EXTENSIONS.join(", ")}`]);
      return;
    }

    setUploading(true);
    try {
      const body = new FormData();
      body.append("file", file);
      const title = (form.elements.namedItem("title") as HTMLInputElement).value.trim();
      const url = title ? `/api/documents?title=${encodeURIComponent(title)}` : "/api/documents";
      const res = await fetch(url, { method: "POST", body });
      if (!res.ok) {
        const payload = (await res.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(payload?.detail ?? `Gagal mengunggah (${res.status})`);
      }
      form.reset();
      await load();
    } catch (err) {
      setFormError([err instanceof Error ? err.message : "Gagal mengunggah"]);
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(doc: DocumentOut) {
    if (!confirm(`Hapus "${doc.title}" beserta semua potongannya?`)) return;
    setDeletingId(doc.id);
    try {
      const res = await fetch(`/api/documents/${doc.id}`, { method: "DELETE" });
      if (!res.ok) setError([`Gagal menghapus dokumen (${res.status})`]);
      await load();
    } finally {
      setDeletingId(null);
    }
  }

  const emptyChunks = documents?.some((d) => d.chunk_count === 0);

  return (
    <>
      <PageHeader
        title="Dokumen"
        description="Peraturan dan SOP yang dipakai agent tanya jawab untuk menjawab. Tiap berkas dipecah jadi potongan, lalu dicari berdasarkan kemiripan makna. Agent mana yang membaca dokumen mana diatur di halaman agent masing-masing."
      />

      <Card>
        <CardTitle hint={`Format yang didukung: ${ACCEPTED_EXTENSIONS.join(", ")}.`}>
          Unggah dokumen
        </CardTitle>
        <form onSubmit={handleUpload} className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Berkas" htmlFor="file">
              <Input
                id="file"
                name="file"
                type="file"
                accept={ACCEPTED_EXTENSIONS.join(",")}
                className="file:mr-3 file:rounded-md file:border-0 file:bg-bg-subtle file:px-3 file:py-1 file:text-xs file:text-fg-muted"
              />
            </Field>
            <Field label="Judul (opsional)" htmlFor="title" hint="Kosongkan untuk memakai nama berkas.">
              <Input id="title" name="title" placeholder="SOP Cuti Tahunan" />
            </Field>
          </div>
          <Problems items={formError} />
          <div>
            <Button type="submit" variant="primary" disabled={uploading}>
              {uploading ? "Mengunggah..." : "Unggah"}
            </Button>
          </div>
        </form>
      </Card>

      {emptyChunks && (
        <Alert tone="warning" title="Ada dokumen dengan 0 potongan.">
          Biasanya itu PDF hasil pindai: isinya gambar, bukan teks, jadi tidak ada yang bisa
          dibaca. Dokumen itu tidak akan pernah muncul di jawaban. Unggah versi teksnya.
        </Alert>
      )}

      <Problems items={error} />

      <Table>
        <thead>
          <tr>
            <Th>Dokumen</Th>
            <Th>Versi</Th>
            <Th>Potongan</Th>
            <Th>Dipakai agent</Th>
            <Th>Diunggah</Th>
            <Th className="text-right">Aksi</Th>
          </tr>
        </thead>
        <Tbody>
          {(documents === null || documents.length === 0) && (
            <TableState colSpan={6} loading={documents === null} empty="Belum ada dokumen." />
          )}
          {documents?.map((doc) => (
            <tr key={doc.id} className="transition-colors hover:bg-surface-hover">
              <Td>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-fg">{doc.title}</span>
                  {isSample(doc.title) && <Badge tone="warning">contoh fiktif</Badge>}
                </div>
              </Td>
              <Td className="text-fg-muted">{doc.version ?? "-"}</Td>
              <Td>
                {doc.chunk_count === 0 ? (
                  <Badge tone="danger">0 - tidak terbaca</Badge>
                ) : (
                  <span className="text-fg-muted">{doc.chunk_count}</span>
                )}
              </Td>
              <Td>
                {doc.used_by.length === 0 ? (
                  <span
                    className="text-xs text-fg-subtle"
                    title="Tidak ada agent yang menyebut dokumen ini secara khusus. Agent tanpa daftar dokumen tetap membacanya."
                  >
                    semua agent
                  </span>
                ) : (
                  <div className="flex flex-wrap gap-1">
                    {doc.used_by.map((name) => (
                      <Badge key={name} tone="primary">
                        {name}
                      </Badge>
                    ))}
                  </div>
                )}
              </Td>
              <Td className="text-fg-muted">{formatDate(doc.uploaded_at)}</Td>
              <Td>
                <div className="flex justify-end">
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => void handleDelete(doc)}
                    disabled={deletingId === doc.id}
                  >
                    {deletingId === doc.id ? "Menghapus..." : "Hapus"}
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
