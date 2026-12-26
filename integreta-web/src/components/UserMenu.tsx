"use client";

import { useEffect, useRef, useState } from "react";
import { Badge, Button, cx } from "@/components/ui";
import { t, type Locale } from "@/lib/i18n";

export function UserMenu({
  username,
  peran,
  tenant,
  locale,
}: {
  username: string;
  peran: "superuser" | "perusahaan";
  tenant: string | null;
  locale: Locale;
}) {
  const dict = t(locale).userMenu;
  const [keluar, setKeluar] = useState(false);
  const [terbuka, setTerbuka] = useState(false);
  const kotak = useRef<HTMLDivElement>(null);

  // Tertutup begitu diklik di luar kotaknya - satu-satunya cara tombol Keluar
  // boleh tersembunyi di balik klik username tanpa jadi jebakan (terbuka
  // terus sampai orang menemukan cara menutupnya).
  useEffect(() => {
    if (!terbuka) return;
    function tutupJikaDiLuar(e: MouseEvent) {
      if (kotak.current && !kotak.current.contains(e.target as Node)) setTerbuka(false);
    }
    document.addEventListener("mousedown", tutupJikaDiLuar);
    return () => document.removeEventListener("mousedown", tutupJikaDiLuar);
  }, [terbuka]);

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
    // Tanpa bingkai/latar sendiri, sama seperti TenantSwitcher - lihat
    // catatan di sana. Dulu ada border-l di sini untuk memisahkan dari
    // TenantSwitcher; sekarang pemisahnya satu, milik kelompoknya (layout.tsx).
    <div ref={kotak} className="relative">
      <button
        type="button"
        onClick={() => setTerbuka((v) => !v)}
        aria-expanded={terbuka}
        aria-haspopup="menu"
        className="flex items-center gap-2 rounded-lg py-1 pl-2 pr-1.5 transition-colors hover:bg-surface-hover"
      >
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-fg">
          {username.slice(0, 1).toUpperCase()}
        </span>
        <div className="hidden text-left leading-tight sm:block">
          <p className="text-sm font-medium text-fg">{username}</p>
          <p className="text-xs text-fg-subtle">
            {peran === "superuser" ? dict.superuser : (tenant ?? "-")}
          </p>
        </div>
        {peran === "superuser" && <Badge tone="primary">super</Badge>}
        {/* Chevron - satu-satunya isyarat visual bahwa ini bisa diklik dan
            menyimpan sesuatu di baliknya (tombol Keluar), bukan sekadar
            label nama yang statis. */}
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={cx("h-3.5 w-3.5 text-fg-subtle transition-transform", terbuka && "rotate-180")}
          aria-hidden
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>

      {terbuka && (
        <div
          role="menu"
          className="absolute right-0 top-full z-10 mt-1.5 min-w-[9rem] rounded-lg border border-border bg-surface p-1 shadow-lg"
        >
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void logout()}
            disabled={keluar}
            className="w-full justify-start"
          >
            {keluar ? dict.loggingOut : dict.logout}
          </Button>
        </div>
      )}
    </div>
  );
}
