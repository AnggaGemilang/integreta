import { NextRequest, NextResponse } from "next/server";
import { FASTAPI_BASE_URL } from "@/lib/backend";
import { refresh } from "@/lib/oidc";
import { readSession, saveSession, tenantOf, type Session } from "@/lib/session";

/**
 * Semua panggilan dashboard ke backend lewat sini.
 *
 * Dua hal yang dikerjakan berkas ini dan tidak boleh pindah ke browser:
 *
 * 1. Memasang Authorization: Bearer dari sesi di server. Token tidak pernah
 *    sampai ke JavaScript halaman, jadi tidak ada yang bisa disalin dari
 *    DevTools maupun dicuri lewat XSS.
 * 2. Memasang X-Tenant-Slug dari sesi, BUKAN meneruskan header yang dikirim
 *    browser. Headernya disusun dari nol di bawah, jadi apa pun yang datang
 *    dari luar - termasuk X-Tenant-Slug karangan - tidak ikut terbawa.
 */

/** Rute backend yang memang publik; diteruskan tanpa kredensial apa pun. */
const PUBLIK = new Set(["health"]);

/** Disegarkan kalau sisa umurnya kurang dari ini. */
const MARGIN_DETIK = 60;

async function tokenSegar(sesi: Session): Promise<string | null> {
  const sisa = sesi.expiresAt - Math.floor(Date.now() / 1000);
  if (sisa > MARGIN_DETIK) return sesi.accessToken;

  // Disegarkan SEBELUM memanggil backend, bukan setelah dapat 401.
  //
  // Pola "coba dulu, kalau 401 refresh lalu ulangi" lebih umum, dan di sini ia
  // RUSAK: proxy membaca body permintaan dengan req.formData() / req.text(),
  // dan body hanya bisa dibaca sekali. Percobaan kedua akan mengirim body
  // kosong - artinya setiap unggah dokumen yang kebetulan jatuh tepat saat
  // token kedaluwarsa akan "berhasil" dengan berkas kosong.
  //
  // Margin 60 detik sekaligus menutupi selisih jam antara proses ini dan
  // Keycloak.
  try {
    const baru = await refresh(sesi.refreshToken);
    await saveSession({
      ...sesi,
      accessToken: baru.access_token,
      refreshToken: baru.refresh_token,
      expiresAt: Math.floor(Date.now() / 1000) + baru.expires_in,
    });
    return baru.access_token;
  } catch (e) {
    console.error("[proxy] refresh gagal:", e);
    return null;
  }
}

async function proxy(req: NextRequest, path: string[]) {
  const targetUrl = new URL(`${FASTAPI_BASE_URL}/${path.join("/")}`);
  targetUrl.search = req.nextUrl.search;

  // Dibangun dari NOL - tidak ada satu pun header dari browser yang diteruskan
  // begitu saja. Lihat catatan nomor 2 di atas.
  const headers = new Headers();

  if (!PUBLIK.has(path[0])) {
    const sesi = await readSession();
    if (!sesi) {
      return NextResponse.json({ detail: "Sesi berakhir. Silakan login lagi." }, { status: 401 });
    }

    const token = await tokenSegar(sesi);
    if (!token) {
      return NextResponse.json({ detail: "Sesi berakhir. Silakan login lagi." }, { status: 401 });
    }
    headers.set("Authorization", `Bearer ${token}`);

    const tenant = tenantOf(sesi);
    if (tenant) headers.set("X-Tenant-Slug", tenant);
  }

  const init: RequestInit = { method: req.method, headers };

  if (req.method !== "GET" && req.method !== "DELETE") {
    const contentType = req.headers.get("content-type") ?? "";
    if (contentType.includes("multipart/form-data")) {
      init.body = await req.formData();
    } else {
      headers.set("Content-Type", "application/json");
      init.body = await req.text();
    }
  }

  let upstreamResponse: Response;
  try {
    upstreamResponse = await fetch(targetUrl, init);
  } catch {
    return NextResponse.json(
      { detail: "Tidak bisa menghubungi backend. Pastikan FastAPI berjalan." },
      { status: 502 },
    );
  }

  const responseContentType = upstreamResponse.headers.get("content-type") ?? "application/json";
  const body = await upstreamResponse.arrayBuffer();

  return new NextResponse(body, {
    status: upstreamResponse.status,
    headers: { "content-type": responseContentType },
  });
}

type RouteContext = { params: Promise<{ path: string[] }> };

// Satu export per metode HTTP, dan daftarnya harus menutupi setiap metode yang
// dipakai backend. Metode yang tidak diekspor TIDAK jatuh ke proxy - Next
// menjawabnya 405 sendiri, tanpa menyentuh berkas ini. Itulah yang terjadi
// pada PUT: endpoint backendnya benar, curl langsung ke backend berhasil,
// tapi tombol "Simpan sumber" di browser diam-diam gagal karena hanya
// GET/POST/PATCH/DELETE yang ada di sini. Gejalanya menyesatkan, jadi: tambah
// endpoint dengan metode baru di backend, tambahkan juga exportnya di sini.

export async function GET(req: NextRequest, { params }: RouteContext) {
  const { path } = await params;
  return proxy(req, path);
}

export async function POST(req: NextRequest, { params }: RouteContext) {
  const { path } = await params;
  return proxy(req, path);
}

export async function PUT(req: NextRequest, { params }: RouteContext) {
  const { path } = await params;
  return proxy(req, path);
}

export async function PATCH(req: NextRequest, { params }: RouteContext) {
  const { path } = await params;
  return proxy(req, path);
}

export async function DELETE(req: NextRequest, { params }: RouteContext) {
  const { path } = await params;
  return proxy(req, path);
}
