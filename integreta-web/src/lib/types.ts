export type DocumentOut = {
  id: number;
  title: string;
  source_path: string;
  version: string | null;
  uploaded_at: string;
  chunk_count: number;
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
  employee_id: string | null;
  department: string | null;
  cohort: string | null;
  area: string | null;
  is_active: boolean;
  created_at: string;
};

export type RegisteredNumberIn = {
  phone_number: string;
  name?: string | null;
  employee_id?: string | null;
  department?: string | null;
  cohort?: string | null;
  area?: string | null;
  is_active?: boolean;
};

export type RegisteredNumberUpdate = Partial<Omit<RegisteredNumberIn, "phone_number">>;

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
