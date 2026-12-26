"use client";

import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Badge, cx } from "@/components/ui";
import { outlets } from "./convert";
import type { StepNode as StepNodeType } from "./convert";
import { stepKind } from "./types";

const KIND_LABEL: Record<string, string> = {
  message: "kirim saja",
  keyword: "tunggu kata kunci",
  choice: "tunggu pilihan",
  free_text: "tunggu jawaban bebas",
};

const KIND_TONE: Record<string, "neutral" | "primary" | "success" | "warning"> = {
  message: "neutral",
  keyword: "primary",
  choice: "success",
  free_text: "warning",
};

/** Ringkasan isi pesan, untuk dibaca sekilas di kanvas. */
function summarise(node: StepNodeType["data"]["step"]): string {
  const first = node.send[0];
  if (!first) return "(belum ada pesan)";
  if (first.type === "text") return first.text || "(kosong)";
  if (first.type === "generated") return "jawaban ditulis LLM";
  return first.caption || first.url;
}

export function StepNode({ data, selected }: NodeProps<StepNodeType>) {
  const { step, isStart } = data;
  const kind = stepKind(step);
  const exits = outlets(step);
  const deadEnd = !step.next && Object.keys(step.branch ?? {}).length === 0;

  return (
    <div
      className={cx(
        "w-64 rounded-xl border bg-surface shadow-sm transition-shadow",
        selected ? "border-primary shadow-md ring-2 ring-primary/30" : "border-border",
      )}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2.5 !w-2.5 !border-2 !border-surface !bg-fg-subtle"
      />

      <div className="flex items-center gap-2 border-b border-border px-3 py-2">
        {isStart && <Badge tone="primary">mulai</Badge>}
        <p className="flex-1 truncate font-mono text-xs font-medium text-fg">{step.id}</p>
      </div>

      <div className="px-3 py-2.5">
        <p className="line-clamp-3 text-xs leading-relaxed text-fg-muted">{summarise(step)}</p>
        {step.send.length > 1 && (
          <p className="mt-1.5 text-[0.6875rem] text-fg-subtle">
            +{step.send.length - 1} pesan lagi
          </p>
        )}
      </div>

      <div className="flex items-center gap-1.5 border-t border-border px-3 py-2">
        <Badge tone={KIND_TONE[kind]}>{KIND_LABEL[kind]}</Badge>
        {/* Jalan buntu di tengah alur adalah cara paling umum peserta
            tersangkut, jadi ditandai di kanvas, bukan ditunggu sampai terbit. */}
        {deadEnd && step.expect && <Badge tone="danger">buntu</Badge>}
      </div>

      {/* Satu titik keluar per jawaban, diberi label, supaya jelas garis mana
          milik jawaban mana tanpa harus membuka inspektur. */}
      <div className="pb-1.5">
        {exits.map((exit) => (
          <div key={exit.handle} className="relative flex h-5 items-center justify-end pr-5">
            <span className="max-w-[9rem] truncate text-[0.6875rem] text-fg-subtle">
              {exit.label}
            </span>
            <Handle
              id={exit.handle}
              type="source"
              position={Position.Right}
              className="!h-2.5 !w-2.5 !border-2 !border-surface !bg-primary"
            />
          </div>
        ))}
      </div>
    </div>
  );
}
