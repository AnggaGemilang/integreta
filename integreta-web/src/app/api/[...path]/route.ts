import { NextRequest, NextResponse } from "next/server";
import { ADMIN_API_KEY, FASTAPI_BASE_URL } from "@/lib/backend";

async function proxy(req: NextRequest, path: string[]) {
  const targetUrl = new URL(`${FASTAPI_BASE_URL}/${path.join("/")}`);
  targetUrl.search = req.nextUrl.search;

  const headers = new Headers();
  headers.set("X-Admin-Key", ADMIN_API_KEY);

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
// pada PUT: endpoint backend-nya benar, curl langsung ke backend berhasil,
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
