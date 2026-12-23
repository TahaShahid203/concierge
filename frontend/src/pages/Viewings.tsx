import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { api, time } from "../api";
import { Button, Empty, Field, Icon, Input, List, Section, Select, Tag, human } from "../components/ui";
import type { Page, ViewingRequest } from "../types";
import { OfferForm } from "./Inbox";
import { DeleteDialog } from "../components/DeleteDialog";

interface Viewing { id: number; listing_ref: string; listing_title: string; viewing_type: string; starts_at: string; capacity: number; booked: number; host_name: string }

export default function Viewings() {
  const queryClient = useQueryClient();
  const viewings = useQuery({ queryKey: ["viewings"], queryFn: () => api<Page<Viewing>>("/viewings/?upcoming=1") });
  const waiting = useQuery({ queryKey: ["viewing-requests", "AWAITING_STAFF"], queryFn: () => api<Page<ViewingRequest>>("/viewing-requests/?status=AWAITING_STAFF") });
  const [offering, setOffering] = useState<ViewingRequest | null>(null);
  const navigate = useNavigate();
  const [cancelling, setCancelling] = useState<Viewing | null>(null);
  return (
    <div className="h-full overflow-auto px-8 py-6">
      <div className="mx-auto max-w-3xl">
        <div className="mb-6 flex items-center"><h1 className="text-xl font-semibold">Viewings</h1><Button className="ml-auto" variant="primary" onClick={() => navigate("/viewings/new")}>New open house</Button></div>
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
                <button className="text-xs text-ink3 underline hover:text-bad" onClick={() => setCancelling(v)}>Cancel</button>
              </li>))}</List>
          ) : <List><li><Empty title="Nothing scheduled" /></li></List>}
        </Section>
      </div>
      {cancelling && <DeleteDialog cancel noun="viewing" path="/viewings/" hasImpact targets={[{ id: cancelling.id, label: `${time(cancelling.starts_at)} · ${cancelling.listing_title}` }]} onClose={() => setCancelling(null)} onDone={() => { setCancelling(null); void queryClient.invalidateQueries(); }} />}
      {offering && <OfferForm request={offering} onClose={() => setOffering(null)} />}
    </div>
  );
}

export function NewOpenHouse() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const listings = useQuery({ queryKey: ["listings-all"], queryFn: () => api<Page<{ id: number; ref: string; title: string }>>("/listings/") });
  const staff = useQuery({ queryKey: ["staff"], queryFn: () => api<Page<{ id: number; name: string }>>("/staff/") });
  const [form, setForm] = useState({ listing: "", starts_at: "", hours: "2", capacity: "10", host: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const dirty = Boolean(form.listing || form.starts_at);
  const back = () => { if (!dirty || confirm("Discard your changes?")) navigate("/viewings"); };
  const create = useMutation({
    mutationFn: () => {
      const start = new Date(form.starts_at);
      return api("/viewings/", { method: "POST", body: { listing: Number(form.listing), starts_at: start.toISOString(), ends_at: new Date(start.getTime() + Number(form.hours) * 3_600_000).toISOString(), capacity: Number(form.capacity), host: form.host ? Number(form.host) : null } });
    },
    onSuccess: () => { void queryClient.invalidateQueries({ queryKey: ["viewings"] }); navigate("/viewings"); },
    onError: (e) => { const body = (e as { body?: Record<string, unknown> }).body; setError(body && typeof body === "object" ? Object.values(body).flat().join(" ") : (e as Error).message); },
  });
  const submit = () => {
    const next: Record<string, string> = {};
    if (!form.listing) next.listing = "Choose a listing.";
    if (!form.starts_at) next.starts_at = "Pick a start time.";
    setErrors(next); setError("");
    if (!Object.keys(next).length) create.mutate();
  };
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="scroll-thin min-h-0 flex-1 overflow-auto px-8 pb-6 pt-6">
        <div className="mx-auto max-w-2xl">
          <nav aria-label="Breadcrumb" className="mb-1 text-[13px]"><button type="button" onClick={back} className="inline-flex items-center gap-1 text-ink3 hover:text-ink"><Icon name="chevron" className="h-3.5 w-3.5 rotate-180" />Viewings</button></nav>
          <h1 className="mb-6 text-xl font-semibold">New open house</h1>
          <form onSubmit={(e) => { e.preventDefault(); submit(); }} noValidate>
            <Field label="Listing *" error={errors.listing}><Select value={form.listing} onChange={(e) => setForm({ ...form, listing: e.target.value })}><option value="">Choose…</option>{listings.data?.results.map((l) => <option key={l.id} value={l.id}>{l.title}</option>)}</Select></Field>
            <Field label="Starts *" error={errors.starts_at}><Input type="datetime-local" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Length (hours)"><Input type="number" min="1" value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} /></Field>
              <Field label="Capacity" hint="How many leads can book."><Input type="number" min="1" value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} /></Field>
            </div>
            <Field label="Host" hint="A host can only be in one place at a time."><Select value={form.host} onChange={(e) => setForm({ ...form, host: e.target.value })}><option value="">No host</option>{staff.data?.results.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
          </form>
        </div>
      </div>
      <div className="border-t border-line bg-paper px-8 py-3">
        <div className="mx-auto flex max-w-2xl items-center gap-3">
          <span className="mr-auto text-[13px]">{error ? <span role="alert" className="text-bad">{error}</span> : dirty ? <span className="text-ink3"><span className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-warn align-middle" />Unsaved changes</span> : null}</span>
          <Button variant="quiet" onClick={back}>Cancel</Button>
          <Button variant="primary" disabled={create.isPending} onClick={submit}>{create.isPending ? "Creating…" : "Create open house"}</Button>
        </div>
      </div>
    </div>
  );
}
