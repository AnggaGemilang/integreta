import { NextRequest, NextResponse } from "next/server";
import { isSuperuser, readSession, saveSession } from "@/lib/session";

/**
 * Superuser memilih tenant mana yang sedang dibuka.
 *
 * Pilihannya disimpan DI SESI, bukan di cookie biasa atau di state React.
 * Itulah yang membuat header X-Tenant-Slug ke backend tidak pernah berasal
 * dari browser: proxy membacanya dari sesi yang sudah didekripsi di server.
 * Kalau nilainya bisa diubah dari sisi klien, seluruh pemisahan tenant hanya
 * sekuat tombol dropdown.
 */
export async function POST(req: NextRequest) {
  const sesi = await readSession();
  if (!sesi) return NextResponse.json({ detail: "Belum login" }, { status: 401 });

  if (!isSuperuser(sesi)) {
    // Pengguna perusahaan tenantnya ditentukan klaim token dan tidak bisa
    // dipilih. Backend juga menolaknya, ini sekadar menolak lebih awal.
    return NextResponse.json({ detail: "Khusus superuser" }, { status: 403 });
  }

  const { slug } = (await req.json().catch(() => ({}))) as { slug?: unknown };
  if (slug !== null && (typeof slug !== "string" || !/^[a-z0-9][a-z0-9-]{1,62}$/.test(slug))) {
    return NextResponse.json({ detail: "slug tenant tidak sah" }, { status: 422 });
  }

  await saveSession({ ...sesi, selectedTenant: slug });
  return NextResponse.json({ ok: true, selectedTenant: slug });
}
