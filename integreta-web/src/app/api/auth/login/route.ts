import { NextRequest, NextResponse } from "next/server";
import { AUTH_READY, endpoints, pkce, redirectUri } from "@/lib/oidc";
import { requestOrigin } from "@/lib/request-origin";
import { cookieOptions } from "@/lib/session";
import { LOCALE_COOKIE, parseLocale } from "@/lib/i18n";

/** Mulai login: lempar ke Keycloak dengan PKCE. */
export async function GET(req: NextRequest) {
  if (!AUTH_READY) {
    return NextResponse.json(
      { detail: "KEYCLOAK_ISSUER atau KEYCLOAK_CLIENT_SECRET belum diisi di .env.local" },
      { status: 503 },
    );
  }

  const origin = requestOrigin(req);
  const { verifier, challenge, state } = pkce();

  // Ke mana setelah login. Hanya path relatif yang diterima: nilai ini datang
  // dari query string, jadi menerima URL penuh akan menjadikan halaman login
  // ini alat untuk melempar orang ke situs mana pun dengan tautan yang
  // alamatnya terlihat milik kita.
  const tujuan = req.nextUrl.searchParams.get("next") ?? "/";
  const next = tujuan.startsWith("/") && !tujuan.startsWith("//") ? tujuan : "/";

  const url = new URL(endpoints.authorize);
  url.searchParams.set("client_id", process.env.KEYCLOAK_CLIENT_ID ?? "integreta-dashboard");
  url.searchParams.set("redirect_uri", redirectUri(origin));
  url.searchParams.set("response_type", "code");
  url.searchParams.set("scope", "openid profile");
  url.searchParams.set("state", state);
  url.searchParams.set("code_challenge", challenge);
  url.searchParams.set("code_challenge_method", "S256");
  // Bahasa yang dipilih di dashboard (cookie integreta_locale, lihat
  // LanguageToggle.tsx) ikut dikirim ke Keycloak lewat parameter OIDC standar
  // ui_locales - itulah yang membuat tema login kita membuka langsung dalam
  // bahasa yang sama, tanpa perlu dropdown bahasa Keycloak disentuh dulu.
  url.searchParams.set("ui_locales", parseLocale(req.cookies.get(LOCALE_COOKIE)?.value));

  const res = NextResponse.redirect(url);
  // Umur pendek: ini cuma untuk satu perjalanan ke Keycloak dan kembali.
  const sepuluhMenit = cookieOptions(600);
  res.cookies.set("kc_verifier", verifier, sepuluhMenit);
  res.cookies.set("kc_state", state, sepuluhMenit);
  res.cookies.set("kc_next", next, sepuluhMenit);
  return res;
}
