"use client";

import { LOCALE_COOKIE, LOCALE_COOKIE_MAX_AGE, t, type Locale } from "@/lib/i18n";

/** Ditulis TANPA atribut Domain, sama seperti integreta_theme di
 * ThemeToggle.tsx - host-only, sehingga ikut terkirim ke Keycloak di host
 * yang sama lewat port lain. src/app/api/auth/login/route.ts membaca cookie
 * ini untuk mengirim `ui_locales` ke Keycloak, dan integreta.js membacanya
 * untuk memilih bahasa placeholder - tiga tempat, satu cookie. */
function tulisCookieBahasa(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=${LOCALE_COOKIE_MAX_AGE}; samesite=lax`;
}

const OPTIONS: Locale[] = ["en", "id"];

/** Dipilih dari server lewat prop `locale` (readLocale() di layout.tsx), BUKAN
 * dibaca ulang dari cookie di sini - teks yang berubah menurut bahasa harus
 * sama persis antara markup server dan klien, dan satu-satunya cara memastikan
 * itu adalah memakai nilai yang sama yang dipakai server untuk merender
 * seluruh halaman. Beda dengan ThemeToggle, yang hanya perlu mengubah class
 * CSS - bukan teks - sehingga aman dibaca ulang di klien. */
export function LanguageToggle({ locale, bare = false }: { locale: Locale; bare?: boolean }) {
  const dict = t(locale);

  function choose(next: Locale) {
    if (next === locale) return;
    tulisCookieBahasa(next);
    // Reload penuh, bukan router.push: separuh teks kerangka (sidebar, menu
    // pengguna, judul tab) datang dari render server, dan navigasi klien
    // tidak merender ulang layout.
    window.location.reload();
  }

  return (
    <div
      className={
        bare
          ? "flex items-center gap-0.5"
          : "flex items-center gap-0.5 rounded-lg border border-border bg-surface p-0.5"
      }
      role="group"
      aria-label={dict.language.groupLabel}
    >
      {OPTIONS.map((option) => {
        const active = locale === option;
        return (
          <button
            key={option}
            type="button"
            onClick={() => choose(option)}
            aria-label={option === "en" ? dict.language.en : dict.language.id}
            aria-pressed={active}
            title={option === "en" ? dict.language.en : dict.language.id}
            className={
              active
                ? "rounded-md bg-primary-subtle px-1.5 py-1 text-xs font-semibold text-primary-subtle-fg"
                : "rounded-md px-1.5 py-1 text-xs font-medium text-fg-subtle hover:bg-surface-hover hover:text-fg"
            }
          >
            {option.toUpperCase()}
          </button>
        );
      })}
    </div>
  );
}
