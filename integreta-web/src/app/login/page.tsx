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
  // Sudah login tapi membuka /login - langsung masuk saja.
  if (await readSession()) redirect("/");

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

        <Alert tone="danger" title={masalah.judul}>
          {masalah.isi}
        </Alert>

        <Link
          href={masuk}
          prefetch={false}
          className="flex items-center justify-center rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-fg transition-colors hover:bg-primary-hover"
        >
          Coba masuk lagi
        </Link>
      </div>
    </div>
  );
}
