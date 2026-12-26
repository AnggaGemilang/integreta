import { NextRequest, NextResponse } from "next/server";
import { exchangeCode, readClaims } from "@/lib/oidc";
import { requestOrigin } from "@/lib/request-origin";
import { SESSION_COOKIE, cookieOptions, createSession } from "@/lib/session";

function kembaliKeLogin(req: NextRequest, alasan: string) {
  console.error("[auth] callback gagal:", alasan);
  const url = new URL("/login", requestOrigin(req));
  url.searchParams.set("error", "1");
  return NextResponse.redirect(url);
}

/** Keycloak mengembalikan pengguna ke sini dengan authorization code. */
export async function GET(req: NextRequest) {
  const code = req.nextUrl.searchParams.get("code");
  const state = req.nextUrl.searchParams.get("state");

  const verifier = req.cookies.get("kc_verifier")?.value;
  const harapan = req.cookies.get("kc_state")?.value;
  const next = req.cookies.get("kc_next")?.value ?? "/";

  if (req.nextUrl.searchParams.get("error")) {
    return kembaliKeLogin(req, req.nextUrl.searchParams.get("error") ?? "ditolak Keycloak");
  }
  if (!code || !verifier) return kembaliKeLogin(req, "code atau verifier hilang");

  // State dicocokkan dengan yang disimpan sebelum berangkat. Tanpa ini, sebuah
  // halaman lain bisa mengirim pengguna ke URL callback ini dengan code milik
  // AKUN PENYERANG, dan korban berakhir login sebagai orang lain tanpa sadar.
  if (!state || !harapan || state !== harapan) {
    return kembaliKeLogin(req, "state tidak cocok");
  }

  // HARUS sama persis dengan redirect_uri yang dikirim saat berangkat ke
  // Keycloak (lihat login/route.ts) - itu syarat OAuth, dan sejak keduanya
  // sama-sama memakai requestOrigin() sekarang, keduanya otomatis cocok
  // selama diakses dari host yang sama.
  const origin = requestOrigin(req);

  let token;
  try {
    token = await exchangeCode(code, verifier, origin);
  } catch (e) {
    return kembaliKeLogin(req, e instanceof Error ? e.message : "penukaran code gagal");
  }

  const klaim = readClaims(token.access_token);
  const superuser = klaim.roles.includes("superuser");

  if (!superuser && !klaim.tenant) {
    // Akun 'company' tanpa atribut tenant. Backend akan menolaknya dengan 403
    // di setiap permintaan, jadi lebih baik dihentikan di sini dengan kalimat
    // yang menjelaskan apa yang harus diperbaiki, daripada dashboard yang
    // terbuka tapi seluruh isinya error.
    const url = new URL("/login", origin);
    url.searchParams.set("error", "tanpa-tenant");
    return NextResponse.redirect(url);
  }

  const id = await createSession({
    sub: klaim.sub,
    username: klaim.username,
    roles: klaim.roles,
    tenant: klaim.tenant,
    // Superuser memilih tenantnya nanti; sampai itu terjadi ia hanya bisa
    // membuka halaman yang tidak terikat tenant (/tenants).
    selectedTenant: null,
    accessToken: token.access_token,
    refreshToken: token.refresh_token,
    expiresAt: Math.floor(Date.now() / 1000) + token.expires_in,
  });

  const res = NextResponse.redirect(
    new URL(superuser ? "/tenants" : next, origin),
  );
  res.cookies.set(SESSION_COOKIE, id, cookieOptions());
  for (const c of ["kc_verifier", "kc_state", "kc_next"]) res.cookies.delete(c);
  return res;
}
