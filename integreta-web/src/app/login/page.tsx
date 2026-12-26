import Link from "next/link";
import { redirect } from "next/navigation";
import { Alert } from "@/components/ui";
import { LanguageToggle } from "@/components/LanguageToggle";
import { readSession } from "@/lib/session";
import { t } from "@/lib/i18n";
import { readLocale } from "@/lib/locale";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; next?: string }>;
}) {
  // Sudah login tapi membuka /login - langsung masuk saja.
  if (await readSession()) redirect("/");

  const locale = await readLocale();
  const dict = t(locale);
  const PESAN: Record<string, { judul: string; isi: string }> = {
    "tanpa-tenant": { judul: dict.login.noTenant.title, isi: dict.login.noTenant.body },
    "1": { judul: dict.login.generic.title, isi: dict.login.generic.body },
  };

  const { error, next } = await searchParams;
  const masuk = next ? `/api/auth/login?next=${encodeURIComponent(next)}` : "/api/auth/login";

  // Jalur normal: tidak ada yang perlu ditanyakan di sini, jadi tidak ada yang
  // perlu ditampilkan. Halaman antara berisi satu tombol "Masuk" hanya menambah
  // satu klik ke tempat yang sama. Yang terlihat pengguna cuma form login.
  //
  // redirect() dari server, bukan <meta refresh> atau useEffect: tidak ada
  // kedipan halaman kosong, dan tidak ada yang perlu dirender di browser lebih
  // dulu.
  if (!error) redirect(masuk);

  // Yang tersisa hanyalah kasus galat. Ini TIDAK boleh ikut melempar otomatis:
  // 'tanpa-tenant' akan jadi lingkaran tak berujung antara sini dan Keycloak,
  // dan pengguna tidak pernah sempat membaca apa yang salah.
  const masalah = PESAN[error] ?? PESAN["1"];

  return (
    <div className="flex min-h-screen items-center justify-center bg-bg p-6">
      <div className="flex w-full max-w-sm flex-col gap-7">
        <div className="flex flex-col items-center gap-3 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-lg font-bold text-primary-fg">
            I
          </span>
          <div className="flex flex-col gap-0.5">
            <h1 className="text-xl font-semibold text-fg">{dict.brand}</h1>
            <p className="text-sm text-fg-muted">{dict.brandSubtitle}</p>
          </div>
        </div>

        <Alert tone="danger" title={masalah.judul}>
          {masalah.isi}
        </Alert>

        <Link
          href={masuk}
          prefetch={false}
          className="flex items-center justify-center rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-fg transition-colors hover:bg-primary-hover"
        >
          {dict.login.retry}
        </Link>
      </div>

      {/* Pojok KIRI bawah, sama dengan posisi toggle bahasa di tema login
          Keycloak (integreta.css + integreta.js), supaya kedua layar login
          (ini dan punya Keycloak) terasa satu kebiasaan. */}
      <div className="fixed bottom-5 left-5">
        <LanguageToggle locale={locale} />
      </div>
    </div>
  );
}
