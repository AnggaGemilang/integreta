import Link from "next/link";
import { redirect } from "next/navigation";
import { Alert } from "@/components/ui";
import { readSession } from "@/lib/session";

const PESAN: Record<string, { judul: string; isi: string }> = {
  "tanpa-tenant": {
    judul: "Akun ini belum ditautkan ke tenant mana pun.",
    isi:
      "Akunnya ada dan sandinya benar, tapi atribut 'tenant' di Keycloak masih kosong - " +
      "jadi tidak ada data perusahaan yang bisa dibuka. Minta administrator mengisinya " +
      "di konsol Keycloak, pada tab Attributes pengguna ini.",
  },
  "1": {
    judul: "Login tidak selesai.",
    isi: "Coba sekali lagi. Kalau terus berulang, lihat log server untuk alasannya.",
  },
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string; next?: string }>;
}) {
  // Sudah login tapi membuka /login - langsung masuk saja, bukan menampilkan
  // tombol yang tidak ada gunanya ditekan.
  if (await readSession()) redirect("/");

  const { error, next } = await searchParams;
  const masalah = error ? (PESAN[error] ?? PESAN["1"]) : null;

  const masuk = next ? `/api/auth/login?next=${encodeURIComponent(next)}` : "/api/auth/login";

  return (
    <div className="flex min-h-screen items-center justify-center bg-bg p-6">
      <div className="flex w-full max-w-sm flex-col gap-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-lg font-bold text-primary-fg">
            I
          </span>
          <div>
            <h1 className="text-xl font-semibold text-fg">Integreta</h1>
            <p className="text-sm text-fg-muted">Dashboard Admin</p>
          </div>
        </div>

        {masalah && (
          <Alert tone="danger" title={masalah.judul}>
            {masalah.isi}
          </Alert>
        )}

        <Link
          href={masuk}
          prefetch={false}
          className="flex items-center justify-center rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-fg transition-colors hover:bg-primary-hover"
        >
          Masuk
        </Link>

        <p className="text-center text-xs text-fg-subtle">
          Akun dan sandi dikelola di Keycloak, bukan di aplikasi ini.
        </p>
      </div>
    </div>
  );
}
