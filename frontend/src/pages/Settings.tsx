import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api, time } from "../api";
import { Button, Field, Input, Textarea } from "../components/ui";
import { forgetDeleteChoices } from "../components/DeleteDialog";

interface Settings { agency_name: string; tone: string; timezone: string; business_hours: Record<string, string[]>; handoff_due_minutes: number; viewing_staff_due_minutes: number; updated_at: string }

export default function Settings() {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api<Settings>("/settings/") });
  const [form, setForm] = useState<Settings | null>(null);
  const [hours, setHours] = useState("");
  const [msg, setMsg] = useState("");
  useEffect(() => { if (settings.data) { setForm(settings.data); setHours(JSON.stringify(settings.data.business_hours, null, 2)); } }, [settings.data]);
  const save = useMutation({
    mutationFn: () => api("/settings/", { method: "PUT", body: { ...form, business_hours: JSON.parse(hours) } }),
    onSuccess: () => { setMsg("Saved."); void queryClient.invalidateQueries({ queryKey: ["settings"] }); },
    onError: (e) => setMsg((e as Error).message),
  });
  if (!form) return null;
  return (
    <div className="h-full overflow-auto px-8 py-6">
      <div className="mx-auto max-w-xl">
        <h1 className="mb-5 text-xl font-semibold">Settings</h1>
        <Field label="Agency name" hint="Used when the assistant introduces itself."><Input value={form.agency_name} onChange={(e) => setForm({ ...form, agency_name: e.target.value })} /></Field>
        <Field label="Tone" hint="How the assistant should sound."><Input value={form.tone} onChange={(e) => setForm({ ...form, tone: e.target.value })} /></Field>
        <Field label="Timezone"><Input value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} /></Field>
        <Field label="Business hours" hint="Outside these hours, a handoff tells the lead the team is offline."><Textarea rows={7} className="font-mono text-[13px]" value={hours} onChange={(e) => setHours(e.target.value)} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Reply to handoffs within (min)"><Input type="number" value={form.handoff_due_minutes} onChange={(e) => setForm({ ...form, handoff_due_minutes: Number(e.target.value) })} /></Field>
          <Field label="Offer viewing times within (min)"><Input type="number" value={form.viewing_staff_due_minutes} onChange={(e) => setForm({ ...form, viewing_staff_due_minutes: Number(e.target.value) })} /></Field>
        </div>
        <div className="flex items-center gap-3"><Button variant="primary" onClick={() => save.mutate()}>Save</Button><span className="text-[13px] text-ink3">{msg || `Last changed ${time(form.updated_at)}`}</span></div>
        <div className="mt-8 border-t border-line pt-4">
          <h2 className="mb-1 text-[13px] font-semibold text-ink2">This browser</h2>
          <p className="mb-2 text-xs text-ink3">If you ticked &ldquo;Don&rsquo;t ask me again&rdquo; on a delete, this brings the confirmation back.</p>
          <Button small onClick={() => { forgetDeleteChoices(); setMsg("Delete confirmations are back on."); }}>Ask before deleting again</Button>
        </div>
      </div>
    </div>
  );
}
