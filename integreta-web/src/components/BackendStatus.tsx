"use client";

import { useEffect, useState } from "react";

type Status = "checking" | "online" | "offline";

export function BackendStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    let cancelled = false;

    async function check() {
      try {
        const res = await fetch("/api/health", { cache: "no-store" });
        if (!cancelled) setStatus(res.ok ? "online" : "offline");
      } catch {
        if (!cancelled) setStatus("offline");
      }
    }

    check();
    const interval = setInterval(check, 15000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  const config: Record<Status, { label: string; dot: string }> = {
    checking: { label: "Memeriksa...", dot: "bg-slate-300" },
    online: { label: "Backend online", dot: "bg-emerald-500" },
    offline: { label: "Backend tidak terjangkau", dot: "bg-red-500" },
  };

  const current = config[status];

  return (
    <div className="flex items-center gap-2 text-sm text-slate-600">
      <span className={`h-2 w-2 rounded-full ${current.dot}`} />
      {current.label}
    </div>
  );
}
