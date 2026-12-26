"use client";

/**
 * Pratinjau alur sebagai percakapan.
 *
 * Kanvas memperlihatkan bentuk alurnya; ini memperlihatkan apa yang benar-benar
 * dibaca orang di HP-nya. Keduanya perlu, dan yang kedua inilah yang biasanya
 * membuat orang sadar kalimatnya kepanjangan atau pilihannya tidak jelas.
 *
 * Ditelusuri satu jalur, bukan semua cabang: percakapan nyata juga satu jalur,
 * dan menampilkan semuanya sekaligus akan kembali jadi diagram.
 */

import { useState } from "react";
import { Badge, Button, cx } from "@/components/ui";
import { WhatsAppPreview } from "./RichText";
import { FALLBACK, type ScriptConfig, type Step, awaitedAnswers } from "./types";

type Turn =
  | { who: "bot"; text: string }
  | { who: "bot-media"; label: string }
  | { who: "me"; text: string };

export function Conversation({ config }: { config: ScriptConfig }) {
  const byId = new Map(config.steps.map((s) => [s.id, s]));
  const [path, setPath] = useState<string[]>([]);

  // Telusuri dari awal mengikuti jawaban yang sudah dipilih. Dihitung ulang
  // tiap render supaya pratinjau selalu mengikuti suntingan terakhir.
  const turns: Turn[] = [];
  let step: Step | undefined = byId.get(config.start);
  let waiting: Step | undefined;
  let guard = 0;

  for (const answer of [...path, null]) {
    if (!step || guard++ > 60) break;

    for (const message of step.send) {
      if (message.type === "text") turns.push({ who: "bot", text: message.text });
      else if (message.type === "generated")
        turns.push({ who: "bot", text: "_(jawaban ditulis LLM saat itu juga)_" });
      else
        turns.push({
          who: "bot-media",
          label: message.caption || message.url || "(berkas)",
        });
    }

    if (!step.expect) {
      const next: string | null | undefined = step.next;
      step = next ? byId.get(next) : undefined;
      continue;
    }

    if (answer === null) {
      waiting = step;
      break;
    }

    turns.push({ who: "me", text: answer });
    // Langkah yang menunggu jawaban lalu lanjut satu arah memakai `next`;
    // yang bercabang memakai `branch`. Mengabaikan yang pertama membuat alur
    // seperti "ketik LANJUT" berhenti tepat setelah dijawab.
    const target = Object.keys(step.branch ?? {}).length
      ? (step.branch?.[answer] ?? step.branch?.[FALLBACK])
      : step.next;
    step = target ? byId.get(target) : undefined;
  }

  const choices = waiting ? awaitedAnswers(waiting) : [];
  const branching = waiting ? Object.keys(waiting.branch ?? {}).length > 0 : false;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <p className="text-xs font-semibold uppercase tracking-wider text-fg-subtle">
          Pratinjau percakapan
        </p>
        <span className="flex-1" />
        {path.length > 0 && (
          <Button size="sm" variant="ghost" onClick={() => setPath([])}>
            Ulang dari awal
          </Button>
        )}
      </div>

      <div className="flex max-h-[26rem] flex-col gap-2 overflow-y-auto rounded-xl border border-border bg-bg-subtle p-4">
        {turns.length === 0 && (
          <p className="text-sm text-fg-subtle">
            Alur ini belum mengirim apa pun dari langkah pertamanya.
          </p>
        )}
        {turns.map((turn, index) =>
          turn.who === "me" ? (
            <div key={index} className="flex justify-end">
              <div className="max-w-[18rem] rounded-xl rounded-tr-sm bg-primary px-3 py-2 text-sm text-primary-fg">
                {turn.text}
              </div>
            </div>
          ) : turn.who === "bot-media" ? (
            <div
              key={index}
              className="flex max-w-[22rem] items-center gap-2 rounded-xl rounded-tl-sm border border-dashed border-border bg-surface px-3 py-2 text-xs text-fg-muted"
            >
              <span className="rounded bg-bg-subtle px-1.5 py-0.5">berkas</span>
              <span className="truncate">{turn.label}</span>
            </div>
          ) : (
            <WhatsAppPreview key={index} text={turn.text} />
          ),
        )}

        {waiting && (
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-fg-subtle">
              {waiting.expect?.kind === "free_text" ? "Jawaban bebas, pilih kelasnya:" : "Jawab:"}
            </span>
            {choices.map((choice) => (
              <button
                key={choice}
                type="button"
                onClick={() => setPath([...path, choice])}
                className="rounded-lg border border-border bg-surface px-2.5 py-1 text-xs font-medium text-fg transition-colors hover:border-primary hover:text-primary"
              >
                {choice}
              </button>
            ))}
            {branching && (
              <button
                type="button"
                onClick={() => setPath([...path, FALLBACK])}
                className="rounded-lg border border-dashed border-border px-2.5 py-1 text-xs text-fg-muted transition-colors hover:border-primary hover:text-primary"
                title="Jawaban di luar pilihan - inilah yang dialami peserta yang salah ketik"
              >
                jawaban lain
              </button>
            )}
          </div>
        )}

        {!waiting && turns.length > 0 && (
          <div className={cx("mt-1 flex items-center gap-2")}>
            <Badge tone="success">alur selesai</Badge>
          </div>
        )}
      </div>
    </div>
  );
}
