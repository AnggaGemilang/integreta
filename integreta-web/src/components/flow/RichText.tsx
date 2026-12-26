"use client";

/**
 * Menulis teks berformat WhatsApp, dengan pratinjau.
 *
 * Yang diketik di sini dikirim MENTAH ke WhatsApp, jadi aturannya aturan
 * WhatsApp, bukan Markdown: tebal itu satu bintang (*begini*), bukan dua.
 * Perbedaan itu halus dan mahal - `**begini**` sampai ke peserta sebagai
 * bintang yang kelihatan, dan validator backend menolaknya saat terbit. Tombol
 * di bawah menyisipkan penanda yang benar, jadi tidak perlu dihafal.
 */

import { useRef, useState } from "react";
import { Textarea, cx } from "@/components/ui";

const MARKS = [
  { label: "B", title: "Tebal", mark: "*", className: "font-bold" },
  { label: "I", title: "Miring", mark: "_", className: "italic" },
  { label: "S", title: "Coret", mark: "~", className: "line-through" },
  { label: "M", title: "Monospace", mark: "```", className: "font-mono" },
];

/** Ubah penanda WhatsApp jadi HTML untuk pratinjau. */
export function renderWhatsApp(text: string): string {
  const escaped = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  return escaped
    .replace(/```([\s\S]+?)```/g, '<code class="rounded bg-black/10 px-1">$1</code>')
    .replace(/(^|\s)\*([^*\n]+)\*/g, "$1<strong>$2</strong>")
    .replace(/(^|\s)_([^_\n]+)_/g, "$1<em>$2</em>")
    .replace(/(^|\s)~([^~\n]+)~/g, "$1<del>$2</del>")
    .replace(/\n/g, "<br/>");
}

/** Masalah format yang akan ditolak backend saat terbit. Ditampilkan di sini
 *  supaya ketahuan saat mengetik, bukan setelah menekan Terbitkan. */
export function formatWarnings(text: string): string[] {
  const out: string[] = [];
  if (text.includes("**")) {
    out.push("Dua bintang (**) jadi bintang biasa di WhatsApp - pakai satu: *tebal*");
  }
  if (/[—–]/.test(text)) {
    out.push("Tanda pisah panjang (— atau –) tidak dipakai - ganti tanda hubung biasa");
  }
  return out;
}

export function WhatsAppPreview({ text, className }: { text: string; className?: string }) {
  if (!text.trim()) {
    return (
      <p className={cx("text-xs italic text-fg-subtle", className)}>
        Pratinjau muncul di sini begitu ada teksnya.
      </p>
    );
  }
  return (
    <div
      className={cx(
        "max-w-[22rem] rounded-xl rounded-tl-sm bg-success-subtle px-3 py-2 text-sm leading-relaxed text-fg",
        className,
      )}
      // Isinya sudah di-escape di renderWhatsApp sebelum penanda diubah jadi
      // tag, jadi teks admin tidak bisa menyuntikkan HTML ke dashboard.
      dangerouslySetInnerHTML={{ __html: renderWhatsApp(text) }}
    />
  );
}

export function RichTextEditor({
  value,
  onChange,
  rows = 4,
  placeholder,
  preview = true,
}: {
  value: string;
  onChange: (next: string) => void;
  rows?: number;
  placeholder?: string;
  preview?: boolean;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [showPreview, setShowPreview] = useState(preview);

  function wrap(mark: string) {
    const el = ref.current;
    if (!el) return;
    const { selectionStart: from, selectionEnd: to } = el;
    const selected = value.slice(from, to) || "teks";
    const next = `${value.slice(0, from)}${mark}${selected}${mark}${value.slice(to)}`;
    onChange(next);
    // Kembalikan kursor ke dalam penandanya, supaya bisa langsung mengetik.
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(from + mark.length, from + mark.length + selected.length);
    });
  }

  function bullet() {
    const el = ref.current;
    if (!el) return;
    const from = value.lastIndexOf("\n", Math.max(0, el.selectionStart - 1)) + 1;
    onChange(`${value.slice(0, from)}- ${value.slice(from)}`);
    requestAnimationFrame(() => el.focus());
  }

  const warnings = formatWarnings(value);

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1">
        {MARKS.map((m) => (
          <button
            key={m.mark}
            type="button"
            title={`${m.title} (${m.mark}teks${m.mark})`}
            onClick={() => wrap(m.mark)}
            className={cx(
              "h-7 w-7 rounded-md text-xs text-fg-muted transition-colors hover:bg-surface-hover hover:text-fg",
              m.className,
            )}
          >
            {m.label}
          </button>
        ))}
        <button
          type="button"
          title="Daftar berpoin"
          onClick={bullet}
          className="h-7 rounded-md px-2 text-xs text-fg-muted transition-colors hover:bg-surface-hover hover:text-fg"
        >
          &bull; daftar
        </button>
        <span className="flex-1" />
        <button
          type="button"
          onClick={() => setShowPreview((v) => !v)}
          className="h-7 rounded-md px-2 text-xs text-fg-muted transition-colors hover:bg-surface-hover hover:text-fg"
        >
          {showPreview ? "Sembunyikan pratinjau" : "Pratinjau"}
        </button>
      </div>

      <Textarea
        ref={ref}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        rows={rows}
        placeholder={placeholder}
        className="text-sm"
      />

      {warnings.length > 0 && (
        <ul className="flex flex-col gap-0.5 text-xs text-warning-fg">
          {warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}

      {showPreview && (
        <div className="rounded-lg border border-border bg-bg-subtle p-3">
          <p className="mb-2 text-[0.6875rem] font-medium uppercase tracking-wider text-fg-subtle">
            Tampil di WhatsApp
          </p>
          <WhatsAppPreview text={value} />
        </div>
      )}
    </div>
  );
}
