"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { cx } from "@/components/ui";
import { ThemeToggle } from "@/components/ThemeToggle";
import { LanguageToggle } from "@/components/LanguageToggle";
import { t, type Locale } from "@/lib/i18n";

function Icon({ d, filled }: { d: string; filled?: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-[1.125rem] w-[1.125rem] shrink-0"
      aria-hidden
    >
      <path d={d} />
    </svg>
  );
}

type Item = { href: string; label: string; icon: ReactNode };

/** Dikelompokkan menurut pekerjaan, bukan menurut urutan tabel dibuat.
 * Fungsi, bukan konstanta: label-labelnya ikut bahasa yang dipilih. */
function groupsOf(dict: ReturnType<typeof t>): { title: string; items: Item[] }[] {
  return [
    {
      title: dict.nav.groups.conversations,
      items: [
        { href: "/agents", label: dict.nav.agent, icon: <Icon d="M12 3 4 7v6c0 4.4 3.4 8.3 8 9 4.6-.7 8-4.6 8-9V7l-8-4Z" /> },
        { href: "/broadcast", label: dict.nav.broadcast, icon: <Icon d="M3 11v2a1 1 0 0 0 1 1h3l5 4V6L7 10H4a1 1 0 0 0-1 1Zm13.5-3a5 5 0 0 1 0 8M19 5a9 9 0 0 1 0 14" /> },
        { href: "/chat", label: dict.nav.chatTest, icon: <Icon d="M21 12a8 8 0 0 1-11.6 7.1L3 21l1.9-6.4A8 8 0 1 1 21 12Z" /> },
      ],
    },
    {
      title: dict.nav.groups.contentPeople,
      items: [
        { href: "/documents", label: dict.nav.documents, icon: <Icon d="M14 3v5h5M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" /> },
        { href: "/employees", label: dict.nav.employees, icon: <Icon d="M16 20v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M9.5 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm11 9v-1a4 4 0 0 0-3-3.9M16 4.1a4 4 0 0 1 0 7.8" /> },
      ],
    },
    {
      title: dict.nav.groups.monitoring,
      items: [
        { href: "/conversations", label: dict.nav.conversationLog, icon: <Icon d="M8 7h8M8 11h5M4 19V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H8l-4 3Z" /> },
        { href: "/sessions", label: dict.nav.activeSessions, icon: <Icon d="M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" /> },
        // Status backend dulu nongkrong permanen di top bar; sekarang di sini,
        // sebagai halaman tersendiri yang memang pemantauan - bukan sesuatu
        // yang perlu terlihat sambil bekerja di halaman lain.
        { href: "/settings", label: dict.nav.settings, icon: <Icon d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm8-3a7.97 7.97 0 0 0-.2-1.8l2-1.5-2-3.4-2.3.9a8 8 0 0 0-3-1.8L14 2h-4l-.5 2.4a8 8 0 0 0-3 1.8l-2.3-.9-2 3.4 2 1.5a8 8 0 0 0 0 3.6l-2 1.5 2 3.4 2.3-.9a8 8 0 0 0 3 1.8L10 22h4l.5-2.4a8 8 0 0 0 3-1.8l2.3.9 2-3.4-2-1.5c.13-.6.2-1.19.2-1.8Z" /> },
      ],
    },
  ];
}

/** Hanya tergambar untuk superuser.
 *
 * Menyembunyikan menu BUKAN keamanan - pengguna perusahaan yang memanggil
 * /api/tenants langsung dari konsol browser tetap dapat 403, dari backend,
 * karena require_superuser di sana yang menegakkannya. Ini soal tidak
 * menawarkan pintu yang akan terkunci. */
function khususSuperuserOf(dict: ReturnType<typeof t>): { title: string; items: Item[] } {
  return {
    title: dict.nav.groups.administration,
    items: [
      { href: "/tenants", label: dict.nav.tenants, icon: <Icon d="M3 21h18M5 21V7l7-4 7 4v14M9 21v-6h6v6" /> },
    ],
  };
}

export function Sidebar({ superuser = false, locale }: { superuser?: boolean; locale: Locale }) {
  const pathname = usePathname();
  const dict = t(locale);
  const groups = superuser ? [khususSuperuserOf(dict), ...groupsOf(dict)] : groupsOf(dict);

  return (
    <aside className="flex h-full w-60 shrink-0 flex-col border-r border-border bg-surface">
      <div className="flex items-center gap-2.5 px-5 py-5">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-fg">
          I
        </span>
        <div className="leading-tight">
          <p className="text-sm font-semibold text-fg">{dict.brand}</p>
          <p className="text-xs text-fg-subtle">{dict.brandSubtitle}</p>
        </div>
      </div>

      <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 pb-4">
        {groups.map((group) => (
          <div key={group.title} className="flex flex-col gap-0.5">
            <p className="px-3 pb-1.5 text-[0.6875rem] font-semibold uppercase tracking-wider text-fg-subtle">
              {group.title}
            </p>
            {group.items.map((item) => {
              // Halaman detail agent harus ikut menyorot "Agent", kalau tidak
              // orang kehilangan jejak posisinya begitu masuk ke editor.
              const active =
                pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cx(
                    "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                    active
                      ? "bg-primary-subtle text-primary-subtle-fg"
                      : "text-fg-muted hover:bg-surface-hover hover:text-fg",
                  )}
                >
                  {item.icon}
                  {item.label}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Preferensi tampilan - tema dan bahasa - pindah ke sini dari navbar.
          Navbar jadi murni identitas (tenant, username, keluar); dua pilihan
          ini jarang disentuh dibanding menu navigasi, jadi wajar ada di kaki
          sidebar, bukan di baris yang sama dengan hal yang dipakai tiap saat.
          SATU kartu (bg-bg-subtle, sama alasannya dengan kelompok navbar di
          layout.tsx: supaya terlihat terpisah dari latar aside yang bg-surface),
          tapi di DALAMNYA dua baris berlabel, bukan kedua toggle ditaruh
          sebaris dipisah satu garis - itu tadinya membuatnya kelihatan seperti
          SATU kontrol dengan lima opsi (terang/sistem/gelap/EN/ID), padahal
          tema dan bahasa adalah dua pengaturan yang berbeda. Label kecil di
          kiri tiap baris (dari dict.theme/dict.language - sudah ada, bukan
          kunci baru) adalah yang menegaskan itu dua baris, bukan satu. */}
      <div className="mx-3 mb-3 flex flex-col gap-1.5 rounded-lg border border-border bg-bg-subtle p-2">
        <div className="flex items-center gap-2">
          <span className="min-w-0 flex-1 truncate pl-0.5 text-[0.6875rem] font-medium text-fg-subtle">
            {dict.theme.groupLabel}
          </span>
          <ThemeToggle locale={locale} bare />
        </div>
        <div className="flex items-center gap-2">
          <span className="min-w-0 flex-1 truncate pl-0.5 text-[0.6875rem] font-medium text-fg-subtle">
            {dict.language.groupLabel}
          </span>
          <LanguageToggle locale={locale} bare />
        </div>
      </div>
    </aside>
  );
}
