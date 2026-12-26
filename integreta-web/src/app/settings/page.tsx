"use client";

import { useCallback, useEffect, useState } from "react";
import { Alert, Card, CardTitle, Dot, PageHeader, Spinner, cx } from "@/components/ui";

type Status = "checking" | "online" | "offline";

/**
 * Status backend, dulu nongkrong permanen di kanan atas tiap halaman.
 *
 * Dipindah ke sini karena ia bukan sesuatu yang perlu terlihat terus-menerus
 * sambil bekerja - cukup satu tempat yang bisa dibuka kalau memang curiga
 * ada yang salah. Sisa top bar jadi: tenant (superuser), tema, identitas.
 */
export default function SettingsPage() {
  const [status, setStatus] = useState<Status>("checking");
  const [terakhir, setTerakhir] = useState<Date | null>(null);
  const [memeriksa, setMemeriksa] = useState(false);

  // `manual` MEMANG tidak dipakai di badan fungsi - keberadaannya di tanda
  // tangan yang penting. periksaOtomatis() di bawah memanggil ini tanpa
  // argumen, jadi baris PERTAMA yang dieksekusi adalah `await fetch(...)`,
  // bukan setMemeriksa(true) secara sinkron. Itu yang membedakan "dipanggil
  // dari effect" (tidak boleh ada setState sinkron sebelum await pertama)
  // dari "dipanggil dari onClick tombol" (boleh, dan di situ argumennya
  // dikirim true supaya tombolnya menunjukkan sedang bekerja).
  const periksa = useCallback(async (manual?: boolean) => {
    if (manual) setMemeriksa(true);
    try {
      const res = await fetch("/api/health", { cache: "no-store" });
      setStatus(res.ok ? "online" : "offline");
    } catch {
      setStatus("offline");
    } finally {
      setTerakhir(new Date());
      if (manual) setMemeriksa(false);
    }
  }, []);

  useEffect(() => {
    const periksaOtomatis = () => void periksa();
    periksaOtomatis();
    const interval = setInterval(periksaOtomatis, 15000);
    return () => clearInterval(interval);
  }, [periksa]);

  return (
    <>
      <PageHeader title="Pengaturan" description="Hal-hal yang jarang disentuh, tapi perlu ada tempatnya." />

      <Card>
        <CardTitle hint="Diperiksa otomatis tiap 15 detik lewat /api/health - rute yang sengaja dibiarkan terbuka tanpa login, supaya bisa dicek dari mana saja.">
          Status backend
        </CardTitle>

        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            {status === "checking" ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <Dot tone={status === "online" ? "success" : "danger"} />
            )}
            <span
              className={cx(
                "text-sm font-medium",
                status === "offline" ? "text-danger-fg" : "text-fg",
              )}
            >
              {status === "checking" && "Memeriksa..."}
              {status === "online" && "Online"}
              {status === "offline" && "Tidak terjangkau"}
            </span>
          </div>
          <button
            type="button"
            onClick={() => void periksa(true)}
            disabled={memeriksa}
            className="rounded-md border border-border px-3 py-1.5 text-xs font-medium text-fg-muted hover:bg-surface-hover disabled:opacity-50"
          >
            {memeriksa ? "Memeriksa..." : "Periksa sekarang"}
          </button>
        </div>

        {terakhir && (
          <p className="text-xs text-fg-subtle">
            Terakhir diperiksa {terakhir.toLocaleTimeString("id-ID")}.
          </p>
        )}

        {status === "offline" && (
          <Alert tone="danger" title="API tidak menjawab.">
            Periksa apakah container-nya jalan: <code>docker compose ps</code> di
            direktori <code>integreta-app</code>. Kalau statusnya bukan &ldquo;Up&rdquo;,
            jalankan <code>docker compose up -d</code>.
          </Alert>
        )}
      </Card>
    </>
  );
}
