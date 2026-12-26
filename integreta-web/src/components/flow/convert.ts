/**
 * Alur <-> graf kanvas.
 *
 * Satu arah mengubah ScriptConfig jadi node dan edge React Flow; arah
 * sebaliknya mengubahnya kembali. Keduanya harus benar-benar bolak-balik:
 * membuka alur lalu langsung menerbitkannya tanpa menyentuh apa pun tidak
 * boleh mengubah satu bidang pun, kalau tidak editor ini diam-diam merusak
 * alur yang dibuat lewat JSON.
 */

import type { Edge, Node } from "@xyflow/react";
import { FALLBACK, type ScriptConfig, type Step, awaitedAnswers } from "./types";

export type StepNode = Node<{ step: Step; isStart: boolean }, "step">;

const COLUMN = 320;
const ROW = 190;

/**
 * Tata letak otomatis untuk alur yang belum punya posisi tersimpan.
 *
 * Berlapis menurut jarak dari `start`: tiap langkah diletakkan satu kolom di
 * kanan pendahulunya. Sederhana, tapi memberi bentuk kiri-ke-kanan yang
 * terbaca - jauh lebih baik daripada menumpuk semuanya di titik yang sama,
 * yang terlihat seperti satu node sampai orang menyeretnya.
 */
function autoLayout(steps: Step[], start: string): Record<string, { x: number; y: number }> {
  const byId = new Map(steps.map((s) => [s.id, s]));
  const depth = new Map<string, number>();
  const queue: string[] = [start];
  depth.set(start, 0);

  while (queue.length) {
    const id = queue.shift()!;
    const step = byId.get(id);
    if (!step) continue;
    const targets = [...Object.values(step.branch ?? {}), ...(step.next ? [step.next] : [])];
    for (const target of targets) {
      if (!byId.has(target) || depth.has(target)) continue;
      depth.set(target, (depth.get(id) ?? 0) + 1);
      queue.push(target);
    }
  }

  // Step yang tidak terjangkau tetap digambar - itu justru yang paling perlu
  // dilihat, karena validator akan menolaknya dan orang harus tahu yang mana.
  let orphanRow = 0;
  const perColumn = new Map<number, number>();
  const out: Record<string, { x: number; y: number }> = {};

  for (const step of steps) {
    const column = depth.get(step.id);
    if (column === undefined) {
      out[step.id] = { x: -COLUMN, y: orphanRow++ * ROW };
      continue;
    }
    const row = perColumn.get(column) ?? 0;
    perColumn.set(column, row + 1);
    out[step.id] = { x: column * COLUMN, y: row * ROW };
  }
  return out;
}

export function toGraph(config: ScriptConfig): { nodes: StepNode[]; edges: Edge[] } {
  const stored = config.layout ?? {};
  const computed = autoLayout(config.steps, config.start);

  const nodes: StepNode[] = config.steps.map((step) => ({
    id: step.id,
    type: "step",
    position: stored[step.id] ?? computed[step.id] ?? { x: 0, y: 0 },
    data: { step, isStart: step.id === config.start },
  }));

  const edges: Edge[] = [];
  const ids = new Set(config.steps.map((s) => s.id));

  for (const step of config.steps) {
    if (step.next) {
      edges.push(edge(step.id, step.next, null, ids.has(step.next)));
    }
    for (const [answer, target] of Object.entries(step.branch ?? {})) {
      edges.push(edge(step.id, target, answer, ids.has(target)));
    }
  }
  return { nodes, edges };
}

function edge(source: string, target: string, answer: string | null, exists: boolean): Edge {
  const fallback = answer === FALLBACK;
  return {
    id: `${source}:${answer ?? "next"}`,
    source,
    target,
    // sourceHandle mengikat edge ke titik keluar jawaban tertentu, jadi
    // menyeret ulang satu cabang tidak diam-diam memindahkan cabang lain.
    sourceHandle: answer ?? "next",
    label: answer === null ? undefined : fallback ? "lainnya" : answer,
    animated: !exists,
    style: {
      stroke: exists ? undefined : "var(--danger)",
      strokeDasharray: fallback || !exists ? "5 4" : undefined,
    },
    labelStyle: { fill: "var(--fg-muted)", fontSize: 11 },
    labelBgStyle: { fill: "var(--surface)" },
    labelBgPadding: [4, 2] as [number, number],
    labelBgBorderRadius: 4,
  };
}

/**
 * Kembali ke ScriptConfig.
 *
 * Posisi diambil dari node, bukan dari config lama, supaya apa yang terlihat
 * di kanvas itulah yang tersimpan.
 */
export function toConfig(nodes: StepNode[], start: string): ScriptConfig {
  const layout: Record<string, { x: number; y: number }> = {};
  for (const node of nodes) {
    layout[node.id] = {
      x: Math.round(node.position.x),
      y: Math.round(node.position.y),
    };
  }
  return {
    kind: "script",
    start,
    steps: nodes.map((n) => n.data.step),
    layout,
  };
}

/**
 * Pasang satu sambungan dari kanvas ke dalam step.
 *
 * `handle` menentukan artinya: "next" berarti lanjut tanpa syarat, selain itu
 * adalah jawaban yang membawa ke sana. Step hanya boleh punya salah satu -
 * backend menolak `branch` dan `next` sekaligus - jadi memasang yang satu
 * membuang yang lain alih-alih menghasilkan alur yang ditolak saat terbit.
 */
export function connect(step: Step, handle: string, target: string): Step {
  if (handle === "next") {
    return { ...step, next: target, branch: undefined };
  }
  return {
    ...step,
    next: null,
    branch: { ...(step.branch ?? {}), [handle]: target },
  };
}

export function disconnect(step: Step, handle: string): Step {
  if (handle === "next") return { ...step, next: null };
  const branch = { ...(step.branch ?? {}) };
  delete branch[handle];
  return { ...step, branch };
}

/**
 * Titik keluar yang harus digambar pada satu step.
 *
 * Step yang menunggu jawaban punya satu titik per jawaban ditambah "lainnya";
 * yang hanya mengirim pesan punya satu titik "next". Yang terakhir itulah yang
 * membuat jalan buntu terlihat: tidak ada tujuan berarti tidak ada garis
 * keluar, dan itu kelihatan di kanvas.
 */
export function outlets(step: Step): { handle: string; label: string }[] {
  // Satu langkah boleh menunggu jawaban LALU lanjut ke satu tujuan - itulah
  // bentuk "ketik LANJUT untuk meneruskan", dan lesson 1 memakainya di hampir
  // tiap langkah. Jadi yang menentukan bentuk jalan keluarnya adalah ada atau
  // tidaknya cabang, bukan ada atau tidaknya `expect`.
  const branching = Object.keys(step.branch ?? {}).length > 0;
  if (!branching) {
    return [{ handle: "next", label: step.expect ? "setelah dijawab" : "lanjut" }];
  }
  return [
    ...awaitedAnswers(step).map((answer) => ({ handle: answer, label: answer })),
    { handle: FALLBACK, label: "lainnya" },
  ];
}
