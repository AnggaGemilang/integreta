import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { BackendStatus } from "@/components/BackendStatus";
import { THEME_BOOTSTRAP, ThemeToggle } from "@/components/ThemeToggle";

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

export default function RootLayout({ children }: LayoutProps<"/">) {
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
        <div className="flex h-screen">
          <Sidebar />
          <div className="flex flex-1 flex-col overflow-hidden">
            <header className="flex items-center justify-end gap-3 border-b border-border bg-surface px-6 py-3">
              <BackendStatus />
              <ThemeToggle />
            </header>
            <main className="flex-1 overflow-y-auto">
              <div className="mx-auto flex max-w-6xl flex-col gap-6 p-6 lg:p-8">{children}</div>
            </main>
          </div>
        </div>
      </body>
    </html>
  );
}
