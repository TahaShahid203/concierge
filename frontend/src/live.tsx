import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

type LiveStatus = "live" | "paused";
interface Live {
  status: LiveStatus;
  thinking: Set<number>;
  presence: Record<number, string[]>;
  assistantThinking: number[];
  view: (conversationId: number | null) => void;
}
const LiveContext = createContext<Live>({ status: "paused", thinking: new Set(), presence: {}, assistantThinking: [], view: () => undefined });
export const useLive = () => useContext(LiveContext);

/** Staff WebSocket: backoff reconnect, 25 s heartbeat, refetch on reconnect, 5 s polling fallback. */
export function LiveProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<LiveStatus>("paused");
  const [thinking, setThinking] = useState<Set<number>>(new Set());
  const [presence, setPresence] = useState<Record<number, string[]>>({});
  const [assistantThinking, setAssistantThinking] = useState<number[]>([]);
  const socket = useRef<WebSocket | null>(null);
  const viewing = useRef<number | null>(null);

  const refreshAll = useCallback(() => queryClient.invalidateQueries(), [queryClient]);

  useEffect(() => {
    let stopped = false;
    let attempt = 0;
    let heartbeat: ReturnType<typeof setInterval> | undefined;
    let poller: ReturnType<typeof setInterval> | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;

    const onEvent = (event: string, data: Record<string, unknown>) => {
      const id = data.conversation_id as number | undefined;
      if (event === "assistant.status") { setAssistantThinking((cur) => [...cur, data.staff_id as number]); void queryClient.invalidateQueries({ queryKey: ["assistant"] }); return; }
      if (event === "assistant.message") { setAssistantThinking((cur) => cur.filter((x) => x !== data.staff_id)); void queryClient.invalidateQueries({ queryKey: ["assistant"] }); void queryClient.invalidateQueries({ queryKey: ["conversations"] }); return; }
      if (event === "agent.status" && id) {
        setThinking((current) => {
          const next = new Set(current);
          if (data.state === "thinking") next.add(id); else next.delete(id);
          return next;
        });
      } else if (event === "presence.joined" && id) {
        setPresence((current) => ({ ...current, [id]: Array.from(new Set([...(current[id] ?? []), String(data.staff)])) }));
      }
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (id) {
        void queryClient.invalidateQueries({ queryKey: ["conversation", id] });
        void queryClient.invalidateQueries({ queryKey: ["messages", id] });
      }
      void queryClient.invalidateQueries({ queryKey: ["viewing-requests"] });
      void queryClient.invalidateQueries({ queryKey: ["health"] });
    };

    const connect = () => {
      if (stopped) return;
      const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/staff/`);
      socket.current = ws;
      ws.onopen = () => {
        const wasDown = attempt > 0;
        attempt = 0;
        setStatus("live");
        clearInterval(poller);
        if (wasDown) void refreshAll(); // events were missed while offline
        if (viewing.current) ws.send(JSON.stringify({ type: "view", conversation_id: viewing.current }));
        heartbeat = setInterval(() => ws.readyState === 1 && ws.send(JSON.stringify({ type: "ping" })), 25_000);
      };
      ws.onmessage = (message) => {
        const body = JSON.parse(message.data as string) as { type: string; event?: string; data?: Record<string, unknown> };
        if (body.type === "event" && body.event) onEvent(body.event, body.data ?? {});
      };
      ws.onclose = () => {
        clearInterval(heartbeat);
        setStatus("paused");
        attempt += 1;
        if (attempt >= 2) poller = poller ?? setInterval(() => void refreshAll(), 5_000);
        retry = setTimeout(connect, Math.min(1000 * 2 ** attempt, 30_000));
      };
    };
    connect();
    return () => {
      stopped = true;
      clearInterval(heartbeat);
      clearInterval(poller);
      clearTimeout(retry);
      socket.current?.close();
    };
  }, [queryClient, refreshAll]);

  const view = useCallback((conversationId: number | null) => {
    viewing.current = conversationId;
    if (conversationId && socket.current?.readyState === 1) socket.current.send(JSON.stringify({ type: "view", conversation_id: conversationId }));
  }, []);

  const value = useMemo(() => ({ status, thinking, presence, assistantThinking, view }), [status, thinking, presence, assistantThinking, view]);
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>;
}

export function LiveBadge() {
  const { status } = useLive();
  return status === "live" ? (
    <span className="flex items-center gap-1.5 text-xs text-ink3" title="Live updates on"><span className="h-1.5 w-1.5 rounded-full bg-good" />live</span>
  ) : (
    <span className="text-xs text-warn" title="Falling back to refreshing every 5 seconds">paused</span>
  );
}
