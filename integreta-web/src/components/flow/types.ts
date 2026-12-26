/**
 * Bentuk alur, mencerminkan ScriptConfig di backend.
 *
 * Validasi sebenarnya TETAP di server - `_problems()` di
 * app/core/domain/lesson_content.py. Tipe di sini hanya supaya editor tahu apa
 * yang sedang disuntingnya; kalau editor ikut memutuskan sah atau tidak, akan
 * ada dua aturan yang cepat atau lambat berselisih, dan yang kalah selalu
 * pesertanya.
 */

export type MessageType = "text" | "image" | "video" | "generated";

export interface TextMessage {
  type: "text";
  text: string;
}

export interface MediaMessage {
  type: "image" | "video";
  url: string;
  caption?: string | null;
}

/** Ditulis LLM saat itu juga. `prompt` berisi rubrik penilaian dan TIDAK
 *  pernah sampai ke peserta - yang dikirim adalah hasil tulisan modelnya. */
export interface GeneratedMessage {
  type: "generated";
  prompt: string;
  fallback: string;
}

export type Message = TextMessage | MediaMessage | GeneratedMessage;

export type ExpectKind = "choice" | "keyword" | "free_text";

export interface Classify {
  context: string;
  /** kunci cabang -> penjelasan untuk penilai */
  classes: Record<string, string>;
  default: string;
}

export interface Expect {
  kind: ExpectKind;
  options?: string[];
  keyword?: string | null;
  store_as?: string | null;
  retry_message?: string | null;
  classify?: Classify | null;
}

export interface Step {
  id: string;
  send: Message[];
  expect?: Expect | null;
  /** jawaban -> id step. Kunci "*" menangkap yang tidak cocok apa pun. */
  branch?: Record<string, string>;
  next?: string | null;
}

export interface ScriptConfig {
  kind: "script";
  start: string;
  steps: Step[];
  layout?: Record<string, { x: number; y: number }>;
}

/** Tujuan cabang untuk jawaban di luar pilihan. Wajib ada kalau bercabang. */
export const FALLBACK = "*";

export function emptyStep(id: string): Step {
  return { id, send: [{ type: "text", text: "" }] };
}

export function stepKind(step: Step): "message" | ExpectKind {
  return step.expect ? step.expect.kind : "message";
}

/** Jawaban yang ditunggu satu step, untuk digambar sebagai label cabang. */
export function awaitedAnswers(step: Step): string[] {
  if (!step.expect) return [];
  if (step.expect.kind === "choice") return step.expect.options ?? [];
  if (step.expect.kind === "keyword") return step.expect.keyword ? [step.expect.keyword] : [];
  return Object.keys(step.expect.classify?.classes ?? {});
}
