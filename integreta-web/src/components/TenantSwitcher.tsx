"use client";

import { useCallback, useEffect, useState } from "react";
import { Spinner, cx } from "@/components/ui";
import { t, type Locale } from "@/lib/i18n";

type Ringkas = { slug: string; display_name: string; is_active: boolean };

/**
 * Superuser memilih tenant mana yang sedang dibuka.
 *
 * Pilihannya dikirim ke /api/auth/tenant dan disimpan DI SESI, bukan di state
 * halaman atau localStorage. Itu yang membuat header X-Tenant-Slug ke backend
 * tidak pernah berasal dari browser - lihat catatan di src/lib/session.ts.
 */
export function TenantSwitcher({ aktif, locale }: { aktif: string | null; locale: Locale }) {
  const dict = t(locale).tenantSwitcher;
  const [daftar, setDaftar] = useState<Ringkas[] | null>(null);
  const [pindah, setPindah] = useState(false);

  const muat = useCallback(async () => {
    try {
      const res = await fetch("/api/tenants", { cache: "no-store" });
      if (!res.ok) throw new Error(String(res.status));
      setDaftar((await res.json()) as Ringkas[]);
    } catch {
      setDaftar([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void muat();
  }, [muat]);

  async function pilih(slug: string) {
    setPindah(true);
    await fetch("/api/auth/tenant", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug: slug || null }),
    });
    // Muat ulang penuh: layout di server yang menentukan tenant mana yang
    // tergambar, dan seluruh halaman harus mengambil ulang datanya.
    window.location.reload();
  }

  if (daftar === null) {
    return (
      <span className="flex items-center gap-2 px-2 text-xs text-fg-subtle">
        <Spinner /> {dict.loading}
      </span>
    );
  }

  // Tanpa bingkai/latar sendiri - elemen ini SELALU dipasang di dalam satu
  // kelompok bersama (lihat layout.tsx), yang sudah memberi bingkai+latar
  // satu kali untuk seluruh kelompok. Memberinya bingkai sendiri lagi di sini
  // akan membuat dua kotak bertumpuk persis seperti yang tadinya terjadi di
  // kaki sidebar - lihat catatan di Sidebar.tsx soal itu.
  return (
    <label className="flex items-center gap-2 pl-2 text-sm text-fg-muted">
      <span className="hidden sm:inline">{dict.label}</span>
      <select
        value={aktif ?? ""}
        disabled={pindah}
        onChange={(e) => void pilih(e.target.value)}
        className={cx(
          "rounded-md bg-transparent py-1 pr-1 text-sm text-fg",
          "focus:outline-none",
          !aktif && "text-fg-subtle",
        )}
      >
        <option value="">{dict.unselected}</option>
        {daftar.map((tenant) => (
          <option key={tenant.slug} value={tenant.slug}>
            {tenant.display_name}
            {tenant.is_active ? "" : dict.inactiveSuffix}
          </option>
        ))}
      </select>
    </label>
  );
}
