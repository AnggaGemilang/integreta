import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { THEME_BOOTSTRAP, ThemeToggle } from "@/components/ThemeToggle";
import { TenantGuard } from "@/components/TenantGuard";
import { TenantSwitcher } from "@/components/TenantSwitcher";
import { UserMenu } from "@/components/UserMenu";
import { isSuperuser, readSession, tenantOf } from "@/lib/session";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Integreta Dashboard",
  description: "Dashboard admin untuk Integreta Company Regulations",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // Sesi dibaca DI SINI, di server, lalu dioper ke bawah sebagai props.
  // Kedelapan halaman di bawah semuanya client component dan tidak bisa
  // membaca cookie httpOnly - dan memang tidak boleh: peran yang dikirim ke
  // browser adalah bahan menggambar menu, bukan bahan keputusan.
  const sesi = await readSession();

  return (
    <html
      lang="id"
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
            <Sidebar superuser={isSuperuser(sesi)} />
            <div className="flex flex-1 flex-col overflow-hidden">
              {/* Dulu memuat status backend juga - dipindah ke /settings.
                  Yang tersisa di sini murni yang perlu bisa dijangkau dari
                  halaman mana pun: pindah tenant (hanya superuser), tema,
                  dan identitas/keluar. */}
              <header className="flex items-center justify-end gap-3 border-b border-border bg-surface px-6 py-3">
                {isSuperuser(sesi) && <TenantSwitcher aktif={tenantOf(sesi)} />}
                <ThemeToggle />
                <UserMenu
                  username={sesi.username}
                  peran={isSuperuser(sesi) ? "superuser" : "perusahaan"}
                  tenant={tenantOf(sesi)}
                />
              </header>
              <main className="flex-1 overflow-y-auto">
                <div className="mx-auto flex max-w-6xl flex-col gap-6 p-6 lg:p-8">
                  <TenantGuard superuser={isSuperuser(sesi)} tenantDipilih={tenantOf(sesi) !== null}>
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
