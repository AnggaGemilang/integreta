import "server-only";

import type { NextRequest } from "next/server";

/**
 * Alamat yang SUNGGUHAN dipakai browser untuk mencapai server ini.
 *
 * `req.nextUrl.origin` TIDAK bisa dipakai untuk ini - sudah dibuktikan lewat
 * curl, bukan ditebak dari dokumentasi: memanggil dari IP tailnet, bahkan
 * dengan header Host diset eksplisit ke IP itu, `req.nextUrl.origin` tetap
 * mengembalikan `http://localhost:3001`. Gejalanya baru terlihat setelah
 * Keycloak mengembalikan kode otorisasi - karena `redirect_uri` yang dikirim
 * ke Keycloak sudah terlanjur berisi `localhost`, browser yang membuka
 * dashboard lewat Tailscale diarahkan balik ke `localhost:3001/api/auth/
 * callback`, alamat yang TIDAK bisa dijangkaunya sama sekali.
 *
 * Yang benar-benar dikirim browser adalah header Host, jadi itu yang dibaca
 * di sini - bukan nextUrl.
 *
 * Ini aman dipercaya walau datang dari klien: redirect_uri yang dihasilkan
 * harus cocok PERSIS dengan salah satu yang terdaftar di client Keycloak
 * (lihat keycloak/realm-integreta.json -> redirectUris). Memalsukan header
 * Host ke domain lain hanya membuat Keycloak menjawab "redirect_uri tidak
 * valid" - domain itu sendiri tidak pernah dipercaya untuk apa pun di luar
 * perbandingan string itu.
 */
export function requestOrigin(req: NextRequest): string {
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  const proto = req.headers.get("x-forwarded-proto") ?? "http";
  if (!host) {
    // Tidak pernah benar-benar terjadi di HTTP - Host wajib ada sejak
    // HTTP/1.1. Kalau ini tercapai, lebih baik error jelas di sini daripada
    // redirect_uri yang diam-diam salah lagi.
    throw new Error("Permintaan tidak membawa header Host");
  }
  return `${proto}://${host}`;
}
