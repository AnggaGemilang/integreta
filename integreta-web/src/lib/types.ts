export type DocumentOut = {
  id: number;
  /** Backend mengirim null kalau berkasnya diunggah lewat HTTP. */
  source_path: string | null;
  title: string;
  version: string | null;
  uploaded_at: string;
  chunk_count: number;
  /**
   * Agent tanya jawab yang menyebut dokumen ini secara khusus.
   *
   * Kosong TIDAK berarti tak terpakai: agent tanpa daftar dokumen membaca
   * seluruh korpus, jadi dokumen ini tetap bisa terbaca olehnya.
   */
  used_by: string[];
};

export type ChatAskResponse = {
  reply: string;
  status: "greeted" | "not_registered" | "answered" | "session_ended";
  escalated?: boolean;
  top_similarity?: number;
  matched_chunks?: string[];
  usage?: Record<string, unknown>;
};

export type RegisteredNumberOut = {
  phone_number: string;
  name: string | null;
  /** Dilabeli "NIK" di UI (employees/page.tsx) - nama kolomnya tetap
   * employee_id, sama seperti di database, supaya rename ini murni soal
   * tampilan dan tidak perlu migrasi. */
  employee_id: string | null;
  department: string | null;
  position: string | null;
  area: string | null;
  is_active: boolean;
  created_at: string;
};

export type RegisteredNumberIn = {
  phone_number: string;
  name?: string | null;
  employee_id?: string | null;
  department?: string | null;
  position?: string | null;
  area?: string | null;
  is_active?: boolean;
};

export type RegisteredNumberUpdate = Partial<Omit<RegisteredNumberIn, "phone_number">>;

export type RegisteredNumberPage = {
  items: RegisteredNumberOut[];
  total: number;
  limit: number;
  offset: number;
};

export type EmployeeImportRowError = { row: number; message: string };

export type EmployeeImportResult = {
  imported: number;
  errors: EmployeeImportRowError[];
};

export type ConversationLogOut = {
  id: number;
  sender_id: string;
  session_id: string | null;
  question: string;
  answer: string | null;
  escalated: boolean;
  top_similarity: number | null;
  model_used: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  reasoning_tokens: number | null;
  created_at: string;
};

export type ConversationLogPage = {
  items: ConversationLogOut[];
  total: number;
  limit: number;
  offset: number;
};

export type ChatTurn = { role: string; text: string };

export type SessionOut = {
  sender_id: string;
  history: ChatTurn[];
};

export type SessionSummary = {
  sender_id: string;
  turn_count: number;
  ttl_seconds: number;
};

// --- Agent ------------------------------------------------------------------

export type AgentKind = "rag" | "script";

export interface AgentOut {
  agent_id: number;
  slug: string;
  name: string;
  kind: AgentKind;
  trigger_text: string;
  trigger_norm: string;
  day: number | null;
  enabled: boolean;
  current_version: number | null;
  blast_template_name: string | null;
  blast_template_language: string;
  /** How many people are standing inside this flow right now. */
  in_progress: number;
  created_at: string;
  updated_at: string;
}

export interface PublishOut {
  agent_id: number;
  version: number;
  /** They finish on the version they started - this is who will not see the change. */
  in_progress_at_publish: number;
}

// --- Broadcast --------------------------------------------------------------

export interface BroadcastCounts {
  total: number;
  pending: number;
  sent: number;
  failed: number;
  skipped: number;
}

export interface BroadcastOut {
  id: number;
  kind: "text" | "agent";
  agent_id: number | null;
  message: string | null;
  status: "queued" | "running" | "done" | "failed";
  created_by: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  counts: BroadcastCounts;
}

export interface BroadcastPreview {
  total: number;
  will_send: number;
  inactive: string[];
  in_another_flow: string[];
}

export interface RecipientOut {
  phone_number: string;
  status: "pending" | "sent" | "failed" | "skipped";
  detail: string | null;
  sent_at: string | null;
}
