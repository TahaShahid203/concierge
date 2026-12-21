import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, time } from "../api";
import { Button, Drawer, Empty, Field, Input, List, Section, Select, Tag, human } from "../components/ui";
import type { Page, ViewingRequest } from "../types";
import { OfferForm } from "./Inbox";

interface Viewing { id: number; listing_ref: string; listing_title: string; viewing_type: string; starts_at: string; capacity: number; booked: number; host_name: string }

export default function Viewings() {
  const queryClient = useQueryClient();
  const viewings = useQuery({ queryKey: ["viewings"], queryFn: () => api<Page<Viewing>>("/viewings/?upcoming=1") });
  const waiting = useQuery({ queryKey: ["viewing-requests", "AWAITING_STAFF"], queryFn: () => api<Page<ViewingRequest>>("/viewing-requests/?status=AWAITING_STAFF") });
  const [offering, setOffering] = useState<ViewingRequest | null>(null);
  const [creating, setCreating] = useState(false);
  const cancel = useMutation({ mutationFn: (id: number) => api(`/viewings/${id}/`, { method: "DELETE" }), onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["viewings"] }) });
  return (
    <div className="h-full overflow-auto px-8 py-6">
      <div className="mx-auto max-w-3xl">
        <div className="mb-6 flex items-center"><h1 className="text-xl font-semibold">Viewings</h1><Button className="ml-auto" variant="primary" onClick={() => setCreating(true)}>New open house</Button></div>
        <Section title="Waiting for times">
          {waiting.data?.results.length ? (
            <List>{waiting.data.results.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-3 px-4 py-3">
                <span><b>{r.lead_name || "A lead"}</b> wants {r.listing_title}{r.lead_preference && <span className="text-ink3"> · “{r.lead_preference}”</span>}{r.overdue && <> <Tag tone="warn">overdue</Tag></>}</span>
                <Button variant="primary" small onClick={() => setOffering(r)}>Offer times</Button>
              </li>))}</List>
          ) : <List><li><Empty title="Nobody is waiting" /></li></List>}
        </Section>
        <Section title="Upcoming">
          {viewings.data?.results.length ? (
            <List>{viewings.data.results.map((v) => (
              <li key={v.id} className="flex items-center justify-between gap-3 px-4 py-3">
                <span><b>{time(v.starts_at)}</b> · {v.listing_title} <span className="text-ink3">· {human(v.viewing_type)}{v.viewing_type === "OPEN_HOUSE" ? `, ${v.booked}/${v.capacity} booked` : ""}{v.host_name ? ` · ${v.host_name}` : ""}</span></span>
                <button className="text-xs text-ink3 underline hover:text-bad" onClick={() => confirm("Cancel this? Booked leads are not auto-messaged.") && cancel.mutate(v.id)}>Cancel</button>
              </li>))}</List>
          ) : <List><li><Empty title="Nothing scheduled" /></li></List>}
        </Section>
      </div>
      {offering && <OfferForm request={offering} onClose={() => setOffering(null)} />}
      {creating && <OpenHouseDrawer onClose={() => setCreating(false)} />}
    </div>
  );
}

function OpenHouseDrawer({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const listings = useQuery({ queryKey: ["listings-all"], queryFn: () => api<Page<{ id: number; ref: string; title: string }>>("/listings/") });
  const staff = useQuery({ queryKey: ["staff"], queryFn: () => api<Page<{ id: number; name: string }>>("/staff/") });
  const [form, setForm] = useState({ listing: "", starts_at: "", hours: "2", capacity: "10", host: "" });
  const [error, setError] = useState("");
  const create = useMutation({
    mutationFn: () => {
      const start = new Date(form.starts_at);
      return api("/viewings/", { method: "POST", body: { listing: Number(form.listing), starts_at: start.toISOString(), ends_at: new Date(start.getTime() + Number(form.hours) * 3_600_000).toISOString(), capacity: Number(form.capacity), host: form.host ? Number(form.host) : null } });
    },
    onSuccess: () => { void queryClient.invalidateQueries({ queryKey: ["viewings"] }); onClose(); },
    onError: (e) => setError((e as Error).message),
  });
  return (
    <Drawer title="New open house" onClose={onClose} footer={<><Button variant="quiet" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!form.listing || !form.starts_at} onClick={() => create.mutate()}>Create</Button></>}>
      <Field label="Listing"><Select value={form.listing} onChange={(e) => setForm({ ...form, listing: e.target.value })}><option value="">Choose…</option>{listings.data?.results.map((l) => <option key={l.id} value={l.id}>{l.title}</option>)}</Select></Field>
      <Field label="Starts"><Input type="datetime-local" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Length (hours)"><Input type="number" min="1" value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} /></Field>
        <Field label="Capacity"><Input type="number" min="1" value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} /></Field>
      </div>
      <Field label="Host" hint="A host can only be in one place at a time."><Select value={form.host} onChange={(e) => setForm({ ...form, host: e.target.value })}><option value="">No host</option>{staff.data?.results.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
      {error && <p role="alert" className="text-[13px] text-bad">{error}</p>}
    </Drawer>
  );
}
