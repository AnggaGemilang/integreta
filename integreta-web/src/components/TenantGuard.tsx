"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Alert } from "@/components/ui";

/**
 * Menahan halaman tenant-tertentu sampai superuser benar-benar memilih tenant.
 *
 * Tanpa ini: superuser login, mendarat di /tenants (benar), lalu klik menu
 * "Agent" di sidebar sebelum sempat memilih tenant di dropdown header. Setiap
 * halaman (Agent, Broadcast, Dokumen, ...) langsung memanggil /api/... tanpa
 * X-Tenant-Slug, backend menjawab 400 "superuser harus menyebut tenant", dan
 * yang terlihat di layar cuma "Gagal memuat daftar agent (400)" - benar
 * secara teknis, tidak membantu sama sekali.
 *
 * Diletakkan satu tempat, di layout, supaya tidak perlu diulang di delapan
 * halaman yang masing-masing baru tahu dirinya gagal SETELAH fetch-nya
 * selesai dan kembali 400.
 */
export function TenantGuard({
  superuser,
  tenantDipilih,
  children,
}: {
  superuser: boolean;
  tenantDipilih: boolean;
  children: ReactNode;
}) {
  const pathname = usePathname();

  // /tenants sengaja dikecualikan: itu satu-satunya halaman yang memang
  // bekerja DI ATAS tenant, bukan di dalam satu tenant - lihat
  // app/adapter/rest/routes/tenants.py di backend, pola yang sama.
  // /settings juga: isinya cuma status /api/health, rute publik yang tidak
  // pernah butuh X-Tenant-Slug.
  const bebasTenant = pathname === "/tenants" || pathname === "/settings";
  const perluTenant = superuser && !tenantDipilih && !bebasTenant;

  if (!perluTenant) return children;

  return (
    <Alert tone="warning" title="Pilih tenant dahulu.">
      Sebagai superuser, pilih tenant lewat dropdown di kanan atas untuk melihat
      data halaman ini - setiap tenant punya agent, dokumen, dan karyawannya
      sendiri, jadi tidak ada yang bisa ditampilkan sebelum satu dipilih.
    </Alert>
  );
}
