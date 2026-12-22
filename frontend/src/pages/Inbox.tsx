import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { api, clock, money, time } from "../api";
import { Button, Drawer, Empty, Icon, Input, List, Modal, Section, Segmented, Tag, Textarea, cx, human, statusTone } from "../components/ui";
import { REASON } from "../labels";
import { useLive } from "../live";
import type { ConversationDetail, ConversationRow, Message, Page, ViewingRequest } from "../types";

type Queue = "needs_you" | "all" | "closed";


export default function Inbox({ compact = false, onSelectPhone }: { compact?: boolean; onSelectPhone?: (phone: string) => void }) {
  const [queue, setQueue] = useState<Queue>("needs_you");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const list = useQuery({ queryKey: ["conversations", queue, q], queryFn: () => api<Page<ConversationRow>>(`/conversations/?queue=${queue}&q=${encodeURIComponent(q)}`) });
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<{ needs_you: number }>("/health/") });
  const rows = list.data?.results ?? [];
  const [starting, setStarting] = useState(false);
  useEffect(() => { if (selected === null && rows.length) setSelected(rows[0].id); }, [rows, selected]);
  useEffect(() => { const row = rows.find((r) => r.id === selected); if (row && onSelectPhone) onSelectPhone(row.lead_phone); }, [selected, rows, onSelectPhone]);
  // With nothing waiting on you, show everything instead of an empty inbox.
  useEffect(() => { if (queue === "needs_you" && list.data && rows.length === 0 && !q) setQueue("all"); }, [list.data, queue, rows.length, q]);

  return (
    <div className="flex h-full min-h-0">
      <aside className={cx("flex shrink-0 flex-col border-r border-line bg-paper", compact ? "w-64" : "w-[340px]")}>
        <div className="space-y-3 p-4 pb-3">
          <div className="flex items-center justify-between"><h1 className="text-lg font-semibold">Inbox</h1>
            {!compact && <Button small variant="primary" onClick={() => setStarting(true)}><Icon name="send" className="h-4 w-4" />New chat</Button>}</div>
          <Segmented<Queue> label="Queue" value={queue} onChange={(v) => { setQueue(v); setSelected(null); }}
            options={[{ value: "needs_you", label: <>Needs you{health.data?.needs_you ? <b className="ml-1 text-acc">{health.data.needs_you}</b> : null}</> }, { value: "all", label: "All" }, { value: "closed", label: "Closed" }]} />
          <div className="relative"><Icon name="search" className="absolute left-2.5 top-2.5 text-ink3" /><Input className="pl-9" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search conversations" /></div>
        </div>
        <ul className="scroll-thin min-h-0 flex-1 overflow-auto border-t border-line" aria-label="Conversations">
          {rows.map((row) => <Row key={row.id} row={row} active={row.id === selected} onClick={() => setSelected(row.id)} />)}
          {!rows.length && <li><Empty title={queue === "needs_you" ? "Nothing needs you" : "No conversations"} hint="New messages appear here live." /></li>}
        </ul>
      </aside>
      {starting && <NewChat onClose={() => setStarting(false)} onStarted={(id) => { setQueue("all"); setQ(""); setSelected(id); setStarting(false); }} />}
      {selected ? <Conversation id={selected} compact={compact} /> : <div className="flex flex-1 items-center justify-center"><Empty title="Select a conversation" /></div>}
    </div>
  );
}

function attention(row: ConversationRow): { label: string; tone: "bad" | "warn" } | null {
  if (row.handoff?.priority === "URGENT") return { label: "Urgent", tone: "bad" };
  if (row.status === "AWAITING_HUMAN") return { label: "Wants a human", tone: "bad" };
  if (row.needs_input > 0) return { label: "Needs times", tone: "warn" };
  return null;
}

function Row({ row, active, onClick }: { row: ConversationRow; active: boolean; onClick: () => void }) {
  const { thinking } = useLive();
  const flag = attention(row);
  return (
    <li>
      <button onClick={onClick} aria-current={active} className={cx("w-full border-b border-line px-4 py-3 text-left", active ? "bg-s2" : "hover:bg-bg")}>
        <div className="flex items-baseline justify-between gap-2">
          <span className={cx("truncate", row.unread_count > 0 ? "font-semibold" : "font-medium")}>{row.lead_name || row.lead_phone}</span>
          <span className="shrink-0 text-xs text-ink3">{row.last_message_at ? clock(row.last_message_at) : ""}</span>
        </div>
        <p className="mt-0.5 truncate text-[13px] text-ink3">{thinking.has(row.id) ? "Assistant is typing…" : row.last_message_preview}</p>
        {(flag || row.unread_count > 0) && (
          <div className="mt-1.5 flex items-center gap-2">
            {flag && <Tag tone={flag.tone}>{flag.label}</Tag>}
            {row.unread_count > 0 && <span className="text-xs font-medium text-acc">{row.unread_count} new</span>}
          </div>
        )}
      </button>
    </li>
  );
}

function Conversation({ id, compact }: { id: number; compact: boolean }) {
  const queryClient = useQueryClient();
  const live = useLive();
  const [details, setDetails] = useState(false);
  const detail = useQuery({ queryKey: ["conversation", id], queryFn: () => api<ConversationDetail>(`/conversations/${id}/`) });
  const messages = useQuery({ queryKey: ["messages", id], queryFn: () => api<Message[]>(`/conversations/${id}/messages/`) });
  const end = useRef<HTMLDivElement>(null);
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<{ name: string; display_name: string }>("/auth/me/") });
  useEffect(() => { live.view(id); void api(`/conversations/${id}/read/`, { method: "POST" }); return () => live.view(null); }, [id]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [messages.data?.length, live.thinking]);
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => api(`/conversations/${id}/${path}/`, { method: "POST", body }),
    onSettled: () => void queryClient.invalidateQueries(),
  });
  if (!detail.data) return <div className="flex-1 p-8 text-ink3">Loading…</div>;
  const d = detail.data;
  const waiting = d.viewing_requests.filter((r) => r.status === "AWAITING_STAFF");
  const myNames = [me.data?.name, me.data?.display_name, String(me.data?.display_name || me.data?.name)];
  const viewers = (live.presence[id] ?? []).filter((n) => n && !myNames.includes(n));
  const stateText = d.status === "BOT_ACTIVE" ? "The assistant is handling this" : d.status === "AWAITING_HUMAN" ? "Waiting for you" : d.status === "HUMAN_ACTIVE" ? `${d.assigned_to_name || "A teammate"} is handling this` : "Closed";

  return (
    <section className="flex min-w-0 flex-1 flex-col">
      <header className="flex items-center gap-3 border-b border-line bg-paper px-5 py-3">
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold">{d.lead_name || d.lead_phone}</h2>
          <p className="truncate text-[13px] text-ink3">{stateText}{d.opted_out ? " · opted out of messages" : ""}{viewers.length ? ` · ${viewers.join(", ")} also here` : ""}</p>
        </div>
        <div className="ml-auto flex items-center gap-2">
          {d.status === "AWAITING_HUMAN" && <Button variant="primary" small onClick={() => act.mutate({ path: "take_over" })}>Take over</Button>}
          {d.status === "BOT_ACTIVE" && <Button small onClick={() => act.mutate({ path: "take_over" })}>Take over</Button>}
          {d.status === "HUMAN_ACTIVE" && <HandBack onSubmit={(note) => act.mutate({ path: "hand_back", body: { note } })} />}
          {!compact && <Button small variant="quiet" onClick={() => setDetails(true)} aria-label="Open details"><Icon name="panel" />Details</Button>}
        </div>
      </header>

      {(d.handoff || waiting.length > 0) && (
        <div className="space-y-px border-b border-line bg-acc-soft">
          {d.handoff && <p className="px-5 py-2 text-[13px]"><b>{REASON[d.handoff.category] ?? human(d.handoff.category)}.</b> {d.handoff.lead_wants}</p>}
          {waiting.map((r) => <WaitingRow key={r.id} request={r} />)}
        </div>
      )}

      <div className="scroll-thin min-h-0 flex-1 overflow-auto px-5 py-4" aria-label="Messages">
        <div className="mx-auto max-w-2xl space-y-1.5">
          <Timeline messages={messages.data ?? []} detail={d} />
          {live.thinking.has(id) && <p className="dots pt-1 text-ink3" aria-label="Assistant is typing"><span>●</span><span>●</span><span>●</span></p>}
          <div ref={end} />
        </div>
      </div>
      {d.status !== "CLOSED" && <Composer detail={d} onSend={(body) => act.mutate({ path: "reply", body })} onNote={(body) => act.mutate({ path: "instructions", body })} error={act.error as Error | null} />}
      {details && <DetailsDrawer detail={d} onClose={() => setDetails(false)} onClose_conversation={() => act.mutate({ path: "close" })} />}
    </section>
  );
}

function WaitingRow({ request }: { request: ViewingRequest }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex items-center justify-between gap-3 px-5 py-2 text-[13px]">
      <span><b>{request.lead_name || "The lead"}</b> wants to see {request.listing_title}{request.lead_preference ? ` (“${request.lead_preference}”)` : ""}{request.overdue ? " · overdue" : ""}</span>
      <Button variant="primary" small onClick={() => setOpen(true)}>Offer times</Button>
      {open && <OfferForm request={request} onClose={() => setOpen(false)} />}
    </div>
  );
}

function HandBack({ onSubmit }: { onSubmit: (note: string) => void }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  return (
    <>
      <Button small onClick={() => setOpen(true)}>Hand back to assistant</Button>
      {open && (
        <Modal title="Hand back to the assistant" onClose={() => setOpen(false)}>
          <p className="mb-2 text-[13px] text-ink3">Add a note about what you agreed so the assistant doesn't contradict it.</p>
          <Textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} aria-label="Note" />
          <div className="mt-3 flex justify-end gap-2"><Button variant="quiet" onClick={() => setOpen(false)}>Cancel</Button><Button variant="primary" onClick={() => { onSubmit(note); setOpen(false); }}>Hand back</Button></div>
        </Modal>
      )}
    </>
  );
}

function Timeline({ messages, detail }: { messages: Message[]; detail: ConversationDetail }) {
  const queryClient = useQueryClient();
  const revoke = useMutation({ mutationFn: (iid: number) => api(`/conversations/${detail.id}/instructions/${iid}/revoke/`, { method: "POST" }), onSuccess: () => void queryClient.invalidateQueries() });
  const items = useMemo(() => {
    const merged: { at: string; node: React.ReactNode }[] = messages.map((m, i) => ({ at: m.created_at, node: <Bubble key={`m${m.id}`} m={m} showTime={i === messages.length - 1 || messages[i + 1].sender !== m.sender} /> }));
    for (const i of detail.instructions) {
      merged.push({ at: i.created_at, node: (
        <p key={`i${i.id}`} className={cx("py-1 text-center text-xs text-ink3", i.status !== "ACTIVE" && "line-through opacity-60")}>
          Note to assistant by {i.staff_name}: “{i.text}”{i.status === "ACTIVE" && <button className="ml-2 underline hover:text-ink" onClick={() => revoke.mutate(i.id)}>undo</button>}
        </p>) });
    }
    return merged.sort((a, b) => a.at.localeCompare(b.at));
  }, [messages, detail.instructions]);
  return <>{items.map((i) => i.node)}</>;
}

function Bubble({ m, showTime }: { m: Message; showTime: boolean }) {
  const [why, setWhy] = useState(false);
  const mine = m.direction === "OUTBOUND";
  if (m.sender === "SYSTEM") return <p className="py-1 text-center text-xs text-ink3">{m.body}</p>;
  const staff = m.sender === "STAFF";
  const failed = m.status === "FAILED";
  return (
    <div className={cx("flex flex-col", mine ? "items-end" : "items-start")}>
      <div className={cx("max-w-[78%] whitespace-pre-wrap rounded-lg px-3 py-2", mine ? (staff ? "bg-ink text-bg" : "bg-acc-soft text-ink") : "bg-s2 text-ink")}>
        {m.content_type === "FORM_REQUEST" && <span className="mb-1 block text-xs opacity-70">Sent a short form</span>}
        {m.content_type === "FORM_RESPONSE" && <span className="mb-1 block text-xs opacity-70">Filled in the form</span>}
        {m.body}
      </div>
      {(showTime || failed || m.trace) && (
        <div className="mt-0.5 flex items-center gap-2 text-xs text-ink3">
          {mine && <span>{staff ? "You" : "Assistant"}</span>}
          <span>{clock(m.created_at)}</span>
          {mine && !failed && <span title="Delivery status">{({ PENDING: "Sending…", SENT: "Sent", DELIVERED: "Delivered", READ: "Read" } as Record<string, string>)[m.status] ?? ""}</span>}
          {mine && m.status === "READ" && <Icon name="check" className="h-3 w-3 text-acc" />}
          {failed && <span className="text-bad" title={m.error}>Not delivered</span>}
          {m.gate_outcome === "OPTED_OUT" && <span>Opted out: not answered</span>}
          {m.trace && <button className="underline hover:text-ink" onClick={() => setWhy(true)}>Why?</button>}
        </div>
      )}
      {why && m.trace && <Why trace={m.trace} onClose={() => setWhy(false)} />}
    </div>
  );
}

function Why({ trace, onClose }: { trace: NonNullable<Message["trace"]>; onClose: () => void }) {
  return (
    <Modal title="How the assistant decided" onClose={onClose}>
      <p className="mb-3 text-[13px]"><b>Understood:</b> {trace.intents.map(human).join(", ") || "nothing specific"}.{trace.unresolved.length > 0 && <span className="text-bad"> Unresolved: {trace.unresolved.map(human).join(", ")}.</span>}</p>
      <List>{trace.tool_calls.map((c) => (
        <li key={c.seq} className="px-3 py-2 text-[13px]">
          <div className="flex items-center justify-between"><code>{c.name}</code><Tag tone={statusTone(c.status)}>{c.status === "OK" ? "ok" : human(c.reason || c.status)}</Tag></div>
          <p className="truncate text-xs text-ink3">{JSON.stringify(c.arguments)}</p>
        </li>))}
      </List>
      <p className="mt-3 text-xs text-ink3">{trace.model} · {trace.input_tokens + trace.output_tokens} tokens · {(trace.latency_ms / 1000).toFixed(1)} s · {trace.modules.join(", ")}</p>
    </Modal>
  );
}

function Composer({ detail, onSend, onNote, error }: { detail: ConversationDetail; onSend: (b: { text: string }) => void; onNote: (b: { text: string; respond_now: boolean; grant_secret_for: number[] }) => void; error: Error | null }) {
  const [mode, setMode] = useState<"lead" | "note">("lead");
  const [text, setText] = useState("");
  const [respondNow, setRespondNow] = useState(false);
  const [grantOpen, setGrantOpen] = useState(false);
  const [grant, setGrant] = useState<number[]>([]);
  const listings = useQuery({ queryKey: ["listing-ids"], queryFn: () => api<Page<{ id: number; ref: string; title: string }>>("/listings/"), enabled: grantOpen });
  const note = mode === "note";
  if (detail.lead_deleted) return <div className="border-t border-line bg-paper px-5 py-4 text-center text-[13px] text-ink3">This lead was deleted, so the chat is read-only. Everything said here is kept.</div>;
  const send = () => {
    if (!text.trim()) return;
    if (note) onNote({ text, respond_now: respondNow, grant_secret_for: grant }); else onSend({ text });
    setText(""); setGrant([]); setGrantOpen(false);
  };
  return (
    <div className={cx("border-t border-line px-5 py-3", note ? "bg-warn-soft" : "bg-paper")}>
      <div className="mx-auto max-w-2xl">
        <div className="mb-2 flex items-center justify-between">
          <Segmented<"lead" | "note"> label="Composer mode" value={mode} onChange={setMode} options={[{ value: "lead", label: "Message the lead" }, { value: "note", label: "Note to the assistant" }]} />
          <span className="text-xs text-ink3">{note ? "Never sent to WhatsApp" : detail.status !== "HUMAN_ACTIVE" ? "Sending takes over from the assistant" : ""}</span>
        </div>
        <div className="flex items-end gap-2">
          <Textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} aria-label="Message" placeholder={note ? "e.g. Don't mention any discount. The owner is firm." : "Write a message…"}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
          <Button variant="primary" onClick={send} aria-label="Send"><Icon name="send" />Send</Button>
        </div>
        {note && <p className="mt-2 text-xs text-ink3">A note guides the assistant and can authorise it to act. To have it offer a time or create an open house, name the <b>day and time</b>, e.g. “Open house Wednesday 30 Dec at 2 pm for the Elm flat, offer it to buyers.” Vague notes are ignored for scheduling.</p>}
        {note && (
          <div className="mt-2 flex flex-wrap items-center gap-4 text-[13px] text-ink2">
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={respondNow} onChange={(e) => setRespondNow(e.target.checked)} />Reply to the lead now</label>
            <button className="underline" onClick={() => setGrantOpen(!grantOpen)}>Allow access codes…</button>
            {grantOpen && listings.data?.results.slice(0, 12).map((l) => (
              <label key={l.id} className="flex items-center gap-1.5"><input type="checkbox" checked={grant.includes(l.id)} onChange={(e) => setGrant(e.target.checked ? [...grant, l.id] : grant.filter((x) => x !== l.id))} />{l.ref}</label>))}
          </div>
        )}
        {error && <p role="alert" className="mt-1 text-xs text-bad">{error.message}</p>}
      </div>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return <div className="flex justify-between py-1.5 text-[13px]"><dt className="text-ink3">{label}</dt><dd className="text-right font-medium">{value}</dd></div>;
}

function DetailsDrawer({ detail, onClose, onClose_conversation }: { detail: ConversationDetail; onClose: () => void; onClose_conversation: () => void }) {
  const queryClient = useQueryClient();
  const lead = detail.lead_detail;
  const [editing, setEditing] = useState(false);
  const [summary, setSummary] = useState(detail.summary?.text ?? "");
  const saveSummary = useMutation({ mutationFn: () => api(`/conversations/${detail.id}/summary/`, { method: "PUT", body: { text: summary } }), onSuccess: () => { setEditing(false); void queryClient.invalidateQueries(); } });
  const cancel = useMutation({ mutationFn: (rid: number) => api(`/viewing-requests/${rid}/cancel/`, { method: "POST", body: { reason: "staff" } }), onSuccess: () => void queryClient.invalidateQueries() });
  const known = 4 - detail.missing_fields.length;
  return (
    <Drawer title={lead.name || lead.phone_number} onClose={onClose} footer={detail.status !== "CLOSED" ? <Button variant="danger" small onClick={() => { onClose_conversation(); onClose(); }}>Close conversation</Button> : undefined}>
      <Section title="About the lead">
        <dl className="divide-y divide-line">
          <Fact label="Phone" value={lead.phone_number} />
          <Fact label="Budget" value={lead.budget_max ? `up to ${money(lead.budget_max)}` : "not shared"} />
          <Fact label="Bedrooms" value={lead.bedrooms_min != null ? `${lead.bedrooms_min}+` : "not shared"} />
          <Fact label="Areas" value={lead.areas_wanted.join(", ") || "not shared"} />
          <Fact label="Timeline" value={human(lead.timeline) || "not shared"} />
        </dl>
        <p className="mt-1 text-xs text-ink3">{known} of 4 preferences known{lead.qualification_reason ? ` · ${lead.qualification_reason}` : ""}</p>
      </Section>
      <Section title="Viewings">
        {detail.viewing_requests.length === 0 ? <p className="text-[13px] text-ink3">No viewing requests.</p> : (
          <List>{detail.viewing_requests.map((r) => (
            <li key={r.id} className="flex items-center justify-between gap-2 px-3 py-2 text-[13px]">
              <span><b>{r.listing_title}</b><br /><span className="text-ink3">{r.booking_time ? time(r.booking_time) : human(r.status)}</span></span>
              {["AWAITING_STAFF", "OFFERS_SENT", "AWAITING_LEAD_CONFIRM", "CONFIRMED"].includes(r.status) && <button className="text-xs text-ink3 underline hover:text-bad" onClick={() => cancel.mutate(r.id)}>Cancel</button>}
            </li>))}</List>)}
      </Section>
      <Section title="Listings discussed">
        {detail.shortlist.length === 0 ? <p className="text-[13px] text-ink3">None yet.</p> : (
          <List>{detail.shortlist.map((s) => <li key={s.handle} className="flex justify-between px-3 py-2 text-[13px]"><span>{s.handle}. {s.title}</span><span className="text-ink3">{money(s.price)}</span></li>)}</List>)}
      </Section>
      <Section title="Summary" action={<button className="text-xs text-acc underline" onClick={() => setEditing(!editing)}>{editing ? "Cancel" : "Edit"}</button>}>
        {editing ? (<><Textarea rows={6} value={summary} onChange={(e) => setSummary(e.target.value)} /><Button className="mt-2" small variant="primary" onClick={() => saveSummary.mutate()}>Save</Button></>)
          : <p className="whitespace-pre-wrap text-[13px] text-ink2">{detail.summary?.text ?? "Long conversations are summarised here."}</p>}
      </Section>
    </Drawer>
  );
}

export function OfferForm({ request, onClose }: { request: ViewingRequest; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [slots, setSlots] = useState<string[]>(["", "", ""]);
  const [warnings, setWarnings] = useState<string[][]>([]);
  const [error, setError] = useState("");
  const filled = slots.filter(Boolean);
  const valid = filled.map((s) => ({ starts_at: new Date(s).toISOString(), ends_at: new Date(new Date(s).getTime() + 30 * 60_000).toISOString() }));
  useEffect(() => {
    if (!valid.length) { setWarnings([]); return; }
    const handle = setTimeout(() => void api<{ conflicts: string[][] }>(`/viewing-requests/${request.id}/conflicts/`, { method: "POST", body: { slots: valid } }).then((r) => setWarnings(r.conflicts)), 300);
    return () => clearTimeout(handle);
  }, [slots.join("|")]);
  const send = useMutation({
    mutationFn: () => api(`/viewing-requests/${request.id}/offer/`, { method: "POST", body: { slots: valid } }),
    onSuccess: () => { void queryClient.invalidateQueries(); onClose(); },
    onError: (e) => setError((e as Error).message),
  });
  return (
    <Modal title={`Offer times: ${request.listing_title}`} onClose={onClose}>
      <p className="mb-3 text-[13px] text-ink3">{request.lead_preference ? `The lead said “${request.lead_preference}”. ` : ""}Pick one to three 30-minute times.</p>
      {slots.map((s, i) => (
        <div key={i} className="mb-2">
          <Input type="datetime-local" value={s} aria-label={`Time ${i + 1}`} onChange={(e) => setSlots(slots.map((x, j) => (j === i ? e.target.value : x)))} />
          {s && warnings[filled.indexOf(s)]?.map((w) => <p key={w} className="mt-1 text-xs text-warn">{w}</p>)}
        </div>
      ))}
      {error && <p role="alert" className="text-[13px] text-bad">{error}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="quiet" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!valid.length || send.isPending} onClick={() => send.mutate()}>Send to the lead</Button></div>
    </Modal>
  );
}

/** Message a number first. A new number becomes a lead; the assistant carries on when they reply. */
function NewChat({ onClose, onStarted }: { onClose: () => void; onStarted: (conversationId: number) => void }) {
  const queryClient = useQueryClient();
  const [phone, setPhone] = useState("");
  const [name, setName] = useState("");
  const [who, setWho] = useState<"assistant" | "me">("assistant");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const start = useMutation({
    mutationFn: () => api<{ conversation_id: number }>("/conversations/start/", { method: "POST", body: { phone, name, message: who === "me" ? message : "" } }),
    onSuccess: (r) => { void queryClient.invalidateQueries(); onStarted(r.conversation_id); },
    onError: (e) => { const b = (e as { body?: unknown }).body; setError(Array.isArray(b) ? String(b[0]) : typeof b === "object" && b ? Object.values(b).flat().join(" ") : (e as Error).message); },
  });
  const ready = phone.replace(/\D/g, "").length >= 8 && (who === "assistant" || message.trim());
  return (
    <Modal title="New chat" onClose={onClose}>
      <label className="mb-3 block"><span className="mb-1 block text-[13px] font-medium text-ink2">Phone number *</span>
        <Input autoFocus value={phone} placeholder="+1 415 555 0123" onChange={(e) => setPhone(e.target.value)} /></label>
      <label className="mb-4 block"><span className="mb-1 block text-[13px] font-medium text-ink2">Name</span>
        <Input value={name} placeholder="Optional" onChange={(e) => setName(e.target.value)} /></label>
      <div className="mb-3"><Segmented<"assistant" | "me"> label="Who writes the first message" value={who} onChange={setWho} options={[{ value: "assistant", label: "Assistant opens" }, { value: "me", label: "I write it" }]} /></div>
      {who === "me" ? <Textarea rows={4} placeholder="Hi, this is Maple & Co. How can we help?" value={message} onChange={(e) => setMessage(e.target.value)} aria-label="First message" />
        : <p className="text-[13px] text-ink3">The assistant introduces itself and asks what they are looking for. The number is saved as a lead.</p>}
      <p className="mt-3 text-xs text-ink3">The assistant takes over when they reply. On real WhatsApp, a first message to someone who has not written in the last 24 hours must be an approved template.</p>
      {error && <p role="alert" className="mt-2 text-[13px] text-bad">{error}</p>}
      <div className="mt-4 flex justify-end gap-2"><Button variant="quiet" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!ready || start.isPending} onClick={() => start.mutate()}>{start.isPending ? "Starting…" : "Start chat"}</Button></div>
    </Modal>
  );
}
