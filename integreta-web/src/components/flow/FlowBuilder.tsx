"use client";

/**
 * Kanvas penyusun alur.
 *
 * Node adalah langkah, garis adalah tujuan. Yang disimpan tetap ScriptConfig
 * yang sama persis dengan yang dulu diketik sebagai JSON - kanvas ini cara
 * lain menyuntingnya, bukan bentuk data yang lain. Itu sebabnya tombol
 * "Lihat JSON" tetap ada: kalau suatu saat ada bentuk alur yang belum
 * didukung kanvas, jalan keluarnya tidak hilang.
 */

import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  addEdge,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, cx } from "@/components/ui";
import { Inspector } from "./Inspector";
import { StepNode } from "./StepNode";
import { connect, disconnect, toConfig, toGraph, type StepNode as StepNodeT } from "./convert";
import { FALLBACK, emptyStep, type ScriptConfig, type Step } from "./types";
import { useColorMode } from "./useColorMode";

const nodeTypes = { step: StepNode };

function uniqueId(existing: Set<string>): string {
  let n = existing.size + 1;
  while (existing.has(`LANGKAH_${n}`)) n += 1;
  return `LANGKAH_${n}`;
}

export function FlowBuilder({
  config,
  onChange,
}: {
  config: ScriptConfig;
  onChange: (next: ScriptConfig) => void;
}) {
  const initial = useMemo(() => toGraph(config), [config]);
  const [nodes, setNodes, onNodesChange] = useNodesState<StepNodeT>(initial.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(initial.edges);
  const [start, setStart] = useState(config.start);
  const [selected, setSelected] = useState<string | null>(config.start);
  const colorMode = useColorMode();

  // Satu arah saja: kanvas -> induk. Menyinkronkan balik dari prop akan
  // menimpa posisi node tepat saat seseorang sedang menyeretnya.
  // Ref-nya diperbarui di dalam effect, bukan saat render. Menulis
  // emit.current langsung di badan komponen adalah efek samping saat render,
  // dan React boleh menjalankan render dua kali atau membuangnya sama sekali -
  // jadi yang terbaca nanti belum tentu callback yang terakhir.
  const emit = useRef(onChange);
  useEffect(() => {
    emit.current = onChange;
  });
  useEffect(() => {
    emit.current(toConfig(nodes, start));
  }, [nodes, start]);

  const ids = useMemo(() => nodes.map((n) => n.id), [nodes]);
  const current = nodes.find((n) => n.id === selected) ?? null;

  const updateStep = useCallback(
    (id: string, next: Step) => {
      setNodes((all) =>
        all.map((n) => (n.id === id ? { ...n, data: { ...n.data, step: next } } : n)),
      );
      // Mengubah apa yang ditunggu satu langkah mengubah jalan keluarnya, jadi
      // garis yang jawabannya sudah tidak ada ikut dibuang - kalau tidak,
      // kanvas menampilkan cabang yang tidak lagi ada di datanya.
      setEdges((all) =>
        all.filter((e) => {
          if (e.source !== id) return true;
          const handle = e.sourceHandle ?? "next";
          if (handle === "next") return !next.expect;
          if (handle === FALLBACK) return Boolean(next.expect);
          return Object.prototype.hasOwnProperty.call(next.branch ?? {}, handle);
        }),
      );
    },
    [setEdges, setNodes],
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      const handle = connection.sourceHandle ?? "next";
      setNodes((all) =>
        all.map((n) =>
          n.id === connection.source
            ? { ...n, data: { ...n.data, step: connect(n.data.step, handle, connection.target!) } }
            : n,
        ),
      );
      setEdges((all) => [
        // Satu titik keluar hanya boleh menuju satu tempat; yang lama diganti
        // alih-alih menumpuk dua garis yang artinya bertentangan.
        ...all.filter((e) => !(e.source === connection.source && (e.sourceHandle ?? "next") === handle)),
        ...addEdge({ ...connection, id: `${connection.source}:${handle}` }, []),
      ]);
    },
    [setEdges, setNodes],
  );

  const onEdgesDelete = useCallback(
    (removed: Edge[]) => {
      setNodes((all) =>
        all.map((n) => {
          const gone = removed.filter((e) => e.source === n.id);
          if (!gone.length) return n;
          let step = n.data.step;
          for (const e of gone) step = disconnect(step, e.sourceHandle ?? "next");
          return { ...n, data: { ...n.data, step } };
        }),
      );
    },
    [setNodes],
  );

  function addStep() {
    const id = uniqueId(new Set(ids));
    const last = nodes[nodes.length - 1];
    setNodes((all) => [
      ...all,
      {
        id,
        type: "step",
        position: { x: (last?.position.x ?? 0) + 320, y: last?.position.y ?? 0 },
        data: { step: emptyStep(id), isStart: false },
      },
    ]);
    setSelected(id);
  }

  function renameStep(from: string, to: string) {
    const clean = to.toUpperCase().replace(/[^A-Z0-9_]/g, "_");
    if (!clean || (clean !== from && ids.includes(clean))) return;
    setNodes((all) =>
      all.map((n) => {
        const step = n.data.step;
        const renamed: Step = {
          ...step,
          id: n.id === from ? clean : step.id,
          next: step.next === from ? clean : step.next,
          branch: step.branch
            ? Object.fromEntries(
                Object.entries(step.branch).map(([k, v]) => [k, v === from ? clean : v]),
              )
            : undefined,
        };
        return { ...n, id: n.id === from ? clean : n.id, data: { ...n.data, step: renamed } };
      }),
    );
    setEdges((all) =>
      all.map((e) => ({
        ...e,
        id: e.id.replace(new RegExp(`^${from}:`), `${clean}:`),
        source: e.source === from ? clean : e.source,
        target: e.target === from ? clean : e.target,
      })),
    );
    if (start === from) setStart(clean);
    setSelected(clean);
  }

  function deleteStep(id: string) {
    if (id === start) return;
    setNodes((all) =>
      all
        .filter((n) => n.id !== id)
        .map((n) => {
          const step = n.data.step;
          return {
            ...n,
            data: {
              ...n.data,
              step: {
                ...step,
                next: step.next === id ? null : step.next,
                branch: step.branch
                  ? Object.fromEntries(
                      Object.entries(step.branch).map(([k, v]) => [k, v === id ? "" : v]),
                    )
                  : undefined,
              },
            },
          };
        }),
    );
    setEdges((all) => all.filter((e) => e.source !== id && e.target !== id));
    setSelected(start);
  }

  function makeStart(id: string) {
    setStart(id);
    setNodes((all) => all.map((n) => ({ ...n, data: { ...n.data, isStart: n.id === id } })));
  }

  // React Flow 13 mengirim NodeChangeset - objek yang bisa di-iterate, bukan
  // array seperti versi sebelumnya. Tipenya diambil dari hook-nya supaya
  // mengikuti apa pun bentuk yang dipakai versi terpasang.
  const handleNodesChange = useCallback(
    (changes: Parameters<typeof onNodesChange>[0]) => {
      for (const change of changes) {
        if (change.type === "select" && change.selected) setSelected(change.id);
      }
      onNodesChange(changes);
    },
    [onNodesChange],
  );

  return (
    <div className="flex h-[38rem] overflow-hidden rounded-xl border border-border bg-surface shadow-sm">
      <div className="relative flex-1">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          onNodesChange={handleNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          onEdgesDelete={onEdgesDelete}
          fitView
          fitViewOptions={{ padding: 0.25, maxZoom: 1 }}
          forceColorMode={colorMode}
          // Gulir biasa menggulirkan HALAMAN, bukan memperbesar kanvas.
          // Dengan bawaannya, kanvas selebar ini menelan gulir dan halaman
          // terasa macet - orang menggulir, yang terjadi malah zoom.
          // Perbesar/perkecil tetap bisa: tahan Ctrl sambil menggulir, atau
          // pakai tombol di pojok kiri bawah.
          preventScrolling={false}
          proOptions={{ hideAttribution: true }}
          className="bg-bg-subtle"
        >
          <Background gap={18} size={1} color="var(--border)" />
          <Controls className="!border-border !bg-surface [&_button]:!border-border [&_button]:!bg-surface [&_button]:!fill-current [&_button]:!text-fg-muted" />
          <MiniMap
            pannable
            style={{ width: 120, height: 80 }}
            className="!border-border !bg-bg-subtle"
            maskColor="color-mix(in oklch, var(--bg) 55%, transparent)"
            nodeColor="var(--border-strong)"
            nodeStrokeWidth={0}
          />
        </ReactFlow>

        <div className="pointer-events-none absolute left-3 top-3 flex gap-2">
          <Button
            variant="primary"
            size="sm"
            onClick={addStep}
            className="pointer-events-auto shadow-md"
          >
            + Langkah
          </Button>
        </div>
      </div>

      <aside
        className={cx(
          "w-[22rem] shrink-0 border-l border-border bg-surface",
          !current && "flex items-center justify-center",
        )}
      >
        {current ? (
          <Inspector
            key={current.id}
            step={current.data.step}
            isStart={current.id === start}
            allIds={ids}
            onChange={(next) => updateStep(current.id, next)}
            onRename={(next) => renameStep(current.id, next)}
            onDelete={() => deleteStep(current.id)}
            onMakeStart={() => makeStart(current.id)}
          />
        ) : (
          <p className="px-6 text-center text-sm text-fg-subtle">
            Klik satu langkah di kanvas untuk menyuntingnya.
          </p>
        )}
      </aside>
    </div>
  );
}
