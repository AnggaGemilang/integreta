/**
 * Komponen dasar dashboard.
 *
 * Sebelumnya tiap halaman menyalin kelas yang sama - "rounded-lg border
 * border-slate-200 bg-white p-4" muncul di delapan berkas - jadi satu
 * perubahan tampilan berarti delapan suntingan, dan satu di antaranya pasti
 * terlewat. Yang lebih penting: warna tetap seperti `bg-white` tidak punya
 * padanan di mode gelap, jadi tema tidak akan pernah utuh selama kelasnya
 * ditulis ulang di tiap tempat.
 *
 * Semuanya memakai token semantik dari globals.css, jadi mode gelap mengikuti
 * tanpa satu pun varian `dark:` di sini.
 */

import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";

export function cx(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(" ");
}

/* -------------------------------------------------------------- halaman */

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{title}</h1>
        {description && (
          <p className="mt-1.5 text-sm leading-relaxed text-fg-muted">{description}</p>
        )}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({
  children,
  className,
  padded = true,
}: {
  children: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <section
      className={cx(
        "rounded-xl border border-border bg-surface shadow-sm",
        padded && "p-5",
        className,
      )}
    >
      {children}
    </section>
  );
}

export function CardTitle({ children, hint }: { children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="mb-4">
      <h2 className="text-sm font-semibold text-fg">{children}</h2>
      {hint && <p className="mt-1 text-xs leading-relaxed text-fg-muted">{hint}</p>}
    </div>
  );
}

/* -------------------------------------------------------------- tombol */

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

const BUTTON: Record<ButtonVariant, string> = {
  primary: "bg-primary text-primary-fg hover:bg-primary-hover shadow-sm",
  secondary: "border border-border bg-surface text-fg hover:bg-surface-hover",
  ghost: "text-fg-muted hover:bg-surface-hover hover:text-fg",
  danger: "border border-border bg-surface text-danger-fg hover:bg-danger-subtle",
};

export function Button({
  variant = "secondary",
  size = "md",
  className,
  ...props
}: ComponentProps<"button"> & { variant?: ButtonVariant; size?: "sm" | "md" }) {
  return (
    <button
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors",
        "disabled:pointer-events-none disabled:opacity-45",
        size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm",
        BUTTON[variant],
        className,
      )}
      {...props}
    />
  );
}

export function LinkButton({
  variant = "secondary",
  size = "md",
  className,
  ...props
}: ComponentProps<typeof Link> & { variant?: ButtonVariant; size?: "sm" | "md" }) {
  return (
    <Link
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors",
        size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm",
        BUTTON[variant],
        className,
      )}
      {...props}
    />
  );
}

/* -------------------------------------------------------------- isian */

export function Field({
  label,
  hint,
  htmlFor,
  children,
  className,
}: {
  label: string;
  hint?: ReactNode;
  htmlFor?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cx("flex flex-col gap-1.5", className)}>
      <label htmlFor={htmlFor} className="text-xs font-medium text-fg-muted">
        {label}
      </label>
      {children}
      {hint && <p className="text-xs leading-relaxed text-fg-subtle">{hint}</p>}
    </div>
  );
}

const CONTROL =
  "rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-fg-subtle " +
  "transition-colors hover:border-border-strong focus:border-primary focus:outline-none " +
  "disabled:opacity-50";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cx(CONTROL, className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cx(CONTROL, "resize-y", className)} {...props} />;
}

export function Select({ className, ...props }: ComponentProps<"select">) {
  return <select className={cx(CONTROL, "cursor-pointer", className)} {...props} />;
}

/* -------------------------------------------------------------- penanda */

type Tone = "neutral" | "success" | "warning" | "danger" | "primary";

const BADGE: Record<Tone, string> = {
  neutral: "bg-bg-subtle text-fg-muted",
  success: "bg-success-subtle text-success-fg",
  warning: "bg-warning-subtle text-warning-fg",
  danger: "bg-danger-subtle text-danger-fg",
  primary: "bg-primary-subtle text-primary-subtle-fg",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium",
        BADGE[tone],
      )}
    >
      {children}
    </span>
  );
}

export function Dot({ tone = "neutral" }: { tone?: Tone }) {
  const color: Record<Tone, string> = {
    neutral: "bg-fg-subtle",
    success: "bg-success",
    warning: "bg-warning",
    danger: "bg-danger",
    primary: "bg-primary",
  };
  return <span className={cx("h-1.5 w-1.5 shrink-0 rounded-full", color[tone])} />;
}

/* -------------------------------------------------------------- pesan */

export function Alert({
  tone = "danger",
  title,
  children,
}: {
  tone?: Tone;
  title?: ReactNode;
  children?: ReactNode;
}) {
  const style: Record<Tone, string> = {
    neutral: "bg-bg-subtle text-fg-muted",
    success: "bg-success-subtle text-success-fg",
    warning: "bg-warning-subtle text-warning-fg",
    danger: "bg-danger-subtle text-danger-fg",
    primary: "bg-primary-subtle text-primary-subtle-fg",
  };
  return (
    <div className={cx("rounded-lg px-4 py-3 text-sm leading-relaxed", style[tone])}>
      {title && <p className="font-semibold">{title}</p>}
      {children}
    </div>
  );
}

/**
 * Daftar masalah, bukan hanya yang pertama.
 *
 * Validator di backend memang mengumpulkan semuanya sekaligus, karena yang di
 * ujung sana biasanya sedang menyunting konten, bukan membaca kode - dan
 * diperlihatkan satu kesalahan setiap kali sampai habis itu menyiksa.
 */
export function Problems({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="rounded-lg bg-danger-subtle px-4 py-3 text-sm text-danger-fg">
      {items.length > 1 && (
        <p className="mb-1.5 font-semibold">{items.length} hal perlu diperbaiki:</p>
      )}
      <ul className={cx("flex flex-col gap-1", items.length > 1 && "list-inside list-disc")}>
        {items.map((item) => (
          <li key={item} className="leading-relaxed">
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

/* -------------------------------------------------------------- tabel */

export function Table({ children }: { children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-surface shadow-sm">
      <table className="w-full text-left text-sm">{children}</table>
    </div>
  );
}

export function Th({ children, className }: { children?: ReactNode; className?: string }) {
  return (
    <th
      className={cx(
        "border-b border-border bg-bg-subtle px-4 py-2.5 text-xs font-medium uppercase tracking-wide text-fg-subtle",
        className,
      )}
    >
      {children}
    </th>
  );
}

export function Td({ children, className }: { children?: ReactNode; className?: string }) {
  return <td className={cx("px-4 py-3 align-middle text-fg", className)}>{children}</td>;
}

export function Tbody({ children }: { children: ReactNode }) {
  return <tbody className="divide-y divide-border">{children}</tbody>;
}

/**
 * Baris status untuk tabel.
 *
 * `rows === null` berarti sedang memuat dan `[]` berarti memang kosong -
 * dibedakan karena "belum ada data" dan "datanya tidak sampai" terlihat sama
 * kalau keduanya ditampilkan sebagai tabel kosong.
 */
export function TableState({
  colSpan,
  loading,
  empty,
}: {
  colSpan: number;
  loading: boolean;
  empty: string;
}) {
  return (
    <tr>
      <td colSpan={colSpan} className="px-4 py-12 text-center">
        {loading ? (
          <span className="inline-flex items-center gap-2 text-sm text-fg-subtle">
            <Spinner /> Memuat...
          </span>
        ) : (
          <span className="text-sm text-fg-subtle">{empty}</span>
        )}
      </td>
    </tr>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={cx("h-4 w-4 animate-spin text-current", className)}
      aria-hidden
    >
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2.5" fill="none" opacity="0.2" />
      <path
        d="M21 12a9 9 0 0 0-9-9"
        stroke="currentColor"
        strokeWidth="2.5"
        fill="none"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Mono({ children }: { children: ReactNode }) {
  return <span className="font-mono text-[0.8125rem] text-fg-muted">{children}</span>;
}
