"use client";

/**
 * Menyunting satu step.
 *
 * Mengubah apa yang DITUNGGU satu step juga mengubah jalan keluarnya - pilihan
 * A/B punya satu cabang per pilihan, menunggu kata kunci punya satu, hanya
 * mengirim pesan punya `next`. Jadi mengganti jenisnya di sini ikut merapikan
 * cabangnya, alih-alih meninggalkan tujuan menggantung yang baru ditolak saat
 * terbit.
 */

import { Badge, Button, Field, Input, Select, cx } from "@/components/ui";
import { RichTextEditor } from "./RichText";
import { FALLBACK, type ExpectKind, type Message, type Step } from "./types";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 border-t border-border px-4 py-4 first:border-t-0">
      <p className="text-xs font-semibold uppercase tracking-wider text-fg-subtle">{title}</p>
      {children}
    </div>
  );
}

function MessageEditor({
  message,
  onChange,
  onRemove,
  removable,
}: {
  message: Message;
  onChange: (next: Message) => void;
  onRemove: () => void;
  removable: boolean;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-border bg-bg-subtle p-3">
      <div className="flex items-center gap-2">
        <Select
          value={message.type}
          onChange={(e) => {
            const type = e.target.value as Message["type"];
            if (type === "text") onChange({ type: "text", text: "" });
            else if (type === "generated")
              onChange({ type: "generated", prompt: "{{jawaban}}", fallback: "" });
            else onChange({ type, url: "", caption: "" });
          }}
          className="py-1 text-xs"
        >
          <option value="text">Teks</option>
          <option value="image">Gambar</option>
          <option value="video">Video</option>
          <option value="generated">Ditulis LLM</option>
        </Select>
        <span className="flex-1" />
        {removable && (
          <Button size="sm" variant="ghost" onClick={onRemove}>
            Hapus
          </Button>
        )}
      </div>

      {message.type === "text" && (
        <RichTextEditor
          value={message.text}
          onChange={(text) => onChange({ type: "text", text })}
          placeholder="Pesan yang dikirim ke peserta..."
        />
      )}

      {(message.type === "image" || message.type === "video") && (
        <div className="flex flex-col gap-2">
          <Field label="URL berkas">
            <Input
              value={message.url}
              onChange={(e) => onChange({ ...message, url: e.target.value })}
              placeholder="https://..."
            />
          </Field>
          <Field label="Keterangan (opsional)">
            <Input
              value={message.caption ?? ""}
              onChange={(e) => onChange({ ...message, caption: e.target.value })}
            />
          </Field>
        </div>
      )}

      {message.type === "generated" && (
        <div className="flex flex-col gap-2">
          <Field
            label="Rubrik penilaian"
            hint="Wajib memuat {{jawaban}} - di situlah jawaban peserta disisipkan. Teks ini TIDAK pernah dikirim ke peserta; yang dikirim adalah tulisan modelnya."
          >
            <RichTextEditor
              value={message.prompt}
              onChange={(prompt) => onChange({ ...message, prompt })}
              preview={false}
              rows={6}
            />
          </Field>
          <Field label="Cadangan kalau model gagal">
            <Input
              value={message.fallback}
              onChange={(e) => onChange({ ...message, fallback: e.target.value })}
              placeholder="Terima kasih atas jawabannya."
            />
          </Field>
        </div>
      )}
    </div>
  );
}

export function Inspector({
  step,
  isStart,
  allIds,
  onChange,
  onRename,
  onDelete,
  onMakeStart,
}: {
  step: Step;
  isStart: boolean;
  allIds: string[];
  onChange: (next: Step) => void;
  onRename: (nextId: string) => void;
  onDelete: () => void;
  onMakeStart: () => void;
}) {
  const kind: ExpectKind | "message" = step.expect ? step.expect.kind : "message";

  function setKind(next: ExpectKind | "message") {
    if (next === "message") {
      onChange({ ...step, expect: null, branch: undefined, next: step.next ?? null });
      return;
    }
    const base =
      next === "choice"
        ? { kind: next as ExpectKind, options: ["A", "B"] }
        : next === "keyword"
          ? { kind: next as ExpectKind, keyword: "LANJUT" }
          : {
              kind: next as ExpectKind,
              classify: {
                context: "",
                classes: { relevan: "Jawaban yang benar-benar menanggapi situasinya", lainnya: "Di luar topik" },
                default: "lainnya",
              },
            };
    // Menunggu satu kata kunci biasanya berarti "jawab lalu lanjut", jadi
    // bentuknya satu tujuan. Pilihan dan jawaban bebas punya beberapa
    // kemungkinan, jadi bercabang. Cabang lama dibuang: tujuannya berkunci
    // pada jawaban yang sudah tidak ditunggu lagi, dan membiarkannya
    // menghasilkan alur yang ditolak saat terbit.
    if (next === "keyword") {
      onChange({ ...step, expect: base, branch: undefined, next: step.next ?? null });
      return;
    }
    onChange({ ...step, expect: base, branch: { [FALLBACK]: "" }, next: null });
  }

  return (
    <div className="flex h-full flex-col overflow-y-auto">
      <Section title="Langkah">
        <Field label="ID" hint="Dipakai sebagai penanda cabang. Mengubahnya ikut memperbarui semua yang menunjuk ke sini.">
          <Input
            value={step.id}
            onChange={(e) => onRename(e.target.value)}
            className="font-mono"
          />
        </Field>
        <div className="flex items-center gap-2">
          {isStart ? (
            <Badge tone="primary">langkah pertama</Badge>
          ) : (
            <Button size="sm" variant="secondary" onClick={onMakeStart}>
              Jadikan langkah pertama
            </Button>
          )}
          <span className="flex-1" />
          <Button size="sm" variant="danger" onClick={onDelete} disabled={isStart}>
            Hapus langkah
          </Button>
        </div>
      </Section>

      <Section title="Pesan yang dikirim">
        {step.send.map((message, index) => (
          <MessageEditor
            key={index}
            message={message}
            removable={step.send.length > 1}
            onChange={(next) =>
              onChange({ ...step, send: step.send.map((m, i) => (i === index ? next : m)) })
            }
            onRemove={() =>
              onChange({ ...step, send: step.send.filter((_, i) => i !== index) })
            }
          />
        ))}
        <Button
          size="sm"
          variant="secondary"
          onClick={() => onChange({ ...step, send: [...step.send, { type: "text", text: "" }] })}
        >
          Tambah pesan
        </Button>
      </Section>

      <Section title="Menunggu jawaban">
        <Field label="Jenis">
          <Select value={kind} onChange={(e) => setKind(e.target.value as ExpectKind | "message")}>
            <option value="message">Tidak menunggu, langsung lanjut</option>
            <option value="keyword">Satu kata kunci persis</option>
            <option value="choice">Pilihan (A / B / ...)</option>
            <option value="free_text">Jawaban bebas, dinilai LLM</option>
          </Select>
        </Field>

        {step.expect?.kind === "keyword" && (
          <Field label="Kata kunci" hint="Dicocokkan utuh, tidak peka huruf besar-kecil.">
            <Input
              value={step.expect.keyword ?? ""}
              onChange={(e) =>
                onChange({ ...step, expect: { ...step.expect!, keyword: e.target.value } })
              }
              className="font-mono"
            />
          </Field>
        )}

        {step.expect?.kind === "choice" && (
          <Field
            label="Pilihan"
            hint="Dipisah koma. Tiap pilihan mendapat satu jalan keluar sendiri di kanvas."
          >
            <Input
              value={(step.expect.options ?? []).join(", ")}
              onChange={(e) =>
                onChange({
                  ...step,
                  expect: {
                    ...step.expect!,
                    options: e.target.value.split(",").map((o) => o.trim()).filter(Boolean),
                  },
                })
              }
              className="font-mono"
            />
          </Field>
        )}

        {step.expect?.kind === "free_text" && (
          <div className="flex flex-col gap-3">
            <Field label="Ringkasan situasi" hint="Diberikan ke penilai sebagai konteks.">
              <Input
                value={step.expect.classify?.context ?? ""}
                onChange={(e) =>
                  onChange({
                    ...step,
                    expect: {
                      ...step.expect!,
                      classify: { ...step.expect!.classify!, context: e.target.value },
                    },
                  })
                }
              />
            </Field>
            <Field
              label="Kelas jawaban"
              hint="Satu baris per kelas: nama = penjelasan untuk penilai. Tiap kelas jadi satu jalan keluar."
            >
              <textarea
                rows={4}
                className={cx(
                  "rounded-lg border border-border bg-surface px-3 py-2 font-mono text-xs text-fg",
                  "focus:border-primary focus:outline-none",
                )}
                value={Object.entries(step.expect.classify?.classes ?? {})
                  .map(([k, v]) => `${k} = ${v}`)
                  .join("\n")}
                onChange={(e) => {
                  const classes: Record<string, string> = {};
                  for (const line of e.target.value.split("\n")) {
                    const [name, ...rest] = line.split("=");
                    if (name?.trim()) classes[name.trim()] = rest.join("=").trim();
                  }
                  const fallbackClass =
                    step.expect!.classify!.default in classes
                      ? step.expect!.classify!.default
                      : (Object.keys(classes)[0] ?? "");
                  onChange({
                    ...step,
                    expect: {
                      ...step.expect!,
                      classify: { ...step.expect!.classify!, classes, default: fallbackClass },
                    },
                  });
                }}
              />
            </Field>
            <Field label="Kelas cadangan" hint="Dipakai kalau penilaian gagal - peserta tidak boleh tersangkut karena LLM bermasalah.">
              <Select
                value={step.expect.classify?.default ?? ""}
                onChange={(e) =>
                  onChange({
                    ...step,
                    expect: {
                      ...step.expect!,
                      classify: { ...step.expect!.classify!, default: e.target.value },
                    },
                  })
                }
              >
                {Object.keys(step.expect.classify?.classes ?? {}).map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        )}

        {step.expect && (
          <>
            <Field label="Simpan jawaban sebagai (opsional)" hint="Muncul di laporan.">
              <Input
                value={step.expect.store_as ?? ""}
                onChange={(e) =>
                  onChange({ ...step, expect: { ...step.expect!, store_as: e.target.value || null } })
                }
                className="font-mono"
              />
            </Field>
            <Field label="Pesan saat jawaban tidak terbaca">
              <Input
                value={step.expect.retry_message ?? ""}
                onChange={(e) =>
                  onChange({
                    ...step,
                    expect: { ...step.expect!, retry_message: e.target.value || null },
                  })
                }
                placeholder="Maaf, jawabannya belum terbaca. Ketik *LANJUT* ya."
              />
            </Field>
          </>
        )}
      </Section>

      <Section title="Tujuan">
        <p className="text-xs leading-relaxed text-fg-muted">
          Tarik garis dari titik di sisi kanan node ke langkah tujuannya. Daftar di
          bawah menunjukkan apa yang sudah tersambung.
        </p>
        <ul className="flex flex-col gap-1.5 text-xs">
          {step.next && (
            <li className="flex items-center justify-between gap-2 rounded-md bg-bg-subtle px-2.5 py-1.5">
              <span className="text-fg-muted">lanjut</span>
              <span className="font-mono text-fg">{step.next}</span>
            </li>
          )}
          {Object.entries(step.branch ?? {}).map(([answer, target]) => (
            <li
              key={answer}
              className="flex items-center justify-between gap-2 rounded-md bg-bg-subtle px-2.5 py-1.5"
            >
              <span className="font-mono text-fg-muted">
                {answer === FALLBACK ? "lainnya" : answer}
              </span>
              <span className={cx("font-mono", target ? "text-fg" : "text-danger-fg")}>
                {target || "belum tersambung"}
              </span>
            </li>
          ))}
          {!step.next && Object.keys(step.branch ?? {}).length === 0 && (
            <li className="rounded-md bg-bg-subtle px-2.5 py-1.5 text-fg-subtle">
              Tidak ada tujuan - alur berakhir di sini.
            </li>
          )}
        </ul>
        {allIds.length <= 1 && (
          <p className="text-xs text-fg-subtle">
            Tambah langkah lain dulu supaya ada yang bisa dituju.
          </p>
        )}
      </Section>
    </div>
  );
}
