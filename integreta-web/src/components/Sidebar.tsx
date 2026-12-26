import Link from "next/link";

const links = [
  { href: "/agents", label: "Agent" },
  { href: "/broadcast", label: "Broadcast" },
  { href: "/documents", label: "Dokumen" },
  { href: "/employees", label: "Karyawan" },
  { href: "/conversations", label: "Log Percakapan" },
  { href: "/sessions", label: "Sesi Aktif" },
  { href: "/chat", label: "Uji Chat" },
];

export function Sidebar() {
  return (
    <aside className="flex h-screen w-56 shrink-0 flex-col border-r border-slate-200 bg-white">
      <div className="px-5 py-5">
        <span className="text-lg font-semibold text-slate-900">Integreta</span>
        <p className="text-xs text-slate-500">Dashboard Admin</p>
      </div>
      <nav className="flex flex-1 flex-col gap-1 px-3">
        {links.map((link) => (
          <Link
            key={link.href}
            href={link.href}
            className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
          >
            {link.label}
          </Link>
        ))}
      </nav>
    </aside>
  );
}
