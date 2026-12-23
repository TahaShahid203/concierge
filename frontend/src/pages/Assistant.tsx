import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { Button, Icon, Tag, Textarea, cx } from "../components/ui";
import { useLive } from "../live";
import type { ChatMessage, ProposedAction, Staff } from "../types";

const SUGGESTIONS = [
  "What needs me right now?",
  "Summarise the latest conversation that is waiting for me",
  "Show the viewings scheduled this week",
  "Create an open house for the Elm flat next Wednesday at 2 pm",
];

export default function Assistant({ me }: { me: Staff & { id?: number } }) {
  const queryClient = useQueryClient();
  const { assistantThinking } = useLive();
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const chat = useQuery({ queryKey: ["assistant"], queryFn: () => api<ChatMessage[]>("/assistant/messages/"), refetchInterval: 4000 });
  const messages = chat.data ?? [];
  const waiting = messages.length > 0 && messages[messages.length - 1].role === "USER";
  const send = useMutation({
    mutationFn: (body: string) => api("/assistant/messages/", { method: "POST", body: { text: body } }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["assistant"] }),
  });
  const clear = useMutation({ mutationFn: () => api("/assistant/messages/", { method: "DELETE" }), onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["assistant"] }) });
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [messages.length, waiting]);
  const submit = (body: string) => { if (body.trim()) { send.mutate(body.trim()); setText(""); } };
  const busy = waiting || (me.id !== undefined && assistantThinking.includes(me.id));

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center justify-between border-b border-line bg-paper px-6 py-3">
        <div><h1 className="text-lg font-semibold">Assistant</h1><p className="text-[13px] text-ink3">Ask in plain words. It looks things up, and prepares changes for you to approve.</p></div>
        {messages.length > 0 && <Button variant="quiet" small onClick={() => confirm("Clear this chat?") && clear.mutate()}>Clear chat</Button>}
      </header>
      <div className="scroll-thin min-h-0 flex-1 overflow-auto px-6 py-5">
        <div className="mx-auto max-w-2xl space-y-4">
          {messages.length === 0 && !chat.isLoading && (
            <div className="pt-10">
              <p className="mb-3 text-ink2">Try one of these:</p>
              <div className="space-y-2">{SUGGESTIONS.map((s) => (
                <button key={s} onClick={() => submit(s)} className="block w-full rounded-lg border border-line bg-paper px-4 py-3 text-left hover:bg-s2">{s}</button>))}</div>
            </div>
          )}
          {messages.map((m) => <Message key={m.id} m={m} />)}
          {busy && <p className="dots text-ink3" aria-label="The assistant is working"><span>●</span><span>●</span><span>●</span></p>}
          <div ref={end} />
        </div>
      </div>
      <div className="border-t border-line bg-paper px-6 py-3">
        <div className="mx-auto flex max-w-2xl items-end gap-2">
          <Textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} aria-label="Message the assistant" placeholder="Ask or tell the assistant what to do…"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(text); } }} />
          <Button variant="primary" onClick={() => submit(text)} disabled={send.isPending}><Icon name="send" />Send</Button>
        </div>
      </div>
    </div>
  );
}

function Message({ m }: { m: ChatMessage }) {
  const mine = m.role === "USER";
  return (
    <div className={cx("flex flex-col gap-2", mine ? "items-end" : "items-start")}>
      <div className={cx("max-w-[85%] whitespace-pre-wrap rounded-lg px-3.5 py-2.5", mine ? "bg-ink text-bg" : m.is_error ? "bg-bad-soft text-bad" : "bg-s2 text-ink")}>{m.content}</div>
      {m.actions.map((a) => <ActionCard key={a.id} action={a} />)}
    </div>
  );
}

function ActionCard({ action }: { action: ProposedAction }) {
  const queryClient = useQueryClient();
  const [error, setError] = useState("");
  const decide = useMutation({
    mutationFn: (decision: "approve" | "dismiss") => api(`/assistant/actions/${action.id}/${decision}/`, { method: "POST" }),
    onSuccess: () => void queryClient.invalidateQueries(),
    onError: (e) => setError((e as Error).message),
  });
  const pending = action.status === "PENDING";
  return (
    <div className={cx("w-full max-w-[85%] rounded-lg border px-4 py-3", pending ? "border-acc bg-paper" : "border-line bg-paper")}>
      <p className="text-[13px]">{action.summary}</p>
      {pending ? (
        <div className="mt-3 flex gap-2">
          <Button variant="primary" small disabled={decide.isPending} onClick={() => decide.mutate("approve")}>Approve</Button>
          <Button variant="quiet" small disabled={decide.isPending} onClick={() => decide.mutate("dismiss")}>Dismiss</Button>
        </div>
      ) : (
        <p className="mt-2 flex items-center gap-2 text-xs text-ink3">
          <Tag tone={action.status === "APPROVED" ? "good" : action.status === "FAILED" ? "bad" : "neutral"}>{action.status === "APPROVED" ? "Done" : action.status === "FAILED" ? "Failed" : "Dismissed"}</Tag>{action.result}
        </p>
      )}
      {error && <p role="alert" className="mt-2 text-xs text-bad">{error}</p>}
    </div>
  );
}
