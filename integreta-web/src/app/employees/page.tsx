"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import type { RegisteredNumberOut, RegisteredNumberUpdate } from "@/lib/types";

const PHONE_HELP =
  "Format internasional, mis. 6283195008217. Nomor pengirim dari WhatsApp selalu internasional - awalan 0 tidak akan pernah cocok dan orangnya selalu dibalas \"nomor tidak terdaftar\".";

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
  cohort: string;
  area: string;
};

function toEditState(row: RegisteredNumberOut): EditState {
  return {
    name: row.name ?? "",
    employee_id: row.employee_id ?? "",
    department: row.department ?? "",
    cohort: row.cohort ?? "",
    area: row.area ?? "",
  };
}

export default function EmployeesPage() {
  const [rows, setRows] = useState<RegisteredNumberOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyPhone, setBusyPhone] = useState<string | null>(null);
  const [editingPhone, setEditingPhone] = useState<string | null>(null);
  const [editState, setEditState] = useState<EditState | null>(null);

  const [formPhone, setFormPhone] = useState("");
  const [formName, setFormName] = useState("");
  const [formEmployeeId, setFormEmployeeId] = useState("");
  const [formDepartment, setFormDepartment] = useState("");
  const [formCohort, setFormCohort] = useState("");
  const [formArea, setFormArea] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch("/api/registered-numbers?include_inactive=true", {
        cache: "no-store",
      });
      if (!res.ok) throw new Error(`Gagal memuat daftar karyawan (${res.status})`);
      setRows((await res.json()) as RegisteredNumberOut[]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat daftar karyawan");
      setRows([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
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
          cohort: formCohort || null,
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
      setFormCohort("");
      setFormArea("");
      await load();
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
      cohort: editState.cohort || null,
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

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Karyawan</h1>
        <p className="text-sm text-slate-500">
          Nomor WhatsApp yang boleh memakai bot. Nonaktifkan, jangan hapus -
          riwayat percakapan dan attempt lesson masih merujuk orang tersebut.
        </p>
      </div>

      <form
        onSubmit={handleAdd}
        className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-wrap gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor="phone" className="text-xs font-medium text-slate-600">
              Nomor WhatsApp
            </label>
            <input
              id="phone"
              value={formPhone}
              onChange={(e) => setFormPhone(e.target.value.trim())}
              className="w-44 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              placeholder="628123456789"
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
              className="w-44 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="employeeId" className="text-xs font-medium text-slate-600">
              ID Karyawan
            </label>
            <input
              id="employeeId"
              value={formEmployeeId}
              onChange={(e) => setFormEmployeeId(e.target.value)}
              className="w-32 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="department" className="text-xs font-medium text-slate-600">
              Departemen
            </label>
            <input
              id="department"
              value={formDepartment}
              onChange={(e) => setFormDepartment(e.target.value)}
              className="w-36 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="cohort" className="text-xs font-medium text-slate-600">
              Cohort
            </label>
            <input
              id="cohort"
              value={formCohort}
              onChange={(e) => setFormCohort(e.target.value)}
              className="w-28 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="area" className="text-xs font-medium text-slate-600">
              Area
            </label>
            <input
              id="area"
              value={formArea}
              onChange={(e) => setFormArea(e.target.value)}
              className="w-28 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={adding || !formPhone}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
            >
              {adding ? "Menambah..." : "Tambah"}
            </button>
          </div>
        </div>
        <p className="text-xs text-slate-400">{PHONE_HELP}</p>
        {formError && <p className="text-sm text-red-600">{formError}</p>}
      </form>

      {error && (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 font-medium">Nomor</th>
              <th className="px-4 py-2 font-medium">Nama</th>
              <th className="px-4 py-2 font-medium">ID</th>
              <th className="px-4 py-2 font-medium">Departemen</th>
              <th className="px-4 py-2 font-medium">Cohort</th>
              <th className="px-4 py-2 font-medium">Area</th>
              <th className="px-4 py-2 font-medium">Status</th>
              <th className="px-4 py-2 font-medium">Terdaftar</th>
              <th className="px-4 py-2 font-medium" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows === null && (
              <tr>
                <td colSpan={9} className="px-4 py-6 text-center text-slate-400">
                  Memuat...
                </td>
              </tr>
            )}
            {rows?.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-6 text-center text-slate-400">
                  Belum ada karyawan terdaftar.
                </td>
              </tr>
            )}
            {rows?.map((row) => {
              const isEditing = editingPhone === row.phone_number;
              const busy = busyPhone === row.phone_number;
              return (
                <tr key={row.phone_number} className={row.is_active ? "" : "bg-slate-50"}>
                  <td className="px-4 py-2 font-mono text-xs text-slate-700">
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
                          className="w-32 rounded border border-slate-300 px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.employee_id}
                          onChange={(e) =>
                            setEditState({ ...editState, employee_id: e.target.value })
                          }
                          className="w-24 rounded border border-slate-300 px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.department}
                          onChange={(e) =>
                            setEditState({ ...editState, department: e.target.value })
                          }
                          className="w-28 rounded border border-slate-300 px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.cohort}
                          onChange={(e) =>
                            setEditState({ ...editState, cohort: e.target.value })
                          }
                          className="w-24 rounded border border-slate-300 px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-2 py-1">
                        <input
                          value={editState.area}
                          onChange={(e) =>
                            setEditState({ ...editState, area: e.target.value })
                          }
                          className="w-24 rounded border border-slate-300 px-2 py-1 text-sm"
                        />
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="px-4 py-2 text-slate-700">{row.name || "-"}</td>
                      <td className="px-4 py-2 text-slate-700">{row.employee_id || "-"}</td>
                      <td className="px-4 py-2 text-slate-700">{row.department || "-"}</td>
                      <td className="px-4 py-2 text-slate-700">{row.cohort || "-"}</td>
                      <td className="px-4 py-2 text-slate-700">{row.area || "-"}</td>
                    </>
                  )}
                  <td className="px-4 py-2">
                    {row.is_active ? (
                      <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-medium text-emerald-700">
                        Aktif
                      </span>
                    ) : (
                      <span className="rounded bg-slate-200 px-1.5 py-0.5 text-xs font-medium text-slate-600">
                        Nonaktif
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2 text-slate-600">{formatDate(row.created_at)}</td>
                  <td className="px-4 py-2 text-right whitespace-nowrap">
                    {isEditing ? (
                      <div className="flex justify-end gap-3">
                        <button
                          onClick={() => saveEdit(row.phone_number)}
                          disabled={busy}
                          className="text-sm font-medium text-emerald-700 hover:underline disabled:opacity-50"
                        >
                          Simpan
                        </button>
                        <button
                          onClick={() => {
                            setEditingPhone(null);
                            setEditState(null);
                          }}
                          className="text-sm font-medium text-slate-500 hover:underline"
                        >
                          Batal
                        </button>
                      </div>
                    ) : (
                      <div className="flex justify-end gap-3">
                        <button
                          onClick={() => startEdit(row)}
                          className="text-sm font-medium text-slate-700 hover:underline"
                        >
                          Ubah
                        </button>
                        <button
                          onClick={() => toggleActive(row)}
                          disabled={busy}
                          className="text-sm font-medium text-amber-700 hover:underline disabled:opacity-50"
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
    </div>
  );
}
