export interface Page<T> { results: T[]; count: number }
export interface Handoff {
  id: number; category: string; priority: "NORMAL" | "URGENT"; raised_by: string; lead_wants: string; already_done: string;
  human_must_do: string; context: Record<string, unknown>; due_at: string | null; overdue: boolean; resolution_note: string; resolved_at: string | null;
}
export interface ConversationRow {
  id: number; lead: number; lead_name: string; lead_phone: string; qualification: string; lead_deleted?: boolean; status: string;
  assigned_to: number | null; assigned_to_name: string; unread_count: number; message_count: number;
  last_message_at: string | null; last_message_preview: string; handoff: Handoff | null; needs_input: number;
}
export interface Offer { id: number; proposed_by: string; starts_at: string; ends_at: string; status: string; round: number }
export interface ViewingRequest {
  id: number; conversation: number; lead_name: string; listing: number; listing_ref: string; listing_title: string;
  viewing_type: string; lead_preference: string; status: string; round: number; staff_due_at: string | null;
  overdue: boolean; offers: Offer[]; booking_time: string | null;
}
export interface Instruction { id: number; text: string; status: string; staff_name: string; grants: string[]; created_at: string }
export interface Lead {
  id: number; phone_number: string; name: string; email: string; budget_min: number | null; budget_max: number | null;
  bedrooms_min: number | null; areas_wanted: string[]; timeline: string; qualification: string; qualification_reason: string; is_opted_out: boolean;
}
export interface ConversationDetail extends ConversationRow {
  lead_detail: Lead;
  shortlist: { handle: number; ref: string; title: string; price: number; status: string }[];
  viewing_requests: ViewingRequest[];
  summary: { id: number; text: string; source: string; created_at: string } | null;
  instructions: Instruction[]; missing_fields: string[]; opted_out: boolean;
}
export interface ToolCall { seq: number; name: string; status: string; arguments: Record<string, unknown>; result: Record<string, unknown>; reason: string }
export interface Trace {
  run_id: number; outcome: string; intents: string[]; unresolved: string[]; modules: string[]; model: string;
  input_tokens: number; output_tokens: number; context_tokens: number; latency_ms: number; tool_calls: ToolCall[];
}
export interface Message {
  id: number; direction: "INBOUND" | "OUTBOUND"; sender: string; content_type: string; payload: Record<string, unknown> | null;
  body: string; status: string; error: string; gate_outcome: string; created_at: string; trace: Trace | null;
}
export interface Staff { id: number; email: string; name: string; display_name: string; public_phone: string; public_email: string; share_contact_with_leads: boolean }

export interface ProposedAction { id: number; kind: string; summary: string; status: "PENDING" | "APPROVED" | "DISMISSED" | "FAILED"; result: string }
export interface ChatMessage { id: number; role: "USER" | "ASSISTANT"; content: string; is_error: boolean; actions: ProposedAction[]; created_at: string }
