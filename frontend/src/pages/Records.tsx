import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, time } from "../api";
import { Button, Empty, List, Segmented, Tag, statusTone } from "../components/ui";
import type { Page } from "../types";

type Tab = "audit" | "runs" | "events";
type Row = Record<string, unknown>;

export function Records() {
  const [tab, setTab] = useState<Tab>("audit");
  const queryClient = useQueryClient();
  const audit = useQuery({ queryKey: ["audit"], queryFn: () => api<Page<Row>>("/audit/"), enabled: tab === "audit" });
  const runs = useQuery({ queryKey: ["runs-failed"], queryFn: () => api<Page<Row>>("/runs/?failed=1"), enabled: tab === "runs" });
  const events = useQuery({ queryKey: ["events-dead"], queryFn: () => api<Page<Row>>("/events/?status=DEAD"), enabled: tab === "events" });
  const replay = useMutation({ mutationFn: () => api("/events/replay/", { method: "POST", body: {} }), onSuccess: () => void queryClient.invalidateQueries() });
  return (
    <div className="h-full overflow-auto px-8 py-6">
      <div className="mx-auto max-w-3xl">
        <h1 className="mb-1 text-xl font-semibold">Records</h1>
        <p className="mb-4 text-[13px] text-ink3">Read-only on purpose: editing history would falsify the audit trail.</p>
        <div className="mb-4 flex items-center justify-between">
          <Segmented<Tab> label="Records" value={tab} onChange={setTab} options={[{ value: "audit", label: "Who changed what" }, { value: "runs", label: "Failed replies" }, { value: "events", label: "Lost messages" }]} />
          {tab === "events" && <Button small onClick={() => replay.mutate()}>Replay all</Button>}
        </div>
        <List>
          {tab === "audit" && (audit.data?.results.length ? audit.data.results.map((a) => (
            <li key={String(a.id)} className="px-4 py-2.5 text-[13px]"><b>{String(a.staff_name || "System")}</b> {String(a.action).toLowerCase()}d {String(a.model)} <span className="text-ink3">#{String(a.object_id)} · {time(String(a.created_at))}</span></li>)) : <li><Empty title="No changes yet" /></li>)}
          {tab === "runs" && (runs.data?.results.length ? runs.data.results.map((r) => (
            <li key={String(r.id)} className="px-4 py-2.5 text-[13px]"><Tag tone={statusTone(String(r.outcome))}>{String(r.outcome).toLowerCase().replace(/_/g, " ")}</Tag> <span className="text-ink3">{String(r.error_code) || String(r.error).slice(0, 140)}</span></li>)) : <li><Empty title="No failed replies" /></li>)}
          {tab === "events" && (events.data?.results.length ? events.data.results.map((e) => (
            <li key={String(e.id)} className="px-4 py-2.5 text-[13px]"><b>{String(e.provider_event_id)}</b> <span className="text-bad">{String(e.last_error).slice(0, 120)}</span></li>)) : <li><Empty title="Nothing lost" hint="Every received message was processed." /></li>)}
        </List>
      </div>
    </div>
  );
}
