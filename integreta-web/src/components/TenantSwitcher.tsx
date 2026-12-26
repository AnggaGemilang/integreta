"use client";

import { useCallback, useEffect, useState } from "react";
import { Spinner, cx } from "@/components/ui";

type Ringkas = { slug: string; display_name: string; is_active: boolean };

/**
 * Superuser memilih tenant mana yang sedang dibuka.
 *
 * Pilihannya dikirim ke /api/auth/tenant dan disimpan DI SESI, bukan di state
 * halaman atau localStorage. Itu yang membuat header X-Tenant-Slug ke backend
 * tidak pernah berasal dari browser - lihat catatan di src/lib/session.ts.
 */
export function TenantSwitcher({ aktif }: { aktif: string | null }) {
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
      <span className="flex items-center gap-2 text-xs text-fg-subtle">
        <Spinner /> tenant...
      </span>
    );
  }

  return (
    <label className="flex items-center gap-2 text-xs text-fg-muted">
      <span className="hidden sm:inline">Tenant</span>
      <select
        value={aktif ?? ""}
        disabled={pindah}
        onChange={(e) => void pilih(e.target.value)}
        className={cx(
          "rounded-md border border-border bg-surface px-2 py-1 text-xs text-fg",
          "focus:border-primary focus:outline-none",
          !aktif && "text-fg-subtle",
        )}
      >
        <option value="">(belum dipilih)</option>
        {daftar.map((t) => (
          <option key={t.slug} value={t.slug}>
            {t.display_name}
            {t.is_active ? "" : " - nonaktif"}
          </option>
        ))}
      </select>
    </label>
  );
}
