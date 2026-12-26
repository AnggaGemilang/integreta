import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE } from "@/lib/session";

/**
 * Pemeriksaan optimistis sebelum halaman dirender.
 *
 * Namanya proxy.ts, bukan middleware.ts: sejak Next 16 berkas middleware
 * sudah tidak dipakai lagi. Jangan tertukar dengan proxy API di
 * src/app/api/[...path]/route.ts - keduanya kebetulan bernama sama.
 *
 * Yang dikerjakan di sini HANYA "ada cookie sesi atau tidak", dan itu bukan
 * autentikasi. Isinya tidak dibaca dan tidak diperiksa ke Redis sama sekali -
 * tujuannya cuma supaya orang yang belum login melihat halaman login alih-alih
 * dashboard kosong yang semua datanya gagal dimuat.
 *
 * Gerbang yang sebenarnya ada dua lapis di belakang ini: route handler API
 * (yang membaca sesi sungguhan) dan FastAPI (yang memverifikasi tanda tangan
 * token). Keduanya tetap berlaku untuk permintaan yang tidak pernah lewat
 * sini - misalnya fetch ke /api/... langsung dari konsol browser.
 */
export function proxy(req: NextRequest) {
  const { pathname } = req.nextUrl;

  const bebas =
    pathname === "/login" ||
    pathname.startsWith("/api/auth/") ||
    pathname === "/api/health";

  if (bebas || req.cookies.has(SESSION_COOKIE)) return NextResponse.next();

  // Permintaan data dijawab 401 apa adanya. Melemparnya ke halaman login akan
  // membuat fetch() menerima HTML dengan status 200, lalu gagal di
  // res.json() dengan pesan yang tidak ada hubungannya dengan sebabnya.
  if (pathname.startsWith("/api/")) {
    return NextResponse.json({ detail: "Belum login" }, { status: 401 });
  }

  const url = new URL("/login", req.url);
  if (pathname !== "/") url.searchParams.set("next", pathname);
  return NextResponse.redirect(url);
}

export const config = {
  // Aset statis dan berkas internal Next dilewati - memeriksanya tidak ada
  // gunanya dan membuat setiap gambar melewati satu fungsi tambahan.
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
