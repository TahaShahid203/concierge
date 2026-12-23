import { useQuery } from "@tanstack/react-query";

import { api } from "../api";
import { List } from "../components/ui";
import { REASON } from "../labels";

interface HealthData {
  circuit_open: boolean; unhandled_inbound: number; pending_outbound: number; failed_sends_24h: number; runs_24h: number;
  avg_latency_ms: number; tokens_in: number; tokens_out: number; cost_usd: number; failed_runs_24h: number; dead_events: number;
  handoffs_by_category_7d: Record<string, number>; needs_you: number;
}

function Big({ label, value, note, tone }: { label: string; value: string | number; note?: string; tone?: "bad" | "good" }) {
  return (
    <div className="px-5 py-4">
      <p className="text-[13px] text-ink3">{label}</p>
      <p className={`text-3xl font-semibold ${tone === "bad" ? "text-bad" : tone === "good" ? "text-good" : ""}`}>{value}</p>
      {note && <p className="mt-0.5 text-xs text-ink3">{note}</p>}
    </div>
  );
}
const row = (label: string, value: string | number) => <li key={label} className="flex justify-between px-4 py-2.5 text-[13px]"><span className="text-ink2">{label}</span><b>{value}</b></li>;

export default function Health() {
  const { data } = useQuery({ queryKey: ["health"], queryFn: () => api<HealthData>("/health/"), refetchInterval: 10_000 });
  if (!data) return null;
  const problems = [
    data.unhandled_inbound > 5 && row("Messages waiting for a reply", data.unhandled_inbound),
    data.pending_outbound > 5 && row("Replies waiting to send", data.pending_outbound),
    data.failed_sends_24h > 0 && row("Replies that failed to send (24 h)", data.failed_sends_24h),
    data.failed_runs_24h > 0 && row("Replies the assistant could not produce (24 h)", data.failed_runs_24h),
    data.dead_events > 0 && row("Messages that could not be processed", data.dead_events),
  ].filter(Boolean);
  const active = data.runs_24h > 0;
  const tokens = data.tokens_in + data.tokens_out;
  return (
    <div className="h-full overflow-auto px-8 py-6">
      <div className="mx-auto max-w-3xl">
        <h1 className="mb-1 text-xl font-semibold">Health</h1>
        <p className={`mb-5 text-[13px] ${problems.length || data.circuit_open ? "text-bad" : "text-ink3"}`}>
          {data.circuit_open ? "The AI provider is failing, so messages are waiting. Leads get a holding message after 5 minutes." : problems.length ? "Something needs attention." : "Everything is working."}
        </p>
        <div className="grid grid-cols-3 divide-x divide-line overflow-hidden rounded-lg border border-line bg-paper">
          <Big label="Needs you" value={data.needs_you} note={data.needs_you ? "conversations waiting" : "nothing waiting"} />
          <Big label="Assistant replies (24 h)" value={data.runs_24h} note={active ? `average ${(data.avg_latency_ms / 1000).toFixed(1)} s` : "no replies yet"} />
          <Big label="Problems (24 h)" value={problems.length || "None"} tone={problems.length ? "bad" : "good"} />
        </div>
        {problems.length > 0 && (<><h2 className="mb-2 mt-8 text-[13px] font-semibold text-ink2">Needs attention</h2><List>{problems}</List></>)}
        {active && (<><h2 className="mb-2 mt-8 text-[13px] font-semibold text-ink2">Usage (24 h)</h2>
          <List>{[row("Tokens", tokens.toLocaleString()), row("Cost", data.cost_usd > 0 ? `$${data.cost_usd.toFixed(4)}` : "Free models")]}</List></>)}
        {Object.keys(data.handoffs_by_category_7d).length > 0 && (<><h2 className="mb-2 mt-8 text-[13px] font-semibold text-ink2">Handoffs this week</h2>
          <List>{Object.entries(data.handoffs_by_category_7d).map(([k, v]) => row(REASON[k] ?? k.toLowerCase().replace(/_/g, " "), v))}</List></>)}
      </div>
    </div>
  );
}
