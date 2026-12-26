"use client";

import { useEffect, useState } from "react";
import { Dot, Spinner, cx } from "@/components/ui";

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

    void check();
    const interval = setInterval(() => void check(), 15000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  if (status === "checking") {
    return (
      <span className="flex items-center gap-2 text-sm text-fg-subtle">
        <Spinner className="h-3.5 w-3.5" />
        Memeriksa
      </span>
    );
  }

  return (
    <span
      className={cx(
        "flex items-center gap-2 rounded-lg px-2.5 py-1 text-sm",
        status === "online" ? "text-fg-muted" : "bg-danger-subtle text-danger-fg",
      )}
      title={
        status === "offline"
          ? "API tidak menjawab. Cek `docker compose ps` di integreta-app."
          : undefined
      }
    >
      <Dot tone={status === "online" ? "success" : "danger"} />
      {status === "online" ? "Backend online" : "Backend tidak terjangkau"}
    </span>
  );
}
