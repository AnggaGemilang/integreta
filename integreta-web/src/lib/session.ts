import "server-only";

import { createClient, type RedisClientType } from "redis";
import { cookies } from "next/headers";
import { randomBytes } from "crypto";

/**
 * Sesi login, disimpan di Redis dengan cookie yang hanya berisi id-nya.
 *
 * Pilihan yang paling lumrah untuk ini adalah menaruh seluruh sesi di dalam
 * cookie terenkripsi, dan itu memang lebih sedikit bagian bergeraknya. Yang
 * membuatnya ditolak di sini adalah angkanya: access token Keycloak terukur
 * 1346 byte dan refresh token 678 byte, jadi sesi terenkripsinya ~3046 byte
 * dari batas 4096 byte per cookie. Muat hari ini, tapi sisanya tipis - dan
 * token ITU TUMBUH setiap pengguna dapat role atau klaim baru. Mode gagalnya
 * yang paling jelek: browser membuang cookie yang kelewat besar TANPA error,
 * jadi gejalanya "login tidak pernah berhasil" tanpa apa pun di log.
 *
 * Imbalannya, selain ruang: logout jadi benar-benar mencabut sesi di server,
 * bukan sekadar menyuruh browser melupakannya.
 */

export const SESSION_COOKIE = "integreta_sesi";

/** Sesi menganggur dibuang setelah ini. Sejalan dengan ssoSessionIdleTimeout. */
const SESSION_TTL_SECONDS = 60 * 60;

export type Session = {
  sub: string;
  username: string;
  roles: string[];
  /** Dari klaim token untuk pengguna perusahaan; null untuk superuser. */
  tenant: string | null;
  /** Tenant yang sedang dibuka superuser. Diabaikan untuk peran lain. */
  selectedTenant: string | null;
  accessToken: string;
  refreshToken: string;
  /** Epoch detik. */
  expiresAt: number;
};

let client: RedisClientType | null = null;

async function redis(): Promise<RedisClientType> {
  // Satu koneksi per proses. Next dev memuat ulang modul berkali-kali, jadi
  // tanpa penjaga ini setiap perubahan berkas menambah satu koneksi lagi.
  if (client?.isOpen) return client;
  client = createClient({ url: process.env.REDIS_URL ?? "redis://127.0.0.1:6380/1" });
  client.on("error", (e) => console.error("[sesi] Redis:", e.message));
  await client.connect();
  return client;
}

const key = (id: string) => `sesi:${id}`;

export async function createSession(data: Session): Promise<string> {
  const id = randomBytes(32).toString("base64url");
  const r = await redis();
  await r.set(key(id), JSON.stringify(data), { EX: SESSION_TTL_SECONDS });
  return id;
}

export async function readSession(): Promise<Session | null> {
  const id = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!id) return null;
  try {
    const raw = await (await redis()).get(key(id));
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch (e) {
    // Redis mati bukan alasan untuk menganggap orang sudah login.
    console.error("[sesi] gagal membaca:", e);
    return null;
  }
}

export async function saveSession(data: Session): Promise<void> {
  const id = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!id) return;
  const r = await redis();
  // KEEPTTL: menyimpan token yang baru di-refresh tidak boleh memperpanjang
  // umur sesi. Kalau ia memperpanjang, sesi yang halamannya dibiarkan terbuka
  // dan menyegarkan sendiri tiap 15 menit tidak akan pernah kedaluwarsa.
  await r.set(key(id), JSON.stringify(data), { KEEPTTL: true });
}

export async function destroySession(): Promise<void> {
  const jar = await cookies();
  const id = jar.get(SESSION_COOKIE)?.value;
  if (id) {
    try {
      await (await redis()).del(key(id));
    } catch (e) {
      console.error("[sesi] gagal menghapus:", e);
    }
  }
  jar.delete(SESSION_COOKIE);
}

export function cookieOptions(maxAge = SESSION_TTL_SECONDS) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    path: "/",
    maxAge,
    // Dashboard dijalankan lewat HTTP di jaringan tailnet, jadi menyetel
    // `secure` akan membuat cookienya tidak pernah terkirim sama sekali.
    // Nyalakan begitu ada TLS di depannya.
    secure: process.env.COOKIE_SECURE === "true",
  };
}

/** Tenant yang datanya sedang dilihat, menurut sesi - bukan menurut browser. */
export function tenantOf(session: Session): string | null {
  return session.roles.includes("superuser") ? session.selectedTenant : session.tenant;
}

export const isSuperuser = (s: Session) => s.roles.includes("superuser");
