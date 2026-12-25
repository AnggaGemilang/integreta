"use client";

import { FormEvent, useState } from "react";
import type { ChatAskResponse } from "@/lib/types";

const STATUS_LABEL: Record<ChatAskResponse["status"], string> = {
  greeted: "Disapa (pesan pertama sesi - belum dijawab)",
  not_registered: "Nomor tidak terdaftar",
  answered: "Dijawab",
  session_ended: "Sesi berakhir",
};

export default function ChatTestPage() {
  const [sessionId, setSessionId] = useState("628123456789");
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ChatAskResponse | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await fetch("/api/chat/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, question }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail ?? `Gagal (${res.status})`);
      setResult(data as ChatAskResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengirim pertanyaan");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Uji Chat</h1>
        <p className="text-sm text-slate-500">
          Coba tanya-jawab tanpa lewat WhatsApp. Melewati gate yang sama: pesan
          pertama pada sebuah session_id selalu dibalas sapaan, bukan jawaban.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-col gap-1">
          <label htmlFor="sessionId" className="text-xs font-medium text-slate-600">
            Session ID (nomor WhatsApp, format internasional)
          </label>
          <input
            id="sessionId"
            value={sessionId}
            onChange={(e) => setSessionId(e.target.value)}
            className="w-64 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            placeholder="628123456789"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="question" className="text-xs font-medium text-slate-600">
            Pertanyaan
          </label>
          <textarea
            id="question"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={3}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            placeholder="Berapa jatah cuti tahunan?"
          />
        </div>
        <button
          type="submit"
          disabled={loading || !sessionId || !question}
          className="w-fit rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {loading ? "Mengirim..." : "Kirim"}
        </button>
      </form>

      {error && (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
      )}

      {result && (
        <div className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-400">
              Status
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
              {STATUS_LABEL[result.status]}
            </span>
          </div>

          <div>
            <span className="text-xs font-medium uppercase tracking-wide text-slate-400">
              Balasan
            </span>
            <p className="whitespace-pre-wrap text-sm text-slate-900">{result.reply}</p>
          </div>

          {typeof result.top_similarity === "number" && (
            <div>
              <span className="text-xs font-medium uppercase tracking-wide text-slate-400">
                Top similarity
              </span>
              <p className="text-sm text-slate-700">{result.top_similarity.toFixed(3)}</p>
            </div>
          )}

          {result.escalated && (
            <p className="rounded bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800">
              Pertanyaan ini di-escalate - tidak terjawab oleh dokumen yang ada.
            </p>
          )}

          {result.matched_chunks && result.matched_chunks.length > 0 && (
            <div>
              <span className="text-xs font-medium uppercase tracking-wide text-slate-400">
                Chunk yang diambil
              </span>
              <ul className="mt-1 flex flex-col gap-2">
                {result.matched_chunks.map((chunk, i) => (
                  <li
                    key={i}
                    className="whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs text-slate-600"
                  >
                    {chunk}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
