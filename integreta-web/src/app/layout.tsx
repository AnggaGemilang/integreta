import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { THEME_BOOTSTRAP } from "@/components/ThemeToggle";
import { TenantGuard } from "@/components/TenantGuard";
import { TenantSwitcher } from "@/components/TenantSwitcher";
import { UserMenu } from "@/components/UserMenu";
import { isSuperuser, readSession, tenantOf } from "@/lib/session";
import { t } from "@/lib/i18n";
import { readLocale } from "@/lib/locale";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export async function generateMetadata(): Promise<Metadata> {
  const dict = t(await readLocale()).metadata;
  return { title: dict.title, description: dict.description };
}

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // Sesi dibaca DI SINI, di server, lalu dioper ke bawah sebagai props.
  // Kedelapan halaman di bawah semuanya client component dan tidak bisa
  // membaca cookie httpOnly - dan memang tidak boleh: peran yang dikirim ke
  // browser adalah bahan menggambar menu, bukan bahan keputusan.
  const sesi = await readSession();
  // Bahasa yang sama, dibaca dengan cara yang sama - lihat lib/locale.ts.
  const locale = await readLocale();

  return (
    <html
      lang={locale}
      // suppressHydrationWarning khusus untuk <html>: skrip di bawah menambah
      // class `dark` sebelum React jalan, jadi markup server dan klien memang
      // berbeda di sini - dan itu disengaja.
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full`}
    >
      <head>
        {/* Berjalan sebelum paint pertama. Tanpa ini, pengguna mode gelap
            melihat kilatan putih di tiap muat halaman, karena tema tersimpan
            baru terbaca setelah React hidrasi. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP }} />
      </head>
      <body className="min-h-full bg-bg text-fg">
        {sesi === null ? (
          // Belum login: halaman login saja, tanpa kerangka dashboard. Tidak
          // perlu route group terpisah karena proxy.ts sudah memastikan
          // /login adalah satu-satunya halaman yang bisa sampai ke sini
          // tanpa sesi.
          children
        ) : (
          <div className="flex h-screen">
            <Sidebar superuser={isSuperuser(sesi)} locale={locale} />
            <div className="flex flex-1 flex-col overflow-hidden">
              {/* Dulu memuat status backend juga - dipindah ke /settings.
                  Dulu juga memuat tema dan bahasa - sekarang di kaki sidebar
                  (lihat Sidebar.tsx), supaya navbar ini murni identitas: tenant
                  mana yang dibuka (hanya superuser) dan siapa yang login.
                  Keduanya dibungkus SATU kelompok (bg-bg-subtle, border, rounded),
                  bukan dua elemen lepas yang masing-masing menata bingkainya
                  sendiri - itulah yang membuatnya terlihat sebagai satu modul
                  navbar, bukan dua widget yang kebetulan bersebelahan. */}
              <header className="flex items-center justify-end border-b border-border bg-surface px-6 py-3">
                <div className="flex items-center gap-1 rounded-lg border border-border bg-bg-subtle py-1 pl-1 pr-1.5">
                  {isSuperuser(sesi) && (
                    <>
                      <TenantSwitcher aktif={tenantOf(sesi)} locale={locale} />
                      <div className="h-5 w-px shrink-0 bg-border" />
                    </>
                  )}
                  <UserMenu
                    username={sesi.username}
                    peran={isSuperuser(sesi) ? "superuser" : "perusahaan"}
                    tenant={tenantOf(sesi)}
                    locale={locale}
                  />
                </div>
              </header>
              <main className="flex-1 overflow-y-auto">
                <div className="mx-auto flex max-w-6xl flex-col gap-6 p-6 lg:p-8">
                  <TenantGuard
                    superuser={isSuperuser(sesi)}
                    tenantDipilih={tenantOf(sesi) !== null}
                    locale={locale}
                  >
                    {children}
                  </TenantGuard>
                </div>
              </main>
            </div>
          </div>
        )}
      </body>
    </html>
  );
}
