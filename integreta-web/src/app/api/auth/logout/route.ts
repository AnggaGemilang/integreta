import { NextRequest, NextResponse } from "next/server";
import { endpoints } from "@/lib/oidc";
import { requestOrigin } from "@/lib/request-origin";
import { SESSION_COOKIE, destroySession, readSession } from "@/lib/session";

export async function POST() {
  const sesi = await readSession();
  const refreshToken = sesi?.refreshToken;

  // Sesi di Redis dihapus DULU, sebelum memberi tahu Keycloak. Urutannya
  // penting: kalau Keycloak tidak bisa dihubungi, yang harus tetap terjadi
  // adalah sesi di sini mati. Logout yang gagal karena layanan lain sedang
  // bermasalah adalah logout yang tidak pernah bisa diandalkan.
  await destroySession();

  if (refreshToken) {
    try {
      await fetch(endpoints.logout, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          client_id: process.env.KEYCLOAK_CLIENT_ID ?? "integreta-dashboard",
          client_secret: process.env.KEYCLOAK_CLIENT_SECRET ?? "",
          refresh_token: refreshToken,
        }),
      });
    } catch (e) {
      console.error("[auth] Keycloak tidak bisa dihubungi saat logout:", e);
    }
  }

  const res = NextResponse.json({ ok: true });
  res.cookies.delete(SESSION_COOKIE);
  return res;
}

/** Dipakai kalau ada yang membuka /api/auth/logout langsung di browser. */
export async function GET(req: NextRequest) {
  await POST();
  const res = NextResponse.redirect(new URL("/login", requestOrigin(req)));
  res.cookies.delete(SESSION_COOKIE);
  return res;
}
