"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import type {
  EmployeeImportResult,
  RegisteredNumberOut,
  RegisteredNumberPage,
  RegisteredNumberUpdate,
} from "@/lib/types";

const PHONE_HELP =
  "Format internasional, mis. 6283195008217. Nomor pengirim dari WhatsApp selalu internasional - awalan 0 tidak akan pernah cocok dan orangnya selalu dibalas \"nomor tidak terdaftar\".";

// 500-1000 karyawan per tenant bukan hal aneh (lihat diskusi fitur impor
// Excel di bawah) - memuat semuanya sekaligus di setiap pembukaan halaman
// membuat waktu muat berbanding lurus dengan jumlah karyawan, padahal yang
// terlihat di layar cuma satu halaman tabel. 25 baris pas di satu layar
// tanpa scroll berlebihan.
const PAGE_SIZE = 25;

function validatePhone(phone: string): string | null {
  if (!/^\d+$/.test(phone)) return "Hanya boleh angka, tanpa spasi, +, atau tanda baca.";
  if (phone.startsWith("0")) {
    return 'Jangan pakai awalan "0" - gunakan kode negara, mis. 62 untuk Indonesia (628... bukan 08...).';
  }
  if (phone.length < 8 || phone.length > 15) return "Panjang nomor tidak wajar (8-15 digit).";
  return null;
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString("id-ID", { dateStyle: "medium" });
}

type EditState = {
  name: string;
  employee_id: string;
  department: string;
  position: string;
  area: string;
};

function toEditState(row: RegisteredNumberOut): EditState {
  return {
    name: row.name ?? "",
    employee_id: row.employee_id ?? "",
    department: row.department ?? "",
    position: row.position ?? "",
    area: row.area ?? "",
  };
}

export default function EmployeesPage() {
  const [page, setPage] = useState<RegisteredNumberPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busyPhone, setBusyPhone] = useState<string | null>(null);
  const [editingPhone, setEditingPhone] = useState<string | null>(null);
  const [editState, setEditState] = useState<EditState | null>(null);

  const [formPhone, setFormPhone] = useState("");
  const [formName, setFormName] = useState("");
  const [formEmployeeId, setFormEmployeeId] = useState("");
  const [formDepartment, setFormDepartment] = useState("");
  const [formPosition, setFormPosition] = useState("");
  const [formArea, setFormArea] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const fileInput = useRef<HTMLInputElement>(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<EmployeeImportResult | null>(null);
  const [importError, setImportError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const params = new URLSearchParams({
        include_inactive: "true",
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      const res = await fetch(`/api/registered-numbers?${params}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat daftar karyawan (${res.status})`);
      setPage((await res.json()) as RegisteredNumberPage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar karyawan");
      setPage({ items: [], total: 0, limit: PAGE_SIZE, offset: 0 });
    }
  }, [offset]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount/page change
    void load();
  }, [load]);

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    setFormError(null);

    const phoneError = validatePhone(formPhone);
    if (phoneError) {
      setFormError(phoneError);
      return;
    }

    setAdding(true);
    try {
      const res = await fetch("/api/registered-numbers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          phone_number: formPhone,
          name: formName || null,
          employee_id: formEmployeeId || null,
          department: formDepartment || null,
          position: formPosition || null,
          area: formArea || null,
        }),
      });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail ?? `Gagal menambah karyawan (${res.status})`);
      }
      setFormPhone("");
      setFormName("");
      setFormEmployeeId("");
      setFormDepartment("");
      setFormPosition("");
      setFormArea("");
      // Karyawan baru selalu masuk di halaman pertama (ORDER BY created_at
      // DESC di backend) - kalau sedang di halaman lain, pindah ke sana,
      // supaya yang baru ditambah langsung terlihat.
      if (offset === 0) await load();
      else setOffset(0);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Gagal menambah karyawan");
    } finally {
      setAdding(false);
    }
  }

  async function patchNumber(phone: string, changes: RegisteredNumberUpdate) {
    setBusyPhone(phone);
    setError(null);
    try {
      const res = await fetch(`/api/registered-numbers/${phone}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(changes),
      });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail ?? `Gagal menyimpan perubahan (${res.status})`);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan perubahan");
    } finally {
      setBusyPhone(null);
    }
  }

  function startEdit(row: RegisteredNumberOut) {
    setEditingPhone(row.phone_number);
    setEditState(toEditState(row));
  }

  async function saveEdit(phone: string) {
    if (!editState) return;
    await patchNumber(phone, {
      name: editState.name || null,
      employee_id: editState.employee_id || null,
      department: editState.department || null,
      position: editState.position || null,
      area: editState.area || null,
    });
    setEditingPhone(null);
    setEditState(null);
  }

  async function toggleActive(row: RegisteredNumberOut) {
    const action = row.is_active ? "nonaktifkan" : "aktifkan kembali";
    if (!confirm(`Yakin ${action} nomor ${row.phone_number}?`)) return;
    await patchNumber(row.phone_number, { is_active: !row.is_active });
  }

  function pickImportFile() {
    setImportError(null);
    setImportResult(null);
    fileInput.current?.click();
  }

  async function handleImportFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    // Dikosongkan SEGERA, bukan setelah unggahan selesai - supaya memilih
    // berkas yang sama persis dua kali berturut-turut tetap memicu onChange
    // (browser tidak menganggapnya "berubah" kalau value lama masih tersisa).
    event.target.value = "";
    if (!file) return;

    setImporting(true);
    setImportError(null);
    setImportResult(null);
    try {
      const body = new FormData();
      body.append("file", file);
      const res = await fetch("/api/registered-numbers/import", { method: "POST", body });
      if (!res.ok) {
        const payload = await res.json().catch(() => null);
        throw new Error(payload?.detail ?? `Gagal mengimpor (${res.status})`);
      }
      const result = (await res.json()) as EmployeeImportResult;
      setImportResult(result);
      if (result.imported > 0) {
        setOffset(0);
        await load();
      }
    } catch (err) {
      setImportError(err instanceof Error ? err.message : "Gagal mengimpor berkas");
    } finally {
      setImporting(false);
    }
  }

  const rows = page?.items ?? null;
  const total = page?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">Karyawan</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-fg-muted">
            Nomor WhatsApp yang boleh memakai bot. Nonaktifkan, jangan hapus -
            riwayat percakapan dan attempt lesson masih merujuk orang tersebut.
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <input
            ref={fileInput}
            type="file"
            accept=".xlsx,.xlsm"
            className="hidden"
            onChange={(e) => void handleImportFile(e)}
          />
          <button
            type="button"
            onClick={pickImportFile}
            disabled={importing}
            className="rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium text-fg hover:bg-bg-subtle disabled:opacity-50"
          >
            {importing ? "Mengimpor..." : "Impor dari Excel"}
          </button>
          <p className="max-w-[16rem] text-right text-xs text-fg-subtle">
            Kolom: Nomor WhatsApp, Nama, NIK, Departemen, Jabatan, Area.
          </p>
        </div>
      </div>

      {importError && (
        <p className="rounded-md bg-danger-subtle px-3 py-2 text-sm text-danger-fg">{importError}</p>
      )}
      {importResult && (
        <div className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4">
          <p className="text-sm font-medium text-fg">
            {importResult.imported} karyawan berhasil diimpor
            {importResult.errors.length > 0 && `, ${importResult.errors.length} baris gagal`}.
          </p>
          {importResult.errors.length > 0 && (
            <ul className="flex flex-col gap-1 text-xs text-danger-fg">
              {importResult.errors.map((e) => (
                <li key={e.row}>
                  Baris {e.row}: {e.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <form
        onSubmit={handleAdd}
        className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-5 shadow-sm"
      >
        <div className="flex flex-wrap gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="phone" className="text-xs font-medium text-fg-muted">
              Nomor WhatsApp
            </label>
            <input
              id="phone"
              value={formPhone}
              onChange={(e) => setFormPhone(e.target.value.trim())}
              className="w-44 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
              placeholder="628123456789"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="name" className="text-xs font-medium text-fg-muted">
              Nama
            </label>
            <input
              id="name"
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
              className="w-44 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="employeeId" className="text-xs font-medium text-fg-muted">
              NIK
            </label>
            <input
              id="employeeId"
              value={formEmployeeId}
              onChange={(e) => setFormEmployeeId(e.target.value)}
              className="w-32 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="department" className="text-xs font-medium text-fg-muted">
              Departemen
            </label>
            <input
              id="department"
              value={formDepartment}
              onChange={(e) => setFormDepartment(e.target.value)}
              className="w-36 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="position" className="text-xs font-medium text-fg-muted">
              Jabatan
            </label>
            <input
              id="position"
              value={formPosition}
              onChange={(e) => setFormPosition(e.target.value)}
              className="w-32 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="area" className="text-xs font-medium text-fg-muted">
              Area
            </label>
            <input
              id="area"
              value={formArea}
              onChange={(e) => setFormArea(e.target.value)}
              className="w-28 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle focus:border-primary focus:outline-none"
            />
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={adding || !formPhone}
              className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-fg hover:bg-primary-hover disabled:opacity-50"
            >
              {adding ? "Menambah..." : "Tambah"}
            </button>
          </div>
        </div>
        <p className="text-xs text-fg-subtle">{PHONE_HELP}</p>
        {formError && <p className="text-sm text-danger-fg">{formError}</p>}
      </form>

      {error && (
        <p className="rounded-md bg-danger-subtle px-3 py-2 text-sm text-danger-fg">{error}</p>
      )}

      <div className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full text-left text-sm">
          <thead className="bg-bg-subtle text-xs uppercase tracking-wide text-fg-muted">
            <tr>
              <th className="px-4 py-2 font-medium">Nomor</th>
              <th className="px-4 py-2 font-medium">Nama</th>
              <th className="px-4 py-2 font-medium">NIK</th>
              <th className="px-4 py-2 font-medium">Departemen</th>
              <th className="px-4 py-2 font-medium">Jabatan</th>
              <th className="px-4 py-2 font-medium">Area</th>
              <th className="px-4 py-2 font-medium">Status</th>
              <th className="px-4 py-2 font-medium">Terdaftar</th>
              <th className="px-4 py-2 font-medium" />
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows === null && (
              <tr>
                <td colSpan={9} className="px-4 py-6 text-center text-fg-subtle">
                  Memuat...
                </td>
              </tr>
            )}
            {rows?.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-6 text-center text-fg-subtle">
                  Belum ada karyawan terdaftar.
                </td>
              </tr>
            )}
            {rows?.map((row) => {
              const isEditing = editingPhone === row.phone_number;
              const busy = busyPhone === row.phone_number;
              return (
                <tr key={row.phone_number} className={row.is_active ? "" : "bg-bg-subtle"}>
                  <td className="px-4 py-2 font-mono text-xs text-fg">
                    {row.phone_number}
                  </td>
                  {isEditing && editState ? (
                    <>
                      <td className="px-2 py-1">
                        <input
                          value={editState.name}
                          onChange={(e) =>
                            setEditState({ ...editState, name: e.target.value })
                          }
                          className="w-32 rounded border border-border px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.employee_id}
                          onChange={(e) =>
                            setEditState({ ...editState, employee_id: e.target.value })
                          }
                          className="w-24 rounded border border-border px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.department}
                          onChange={(e) =>
                            setEditState({ ...editState, department: e.target.value })
                          }
                          className="w-28 rounded border border-border px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.position}
                          onChange={(e) =>
                            setEditState({ ...editState, position: e.target.value })
                          }
                          className="w-24 rounded border border-border px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.area}
                          onChange={(e) =>
                            setEditState({ ...editState, area: e.target.value })
                          }
                          className="w-24 rounded border border-border px-2 py-1 text-sm"
                        />
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="px-4 py-2 text-fg">{row.name || "-"}</td>
                      <td className="px-4 py-2 text-fg">{row.employee_id || "-"}</td>
                      <td className="px-4 py-2 text-fg">{row.department || "-"}</td>
                      <td className="px-4 py-2 text-fg">{row.position || "-"}</td>
                      <td className="px-4 py-2 text-fg">{row.area || "-"}</td>
                    </>
                  )}
                  <td className="px-4 py-2">
                    {row.is_active ? (
                      <span className="rounded bg-success-subtle px-1.5 py-0.5 text-xs font-medium text-success-fg">
                        Aktif
                      </span>
                    ) : (
                      <span className="rounded bg-bg-subtle px-1.5 py-0.5 text-xs font-medium text-fg-muted">
                        Nonaktif
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2 text-fg-muted">{formatDate(row.created_at)}</td>
                  <td className="px-4 py-2 text-right whitespace-nowrap">
                    {isEditing ? (
                      <div className="flex justify-end gap-3">
                        <button
                          onClick={() => saveEdit(row.phone_number)}
                          disabled={busy}
                          className="text-sm font-medium text-success-fg hover:underline disabled:opacity-50"
                        >
                          Simpan
                        </button>
                        <button
                          onClick={() => {
                            setEditingPhone(null);
                            setEditState(null);
                          }}
                          className="text-sm font-medium text-fg-muted hover:underline"
                        >
                          Batal
                        </button>
                      </div>
                    ) : (
                      <div className="flex justify-end gap-3">
                        <button
                          onClick={() => startEdit(row)}
                          className="text-sm font-medium text-fg hover:underline"
                        >
                          Ubah
                        </button>
                        <button
                          onClick={() => toggleActive(row)}
                          disabled={busy}
                          className="text-sm font-medium text-warning-fg hover:underline disabled:opacity-50"
                        >
                          {row.is_active ? "Nonaktifkan" : "Aktifkan"}
                        </button>
                      </div>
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
          Halaman {currentPage} dari {totalPages} - total {total} karyawan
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
