import "server-only";

import { createHash, randomBytes } from "crypto";

/**
 * Percakapan dengan Keycloak: authorization code + PKCE, lalu refresh.
 *
 * Ditulis tangan alih-alih memakai Auth.js karena yang dibutuhkan cuma satu
 * provider dan satu alur. Auth.js membawa lapisan adapter, callback, dan
 * konfigurasi untuk puluhan provider yang tidak satu pun dipakai di sini -
 * dan setiap lapisan itu tetap harus dipahami ketika ada yang salah.
 */

const ISSUER = process.env.KEYCLOAK_ISSUER ?? "";
const CLIENT_ID = process.env.KEYCLOAK_CLIENT_ID ?? "integreta-dashboard";
const CLIENT_SECRET = process.env.KEYCLOAK_CLIENT_SECRET ?? "";

export const AUTH_READY = Boolean(ISSUER && CLIENT_SECRET);

export const endpoints = {
  authorize: `${ISSUER}/protocol/openid-connect/auth`,
  token: `${ISSUER}/protocol/openid-connect/token`,
  logout: `${ISSUER}/protocol/openid-connect/logout`,
};

export function redirectUri(origin: string) {
  return `${origin}/api/auth/callback`;
}

export function pkce() {
  const verifier = randomBytes(32).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  return { verifier, challenge, state: randomBytes(16).toString("base64url") };
}

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
};

async function postToken(body: Record<string, string>): Promise<TokenResponse> {
  const res = await fetch(endpoints.token, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: CLIENT_ID,
      client_secret: CLIENT_SECRET,
      ...body,
    }),
    cache: "no-store",
  });
  if (!res.ok) {
    // Isi jawabannya TIDAK ikut dilempar ke pemanggil: ia bisa memuat petunjuk
    // tentang kredensial client. Cukup di log server.
    console.error("[oidc] token endpoint", res.status, await res.text().catch(() => ""));
    throw new Error(`Keycloak menolak (${res.status})`);
  }
  return (await res.json()) as TokenResponse;
}

export const exchangeCode = (code: string, verifier: string, origin: string) =>
  postToken({
    grant_type: "authorization_code",
    code,
    code_verifier: verifier,
    redirect_uri: redirectUri(origin),
  });

export const refresh = (refreshToken: string) =>
  postToken({ grant_type: "refresh_token", refresh_token: refreshToken });

/**
 * Isi token, TANPA memverifikasi tanda tangannya.
 *
 * Boleh di sini, dan hanya di sini, karena tokennya baru saja diambil sendiri
 * dari endpoint token Keycloak lewat koneksi server-ke-server - bukan diterima
 * dari browser. Yang dipakai hasilnya juga cuma keputusan tampilan (menu apa
 * yang digambar, tenant mana yang dipilih).
 *
 * Yang memutuskan boleh-tidaknya tetap FastAPI, dan di sana tanda tangannya
 * DIPERIKSA - lihat app/infra/jwt_verifier.py. Jadi kalau berkas ini keliru,
 * akibatnya menu yang salah gambar, bukan data yang salah keluar.
 */
export function readClaims(token: string): {
  sub: string;
  username: string;
  roles: string[];
  tenant: string | null;
} {
  const payload = JSON.parse(
    Buffer.from(token.split(".")[1], "base64url").toString("utf8"),
  );
  const tenant = payload.tenant;
  return {
    sub: payload.sub,
    username: payload.preferred_username ?? payload.sub,
    roles: Array.isArray(payload.realm_access?.roles) ? payload.realm_access.roles : [],
    tenant: typeof tenant === "string" && tenant.trim() ? tenant.trim() : null,
  };
}
