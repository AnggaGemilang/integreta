"use client";

import { useState } from "react";
import { Badge, Button } from "@/components/ui";

export function UserMenu({
  username,
  peran,
  tenant,
}: {
  username: string;
  peran: "superuser" | "perusahaan";
  tenant: string | null;
}) {
  const [keluar, setKeluar] = useState(false);

  async function logout() {
    setKeluar(true);
    await fetch("/api/auth/logout", { method: "POST" });
    // Muat ulang PENUH, bukan router.push. Yang menggambar sidebar dan menu
    // ini adalah root layout di server, dan root layout TIDAK dirender ulang
    // pada navigasi klien - jadi router.push akan memindahkan halaman ke
    // /login sambil tetap menampilkan sidebar dan nama pengguna yang baru saja
    // logout. Aturan lint di bawah menyarankan router.push untuk kasus umum;
    // kasus ini justru yang dikecualikannya.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/login");
  }

  return (
    <div className="flex items-center gap-3 border-l border-border pl-3">
      <div className="hidden text-right leading-tight sm:block">
        <p className="text-sm font-medium text-fg">{username}</p>
        <p className="text-xs text-fg-subtle">
          {peran === "superuser" ? "Superuser" : (tenant ?? "-")}
        </p>
      </div>
      {peran === "superuser" && <Badge tone="primary">super</Badge>}
      <Button size="sm" variant="ghost" onClick={() => void logout()} disabled={keluar}>
        {keluar ? "Keluar..." : "Keluar"}
      </Button>
    </div>
  );
}
