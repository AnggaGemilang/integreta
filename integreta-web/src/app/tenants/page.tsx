"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardTitle,
  Field,
  Input,
  PageHeader,
  Problems,
  Table,
  TableState,
  Tbody,
  Td,
  Th,
} from "@/components/ui";

type Tenant = {
  id: number;
  slug: string;
  display_name: string;
  company_name: string;
  is_active: boolean;
  whatsapp_provider: string;
  green_api_id_instance: string | null;
  secrets_set: Record<string, boolean>;
  admin_key_set: boolean;
  webhook_path: string;
};

const RAHASIA: { kolom: string; label: string }[] = [
  { kolom: "green_api_token", label: "Token Green API" },
  { kolom: "green_api_webhook_token", label: "Token webhook Green API" },
  { kolom: "whatsapp_access_token", label: "Access token Meta" },
  { kolom: "whatsapp_verify_token", label: "Verify token Meta" },
  { kolom: "whatsapp_app_secret", label: "App secret Meta" },
];

async function masalahDari(res: Response, bawaan: string): Promise<string[]> {
  const body = (await res.json().catch(() => null)) as { detail?: unknown } | null;
  const d = body?.detail;
  if (Array.isArray(d)) {
    return d.map((x) => {
      const e = x as { loc?: unknown[]; msg?: string };
      const kolom = Array.isArray(e.loc) ? e.loc[e.loc.length - 1] : "";
      return kolom ? `${kolom}: ${e.msg}` : String(e.msg);
    });
  }
  return [String(d ?? `${bawaan} (${res.status})`)];
}

export default function TenantsPage() {
  const [tenants, setTenants] = useState<Tenant[] | null>(null);
  const [error, setError] = useState<string[]>([]);
  const [formError, setFormError] = useState<string[]>([]);
  const [menyimpan, setMenyimpan] = useState(false);
  const [dibuka, setDibuka] = useState<string | null>(null);

  const muat = useCallback(async () => {
    setError([]);
    try {
      const res = await fetch("/api/tenants", { cache: "no-store" });
      if (!res.ok) throw new Error(`Gagal memuat daftar tenant (${res.status})`);
      setTenants((await res.json()) as Tenant[]);
    } catch (err) {
      setError([err instanceof Error ? err.message : "Gagal memuat daftar tenant"]);
      setTenants([]);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data fetch on mount
    void muat();
  }, [muat]);

  async function buat(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError([]);
    const form = event.currentTarget;
    const nilai = (nama: string) =>
      (form.elements.namedItem(nama) as HTMLInputElement).value.trim();

    setMenyimpan(true);
    try {
      const res = await fetch("/api/tenants", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          slug: nilai("slug"),
          display_name: nilai("display_name"),
          ...(nilai("company_name") ? { company_name: nilai("company_name") } : {}),
        }),
      });
      if (!res.ok) {
        setFormError(await masalahDari(res, "Gagal membuat tenant"));
        return;
      }
      form.reset();
      await muat();
    } finally {
      setMenyimpan(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Tenant"
        description="Setiap tenant adalah satu perusahaan klien, dengan dokumen, agent, karyawan, dan kredensial WhatsApp-nya sendiri. Halaman ini hanya bisa dibuka superuser."
      />

      <Card>
        <CardTitle hint="Slug masuk ke URL webhook dan tidak bisa diubah setelah dibuat - mengubahnya berarti mendaftar ulang di konsol gerbang WhatsApp.">
          Tenant baru
        </CardTitle>
        <form onSubmit={buat} className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Slug" htmlFor="slug" hint="huruf kecil, angka, tanda hubung">
              <Input id="slug" name="slug" placeholder="klien-nusantara" />
            </Field>
            <Field label="Nama tampilan" htmlFor="display_name">
              <Input id="display_name" name="display_name" placeholder="Klien Nusantara" />
            </Field>
            <Field
              label="Nama perusahaan (opsional)"
              htmlFor="company_name"
              hint="dipakai bot saat memperkenalkan diri"
            >
              <Input id="company_name" name="company_name" placeholder="PT Nusantara Abadi" />
            </Field>
          </div>
          <Problems items={formError} />
          <div>
            <Button type="submit" variant="primary" disabled={menyimpan}>
              {menyimpan ? "Membuat..." : "Buat tenant"}
            </Button>
          </div>
        </form>
      </Card>

      <Problems items={error} />

      <Table>
        <thead>
          <tr>
            <Th>Tenant</Th>
            <Th>Gerbang</Th>
            <Th>Kredensial</Th>
            <Th>Webhook</Th>
            <Th>Status</Th>
            <Th className="text-right">Aksi</Th>
          </tr>
        </thead>
        <Tbody>
          {(tenants === null || tenants.length === 0) && (
            <TableState colSpan={6} loading={tenants === null} empty="Belum ada tenant." />
          )}
          {tenants?.map((t) => {
            const terisi = RAHASIA.filter((r) => t.secrets_set[r.kolom]).length;
            return (
              <tr key={t.slug} className="transition-colors hover:bg-surface-hover">
                <Td>
                  <div className="flex flex-col">
                    <span className="font-medium text-fg">{t.display_name}</span>
                    <span className="text-xs text-fg-subtle">{t.slug}</span>
                  </div>
                </Td>
                <Td className="text-fg-muted">{t.whatsapp_provider}</Td>
                <Td>
                  {terisi === 0 ? (
                    <Badge tone="warning">belum ada</Badge>
                  ) : (
                    <span className="text-xs text-fg-muted">{terisi} terisi</span>
                  )}
                </Td>
                <Td>
                  <code className="rounded bg-bg-subtle px-1.5 py-0.5 text-xs text-fg-muted">
                    {t.webhook_path}
                  </code>
                </Td>
                <Td>
                  {t.is_active ? (
                    <Badge tone="success">aktif</Badge>
                  ) : (
                    <Badge tone="danger">nonaktif</Badge>
                  )}
                </Td>
                <Td>
                  <div className="flex justify-end">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setDibuka(dibuka === t.slug ? null : t.slug)}
                    >
                      {dibuka === t.slug ? "Tutup" : "Kredensial"}
                    </Button>
                  </div>
                </Td>
              </tr>
            );
          })}
        </Tbody>
      </Table>

      {dibuka && tenants && (
        <KredensialTenant
          tenant={tenants.find((t) => t.slug === dibuka)!}
          onSimpan={muat}
        />
      )}
    </>
  );
}

function KredensialTenant({
  tenant,
  onSimpan,
}: {
  tenant: Tenant;
  onSimpan: () => Promise<void>;
}) {
  const [masalah, setMasalah] = useState<string[]>([]);
  const [menyimpan, setMenyimpan] = useState(false);
  const [selesai, setSelesai] = useState(false);

  async function simpan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMasalah([]);
    setSelesai(false);

    const form = event.currentTarget;
    // HANYA kolom yang benar-benar diisi yang dikirim. Kolom kosong berarti
    // "jangan sentuh", bukan "kosongkan" - backend menolak string kosong
    // dengan 422 justru supaya kekeliruan di sini tidak lewat diam-diam.
    const body: Record<string, string> = {};
    for (const { kolom } of RAHASIA) {
      const v = (form.elements.namedItem(kolom) as HTMLInputElement).value.trim();
      if (v) body[kolom] = v;
    }
    const instance = (form.elements.namedItem("green_api_id_instance") as HTMLInputElement)
      .value.trim();
    if (instance) body.green_api_id_instance = instance;

    if (Object.keys(body).length === 0) {
      setMasalah(["Tidak ada yang diisi."]);
      return;
    }

    setMenyimpan(true);
    try {
      const res = await fetch(`/api/tenants/${tenant.slug}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        setMasalah(await masalahDari(res, "Gagal menyimpan"));
        return;
      }
      form.reset();
      setSelesai(true);
      await onSimpan();
    } finally {
      setMenyimpan(false);
    }
  }

  return (
    <Card>
      <CardTitle hint="Nilai yang sudah tersimpan tidak pernah ditampilkan lagi - yang terlihat hanya sudah terisi atau belum. Kosongkan kolom yang tidak ingin diubah.">
        Kredensial {tenant.display_name}
      </CardTitle>

      <form onSubmit={simpan} className="flex flex-col gap-4">
        <Field label="ID instance Green API" htmlFor="green_api_id_instance">
          <Input
            id="green_api_id_instance"
            name="green_api_id_instance"
            defaultValue=""
            placeholder={tenant.green_api_id_instance ?? "belum diisi"}
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          {RAHASIA.map(({ kolom, label }) => (
            <Field
              key={kolom}
              label={label}
              htmlFor={kolom}
              hint={tenant.secrets_set[kolom] ? "sudah terisi" : "belum diisi"}
            >
              <Input
                id={kolom}
                name={kolom}
                type="password"
                autoComplete="off"
                placeholder={tenant.secrets_set[kolom] ? "••••••••" : "kosong"}
              />
            </Field>
          ))}
        </div>

        <Problems items={masalah} />

        <div className="flex items-center gap-3">
          <Button type="submit" variant="primary" disabled={menyimpan}>
            {menyimpan ? "Menyimpan..." : "Simpan kredensial"}
          </Button>
          {selesai && <span className="text-xs text-success-fg">tersimpan</span>}
        </div>
      </form>

      <Alert tone="neutral" title="Perubahan kredensial berlaku dalam waktu satu menit.">
        Worker menyimpan salinan setelan tenant selama 60 detik, jadi pesan yang
        sedang diproses saat ini mungkin masih memakai yang lama.
      </Alert>
    </Card>
  );
}
