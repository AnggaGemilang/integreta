"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import type { DocumentOut } from "@/lib/types";

const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md"];

function isSample(title: string) {
  return title.toUpperCase().includes("CONTOH FIKTIF");
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch("/api/documents", { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat daftar dokumen (${res.status})`);
      const data = (await res.json()) as DocumentOut[];
      setDocuments(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar dokumen");
      setDocuments([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void load();
  }, [load]);

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);

    const form = event.currentTarget;
    const fileInput = form.elements.namedItem("file") as HTMLInputElement;
    const file = fileInput.files?.[0];

    if (!file) {
      setFormError("Pilih file dulu.");
      return;
    }

    const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      setFormError(`Format tidak didukung. Gunakan: ${ACCEPTED_EXTENSIONS.join(", ")}`);
      return;
    }

    setUploading(true);
    try {
      const body = new FormData(form);
      const res = await fetch("/api/documents", { method: "POST", body });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail ?? `Upload gagal (${res.status})`);
      }
      form.reset();
      await load();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Upload gagal");
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(id: number) {
    if (!confirm("Hapus dokumen ini? Tindakan tidak bisa dibatalkan.")) return;
    setDeletingId(id);
    try {
      const res = await fetch(`/api/documents/${id}`, { method: "DELETE" });
      if (!res.ok && res.status !== 404) {
        throw new Error(`Gagal menghapus dokumen (${res.status})`);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus dokumen");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Dokumen</h1>
        <p className="text-sm text-slate-500">
          Dokumen peraturan yang sudah di-ingest ke basis pengetahuan bot.
        </p>
      </div>

      <form
        onSubmit={handleUpload}
        className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-col gap-1">
          <label htmlFor="title" className="text-xs font-medium text-slate-600">
            Judul (opsional)
          </label>
          <input
            id="title"
            name="title"
            type="text"
            className="w-56 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            placeholder="Mis. Peraturan Cuti 2026"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="version" className="text-xs font-medium text-slate-600">
            Versi (opsional)
          </label>
          <input
            id="version"
            name="version"
            type="text"
            className="w-32 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            placeholder="v1.0"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="file" className="text-xs font-medium text-slate-600">
            File ({ACCEPTED_EXTENSIONS.join(", ")})
          </label>
          <input
            id="file"
            name="file"
            type="file"
            accept={ACCEPTED_EXTENSIONS.join(",")}
            className="text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={uploading}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {uploading ? "Mengunggah..." : "Unggah"}
        </button>
        {formError && <p className="w-full text-sm text-red-600">{formError}</p>}
      </form>

      {error && (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      )}

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 font-medium">Judul</th>
              <th className="px-4 py-2 font-medium">Versi</th>
              <th className="px-4 py-2 font-medium">Chunk</th>
              <th className="px-4 py-2 font-medium">Diunggah</th>
              <th className="px-4 py-2 font-medium" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {documents === null && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                  Memuat...
                </td>
              </tr>
            )}
            {documents?.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                  Belum ada dokumen.
                </td>
              </tr>
            )}
            {documents?.map((doc) => (
              <tr key={doc.id}>
                <td className="px-4 py-2">
                  <div className="font-medium text-slate-900">{doc.title}</div>
                  {isSample(doc.title) && (
                    <span className="mt-1 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-800">
                      Contoh fiktif - hapus sebelum produksi
                    </span>
                  )}
                </td>
                <td className="px-4 py-2 text-slate-600">{doc.version || "-"}</td>
                <td className="px-4 py-2">
                  {doc.chunk_count === 0 ? (
                    <span className="inline-flex items-center gap-1 rounded bg-red-100 px-1.5 py-0.5 text-xs font-medium text-red-700">
                      0 chunk - kemungkinan hasil scan
                    </span>
                  ) : (
                    doc.chunk_count
                  )}
                </td>
                <td className="px-4 py-2 text-slate-600">{formatDate(doc.uploaded_at)}</td>
                <td className="px-4 py-2 text-right">
                  <button
                    onClick={() => handleDelete(doc.id)}
                    disabled={deletingId === doc.id}
                    className="text-sm font-medium text-red-600 hover:underline disabled:opacity-50"
                  >
                    {deletingId === doc.id ? "Menghapus..." : "Hapus"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
