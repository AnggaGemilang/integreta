"use client";

import { useEffect, useState } from "react";
import { t, type Locale } from "@/lib/i18n";

type Theme = "light" | "dark" | "system";

const STORAGE_KEY = "integreta-theme";

/** Nama cookie, HARUS sama persis dengan yang dibaca
 * keycloak/themes/integreta/login/resources/js/integreta.js - dua berkas
 * berbeda yang harus sepakat soal satu nama ini, karena tidak ada impor yang
 * menghubungkannya (satu dilayani Next, satu lagi aset statis Keycloak). */
const THEME_COOKIE = "integreta_theme";

/** Satu tahun. Preferensi tampilan bukan sesuatu yang perlu diminta ulang. */
const COOKIE_MAX_AGE = 60 * 60 * 24 * 365;

/** Ditulis TANPA atribut Domain dengan sengaja - itu yang membuatnya
 * host-only: terikat ke hostname literal yang sedang dibuka (mis. IP
 * tailnet atau localhost), tapi TIDAK terikat ke port. Cookie memang tidak
 * pernah membawa info port di spesifikasinya, jadi cookie yang ditulis di
 * sini (dashboard, port 3001) otomatis ikut terkirim saat browser membuka
 * Keycloak di host yang sama lewat port 8080 - itulah jalan satu-satunya
 * preferensi tema dashboard bisa "dilihat" halaman login. */
function tulisCookieTema(theme: Theme) {
  document.cookie = `${THEME_COOKIE}=${theme}; path=/; max-age=${COOKIE_MAX_AGE}; samesite=lax`;
}

/** Dijalankan sebelum React, di <head>. Lihat komentar di layout.tsx.
 * Cookie dibaca LEBIH DULU, localStorage jadi cadangan - supaya pengguna
 * yang sudah pernah memilih tema sebelum cookie ini ada tidak kehilangan
 * pilihannya di percobaan muat pertama setelah pembaruan ini. */
export const THEME_BOOTSTRAP = `
(function () {
  try {
    var m = document.cookie.match(/(?:^|; )${THEME_COOKIE}=([^;]*)/);
    var stored = m ? decodeURIComponent(m[1]) : localStorage.getItem('${STORAGE_KEY}');
    var dark = stored === 'dark' ||
      ((!stored || stored === 'system') &&
        window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.classList.toggle('dark', dark);
  } catch (e) {}
  requestAnimationFrame(function () {
    document.documentElement.classList.add('theme-ready');
  });
})();
`;

function apply(theme: Theme) {
  const dark =
    theme === "dark" ||
    (theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
}

const ICONS: Record<Theme, React.ReactNode> = {
  light: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  ),
  system: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
      <rect x="2" y="3" width="20" height="14" rx="2" />
      <path d="M8 21h8M12 17v4" />
    </svg>
  ),
  dark: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  ),
};

const ORDER: Theme[] = ["light", "system", "dark"];

export function ThemeToggle({ locale, bare = false }: { locale: Locale; bare?: boolean }) {
  const dict = t(locale).theme;
  const labels: Record<Theme, string> = { light: dict.light, system: dict.system, dark: dict.dark };
  const [theme, setTheme] = useState<Theme>("system");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Dibaca setelah mount, bukan saat render: localStorage tidak ada di
    // server, dan menebaknya akan membuat markup server dan klien berbeda.
    const stored = (localStorage.getItem(STORAGE_KEY) as Theme | null) ?? "system";
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reading a browser-only store on mount
    setTheme(stored);
    setReady(true);
    // Migrasi diam-diam untuk pengguna yang sempat memilih tema sebelum
    // cookie ini ada: localStorage sudah terisi, cookie belum. Tanpa baris
    // ini, pilihan lamanya baru ikut ke halaman login setelah mereka
    // membuka toggle sekali lagi.
    tulisCookieTema(stored);

    // Kalau pilihannya "ikuti sistem", ikut berubah saat sistemnya berubah.
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      if ((localStorage.getItem(STORAGE_KEY) as Theme | null) === "dark") return;
      if ((localStorage.getItem(STORAGE_KEY) as Theme | null) === "light") return;
      apply("system");
    };
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);

  function choose(next: Theme) {
    setTheme(next);
    localStorage.setItem(STORAGE_KEY, next);
    tulisCookieTema(next);
    apply(next);
  }

  return (
    <div
      className={
        bare
          ? "no-theme-transition flex items-center gap-0.5"
          : "no-theme-transition flex items-center gap-0.5 rounded-lg border border-border bg-surface p-0.5"
      }
      role="group"
      aria-label={dict.groupLabel}
    >
      {ORDER.map((option) => {
        const active = ready && theme === option;
        return (
          <button
            key={option}
            type="button"
            onClick={() => choose(option)}
            aria-label={labels[option]}
            aria-pressed={active}
            title={labels[option]}
            className={
              active
                ? "rounded-md bg-primary-subtle p-1.5 text-primary-subtle-fg"
                : "rounded-md p-1.5 text-fg-subtle hover:bg-surface-hover hover:text-fg"
            }
          >
            {ICONS[option]}
          </button>
        );
      })}
    </div>
  );
}
