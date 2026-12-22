import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams } from "react-router-dom";

import { api } from "../api";
import { AddressPicker } from "../components/AddressPicker";
import { DeleteDialog } from "../components/DeleteDialog";
import { ListingsMap, type MapListing } from "../components/Map";
import { Button, CheckField, Empty, Field, FormSection, Icon, Input, List, Segmented, Select, Textarea, cx, human } from "../components/ui";
import { DOC_TEMPLATES, LISTING_GUIDE } from "../templates";
import type { Page } from "../types";
import { time } from "../api";

type FieldType = "text" | "number" | "money" | "textarea" | "select" | "tags" | "bool" | "date" | "password" | "address" | "hidden";
interface Field { name: string; label: string; type: FieldType; options?: string[]; help?: string; required?: boolean; section?: string; half?: boolean; rows?: number; placeholder?: string }
interface Config {
  title: string; noun?: string; effect?: string; path: string; columns: [string, string, string?][]; fields: Field[]; impact?: boolean; forget?: boolean; search?: boolean;
}

const PROPERTY = ["APARTMENT", "HOUSE", "TOWNHOUSE", "STUDIO"];
const CONFIGS: Record<string, Config> = {
  leads: {
    title: "Leads", noun: "lead", effect: "Their conversation is hidden and open viewing requests are cancelled. Messages and history are kept.", path: "/leads/", impact: true, forget: true, search: true,
    columns: [["name", "Name"], ["phone_number", "Phone"], ["budget_max", "Budget"], ["is_opted_out", "Messaging"]],
    fields: [
      { name: "phone_number", label: "Phone number", type: "text", required: true, help: "With country code, e.g. +14155550123." },
      { name: "name", label: "Name", type: "text", half: true }, { name: "email", label: "Email", type: "text", half: true },
      { name: "budget_max", label: "Maximum budget ($)", type: "money", half: true },
      { name: "bedrooms_min", label: "Bedrooms (min)", type: "number", half: true },
      { name: "timeline", label: "Timeline", type: "select", options: ["", "ASAP", "ONE_TO_THREE_MONTHS", "THREE_TO_SIX_MONTHS", "BROWSING"] },
    ],
  },
  listings: {
    title: "Listings", noun: "listing", effect: "Its searchable text is removed, so the assistant stops using it. Upcoming viewings and open requests for it are cancelled.", path: "/listings/", impact: true, search: true,
    columns: [["title", "Listing", "address_line"], ["area_name", "Area"], ["price", "Price"], ["status", "Status"]],
    fields: [
      { name: "address_line", label: "Address", type: "address", section: "Location", required: true },
      { name: "city", label: "City", type: "hidden" }, { name: "neighborhood", label: "Area", type: "hidden" },
      { name: "latitude", label: "Latitude", type: "hidden" }, { name: "longitude", label: "Longitude", type: "hidden" },
      { name: "title", label: "Title", type: "text", required: true, section: "The home", placeholder: "e.g. Sunny 2-bed on Elm" },
      { name: "property_type", label: "Type", type: "select", options: PROPERTY, half: true }, { name: "status", label: "Status", type: "select", options: ["AVAILABLE", "UNDER_OFFER", "SOLD"], half: true },
      { name: "bedrooms", label: "Bedrooms", type: "number", required: true, half: true }, { name: "bathrooms", label: "Bathrooms", type: "number", required: true, half: true },
      { name: "price", label: "Price ($)", type: "money", required: true },
      { name: "description", label: "What leads may ask about", type: "textarea", rows: 9, section: "Details", placeholder: LISTING_GUIDE, help: "One fact per line, as a full sentence. Parking, pets, fees, schools, transit, lease terms. Saving makes it searchable for the assistant." },
      { name: "features", label: "Features", type: "tags", help: "Comma separated, e.g. balcony, parking, garden." },
      { name: "access_method", label: "How viewers get in", type: "select", options: ["AGENT_MEETS", "LOCKBOX", "SMART_LOCK", "KEY_PICKUP", "TENANT_OCCUPIED"], section: "Access" },
      { name: "access_info", label: "Shareable instructions", type: "textarea", help: "Safe to tell any lead, e.g. “Meet the agent at the front door.”" },
      { name: "access_secret", label: "Codes and secrets", type: "textarea", help: "Only shared with a lead who has a confirmed booking, or when you allow it." },
    ],
  },
  documents: {
    title: "Knowledge (FAQ, policies, neighbourhoods)", noun: "knowledge entry", effect: "Its searchable chunks are removed, so the assistant stops using it.", path: "/documents/",
    columns: [["title", "Title"], ["kind", "Kind"], ["chunk_count", "Chunks"], ["embedded", "Embedded"]],
    fields: [{ name: "kind", label: "Kind", type: "select", options: ["FAQ", "POLICY", "NEIGHBORHOOD"] }, { name: "title", label: "Title", type: "text", required: true }, { name: "body", label: "Body", type: "textarea", rows: 14, required: true, help: "One fact per line. Saving splits it into searchable chunks." }],
  },
  staff: {
    title: "Team", noun: "teammate", effect: "They can no longer sign in. Their past actions stay in the records.", path: "/staff/", columns: [["name", "Name"], ["email", "Email"]],
    fields: [
      { name: "email", label: "Email (their login)", type: "text", required: true, section: "Account" }, { name: "name", label: "Name", type: "text", required: true },
      { name: "password", label: "Password", type: "password", help: "At least 8 characters. Leave empty to keep the current one." },
      { name: "display_name", label: "Name shown to leads", type: "text", section: "What leads see" },
      { name: "public_phone", label: "Phone", type: "text", half: true }, { name: "public_email", label: "Email", type: "text", half: true },
      { name: "share_contact_with_leads", label: "Bot may share my phone/email with leads", type: "bool" },
    ],
  },
};

type Row = Record<string, unknown> & { id: number };


export function Resources() {
  const { resource, id } = useParams();
  const config = resource ? CONFIGS[resource] : undefined;
  if (!config) return <Navigate to="/" />;
  return id ? <EditPage key={`${resource}/${id}`} config={config} resource={resource!} id={id} /> : <ResourcePage key={resource} config={config} resource={resource!} />;
}

function display(value: unknown, name: string): string {
  if (name === "price" || name === "budget_max") return value == null ? "Not shared" : `$${Math.round(Number(value) / 100).toLocaleString()}`;
  if (name === "is_opted_out") return value ? "Do not message" : "OK";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string" && /^[A-Z_]+$/.test(value)) return human(value);
  return value == null || value === "" ? "-" : String(value);
}

function ResourcePage({ config, resource }: { config: Config; resource: string }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const saved = (location.state as { saved?: string } | null)?.saved;
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [deleting, setDeleting] = useState<Row[] | null>(null);
  const [q, setQ] = useState("");
  const [view, setView] = useState<"list" | "map">("list");
  const rows = useQuery({ queryKey: ["resource", config.path, q], queryFn: () => api<Page<Row>>(`${config.path}${config.search ? `?q=${encodeURIComponent(q)}` : ""}`) });
  const results = rows.data?.results ?? [];
  const allSelected = results.length > 0 && results.every((r) => selected.has(r.id));
  const toggle = (id: number) => setSelected((cur) => { const next = new Set(cur); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  const isListings = config.path === "/listings/";
  return (
    <div className="h-full overflow-auto px-8 py-6">
      <div className={view === "map" ? "mx-auto max-w-6xl" : "mx-auto max-w-4xl"}>
        <div className="mb-4 flex items-center gap-3">
          <h1 className="text-xl font-semibold">{config.title}</h1>
          <div className="ml-auto flex items-center gap-2">
            {isListings && <Segmented label="View" value={view} onChange={setView} options={[{ value: "list", label: "List" }, { value: "map", label: "Map" }]} />}
            {config.search && <Input className="w-56" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />}
            {config.path === "/documents/" && <Button small onClick={async () => { await api("/documents/reindex/", { method: "POST" }); void queryClient.invalidateQueries(); }}>Re-index</Button>}
            <Button variant="primary" onClick={() => navigate(`/${resource}/new`)}>Add</Button>
          </div>
        </div>
        {saved && <p role="status" className="mb-3 rounded border border-line bg-good-soft px-3 py-2 text-[13px] text-good">{saved}</p>}
        {isListings && view === "map" ? (
          results.some((r) => r.latitude != null) ? <ListingsMap listings={results as unknown as MapListing[]} onOpen={(id) => navigate(`/${resource}/${id}`)} />
            : <List><li><Empty title="No pins yet" hint="Listings placed on the map in their form show up here." /></li></List>
        ) : results.length === 0 ? <List><li><Empty title="Nothing here yet" hint="Use Add to create the first one." /></li></List> : (
          <>
            {selected.size > 0 && (
              <div className="mb-2 flex items-center gap-3 rounded-lg border border-line bg-acc-soft px-4 py-2 text-[13px]" role="region" aria-label="Bulk actions">
                <b>{selected.size} selected</b>
                <Button variant="danger" small onClick={() => setDeleting(results.filter((r) => selected.has(r.id)))}><Icon name="trash" className="h-4 w-4" />Delete</Button>
                <Button variant="quiet" small onClick={() => setSelected(new Set())}>Clear</Button>
              </div>
            )}
            <List>
              <li className="flex items-center gap-3 bg-bg px-4 py-2 text-xs font-medium text-ink3">
                <input type="checkbox" aria-label="Select all" className="h-4 w-4 shrink-0 accent-[var(--acc)]" checked={allSelected} onChange={() => setSelected(allSelected ? new Set() : new Set(results.map((r) => r.id)))} />
                <span className="hidden min-w-0 flex-1 grid-cols-[repeat(var(--n),minmax(0,1fr))] gap-4 sm:grid" style={{ "--n": config.columns.length } as React.CSSProperties}>
                  {config.columns.map(([, label]) => <span key={label}>{label}</span>)}
                </span>
                <span className="w-8 shrink-0" />
              </li>
              {results.map((row) => (
                <li key={row.id} className={cx("group flex items-center gap-3 px-4 hover:bg-bg", selected.has(row.id) && "bg-acc-soft hover:bg-acc-soft")}>
                  <input type="checkbox" aria-label={`Select ${display(row[config.columns[0][0]], config.columns[0][0])}`} className="h-4 w-4 shrink-0 accent-[var(--acc)]" checked={selected.has(row.id)} onChange={() => toggle(row.id)} />
                  <button onClick={() => navigate(`/${resource}/${row.id}`)} className="grid min-w-0 flex-1 grid-cols-[repeat(var(--n),minmax(0,1fr))] gap-4 py-3 text-left" style={{ "--n": config.columns.length } as React.CSSProperties}>
                    {config.columns.map(([name, label, sub], i) => (
                      <span key={label} className="min-w-0">
                        <span className={i === 0 ? "block truncate font-medium" : "block truncate text-ink2"}>{display(row[name], name)}</span>
                        {sub && <span className="block truncate text-[13px] text-ink3">{display(row[sub], sub)}</span>}
                      </span>
                    ))}
                  </button>
                  <button aria-label={`Delete ${display(row[config.columns[0][0]], config.columns[0][0])}`} title="Delete" onClick={() => setDeleting([row])} className="flex h-8 w-8 shrink-0 items-center justify-center rounded text-ink3 hover:bg-bad-soft hover:text-bad"><Icon name="trash" /></button>
                </li>
              ))}
            </List>
          </>
        )}
      </div>
      {deleting && <DeleteDialog noun={config.noun ?? "item"} path={config.path} hasImpact={Boolean(config.impact)} note={config.effect} targets={deleting.map((r) => ({ id: r.id, label: display(r[config.columns[0][0]], config.columns[0][0]) }))} onClose={() => setDeleting(null)} onDone={() => { setDeleting(null); setSelected(new Set()); void queryClient.invalidateQueries(); }} />}
    </div>
  );
}

interface Showing { id: number; listing: number; starts_at: string; ends_at: string; viewing_type: string; capacity: number; booked: number; host_name: string }
const NO_SHOWING = { starts_at: "", hours: "2", capacity: "10" };

function initial(config: Config, row: Row | null): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  for (const f of config.fields) {
    const stored = row?.[f.name];
    if (f.type === "money") values[f.name] = stored ? Number(stored) / 100 : "";
    else if (f.type === "tags") values[f.name] = ((stored as string[]) ?? []).join(", ");
    else if (f.type === "bool") values[f.name] = stored ?? false;
    else if (f.name === "latitude" || f.name === "longitude") values[f.name] = stored ?? null;
    else if (f.type === "select") values[f.name] = stored ?? f.options?.[0] ?? "";
    else values[f.name] = stored ?? "";
  }
  return values;
}

function toBody(config: Config, values: Record<string, unknown>): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  for (const f of config.fields) {
    const v = values[f.name];
    if (f.type === "password" && !v) continue;
    if (f.name === "neighborhood" && !v) continue;
    body[f.name] = f.type === "money" ? (v === "" ? null : Math.round(Number(v) * 100)) : f.type === "number" ? (v === "" ? null : Number(v)) : f.type === "tags" ? String(v).split(",").map((x) => x.trim()).filter(Boolean) : v;
  }
  return body;
}

function EditPage({ config, resource, id }: { config: Config; resource: string; id: string }) {
  const isNew = id === "new";
  const row = useQuery({ queryKey: ["row", config.path, id], queryFn: () => api<Row>(`${config.path}${id}/`), enabled: !isNew });
  if (!isNew && row.isLoading) return <div className="p-8 text-[13px] text-ink3">Loading…</div>;
  if (!isNew && !row.data) return <div className="p-8"><Empty title="Not found" hint="It may have been deleted." /><p className="text-center"><Link className="text-acc underline" to={`/${resource}`}>Back to {config.title.replace(/ \(.*/, "").toLowerCase()}</Link></p></div>;
  return <EditForm config={config} resource={resource} row={isNew ? null : row.data!} />;
}

function EditForm({ config, resource, row }: { config: Config; resource: string; row: Row | null }) {
  const navigate = useNavigate();
  const onClose = () => navigate(`/${resource}`);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const queryClient = useQueryClient();
  const isListing = config.path === "/listings/";
  const [values, setValues] = useState<Record<string, unknown>>(() => initial(config, row));
  const [baseline] = useState(() => JSON.stringify(initial(config, row)));
  const [showing, setShowing] = useState(NO_SHOWING);
  const [error, setError] = useState("");
  const [removing, setRemoving] = useState(false);
  const set = (patch: Record<string, unknown>) => {
    setValues((v) => ({ ...v, ...patch }));
    setFieldErrors((errs) => {
      if (!Object.keys(errs).length) return errs;
      const next = { ...errs };
      for (const k of Object.keys(patch)) delete next[k === "city" || k === "latitude" ? "address_line" : k];
      return next;
    });
  };
  const upcoming = useQuery({ queryKey: ["viewings", "listing", row?.id], queryFn: () => api<Page<Showing>>(`/viewings/?upcoming=1&listing=${row!.id}`), enabled: Boolean(isListing && row) });
  const dirty = JSON.stringify(values) !== baseline || Boolean(showing.starts_at);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  const leave = () => { if (!dirty || confirm("Discard your changes?")) onClose(); };
  const showErrors = (e: unknown) => {
    const body = (e as { body?: unknown }).body;
    const next: Record<string, string> = {};
    let general = "";
    if (body && typeof body === "object" && !Array.isArray(body)) {
      for (const [k, v] of Object.entries(body as Record<string, unknown>)) {
        const text = Array.isArray(v) ? v.join(" ") : String(v);
        if (config.fields.some((f) => f.name === k)) next[k === "latitude" || k === "longitude" || k === "city" ? "address_line" : k] = text; else general += `${text} `;
      }
    } else general = (e as Error).message;
    setFieldErrors(next);
    setError(general.trim());
    if (Object.keys(next).length) requestAnimationFrame(() => document.querySelector("[data-invalid]")?.scrollIntoView({ block: "center", behavior: "smooth" }));
  };
  const submit = () => {
    const missing: Record<string, string> = {};
    for (const f of config.fields) {
      if (!f.required || f.type === "hidden" || f.type === "password") continue;
      const v = f.type === "address" ? values.address_line && values.city : values[f.name];
      if (v === "" || v == null || v === false || v === 0 && f.type !== "number") missing[f.type === "address" ? "address_line" : f.name] = f.type === "address" ? "Search for the address, click the map, or fill in the street and city." : "Required.";
    }
    setFieldErrors(missing);
    if (Object.keys(missing).length) { setError(""); requestAnimationFrame(() => document.querySelector("[data-invalid]")?.scrollIntoView({ block: "center", behavior: "smooth" })); return; }
    setError("");
    save.mutate();
  };
  const save = useMutation({
    mutationFn: async () => {
      const body = toBody(config, values);
      if (isListing && !body.latitude) { body.latitude = null; body.longitude = null; }
      const saved = row ? await api<Row>(`${config.path}${row.id}/`, { method: "PATCH", body }) : await api<Row>(config.path, { method: "POST", body });
      if (isListing && showing.starts_at) {
        const start = new Date(showing.starts_at);
        try {
          await api("/viewings/", { method: "POST", body: { listing: saved.id, starts_at: start.toISOString(), ends_at: new Date(start.getTime() + Number(showing.hours) * 3_600_000).toISOString(), capacity: Number(showing.capacity), host: null } });
        } catch (e) {
          throw new Error(`The listing was saved, but the open house was not: ${JSON.stringify((e as { body?: unknown }).body ?? (e as Error).message)}`);
        }
      }
      return saved;
    },
    onSuccess: () => { void queryClient.invalidateQueries(); navigate(`/${resource}`, { state: { saved: `${row ? "Saved" : "Added"} ${config.noun ?? "item"}.` } }); },
    onError: (e) => { void queryClient.invalidateQueries(); showErrors(e); },
  });
  const [blockReason, setBlockReason] = useState("");
  const forget = useMutation({ mutationFn: () => api(`${config.path}${row!.id}/forget/`, { method: "POST" }), onSuccess: () => { void queryClient.invalidateQueries(); onClose(); } });
  const optedOut = Boolean(row?.is_opted_out);
  const doNotMessage = useMutation({
    mutationFn: (blocked: boolean) => api(`${config.path}${row!.id}/do-not-message/`, { method: "POST", body: { blocked, reason: blockReason } }),
    onSuccess: () => { setBlockReason(""); void queryClient.invalidateQueries(); onClose(); },
  });
  const mine = upcoming.data?.results ?? [];
  const cancelShowing = useMutation({ mutationFn: (id: number) => api(`/viewings/${id}/`, { method: "DELETE" }), onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["viewings"] }) });

  const control = (f: Field) => {
    const value = values[f.name];
    const err = fieldErrors[f.name];
    if (f.type === "address") return <div key="addr" data-invalid={err ? "" : undefined}><AddressPicker error={err} value={{ address_line: String(values.address_line ?? ""), city: String(values.city ?? ""), neighborhood: String(values.neighborhood ?? ""), latitude: (values.latitude as number | null) ?? null, longitude: (values.longitude as number | null) ?? null }} onChange={(p) => { set(p); if (!values.title && p.address_line) set({ title: p.address_line }); }} /></div>;
    if (f.type === "bool") return <CheckField key={f.name} label={f.label} hint={f.help} checked={Boolean(value)} onChange={(v) => set({ [f.name]: v })} />;
    const input = f.type === "textarea" ? <Textarea rows={f.rows ?? 3} placeholder={f.placeholder} value={String(value ?? "")} onChange={(e) => set({ [f.name]: e.target.value })} />
      : f.type === "select" ? <Select value={String(value ?? "")} onChange={(e) => set({ [f.name]: e.target.value })}>{f.options?.map((o) => <option key={o} value={o}>{o ? human(o) : "None"}</option>)}</Select>
        : <Input type={f.type === "number" || f.type === "money" ? "number" : f.type === "password" ? "password" : "text"} min={f.type === "number" || f.type === "money" ? 0 : undefined} placeholder={f.placeholder} value={String(value ?? "")} onChange={(e) => set({ [f.name]: e.target.value })} />;
    return <div key={f.name} data-invalid={err ? "" : undefined}><Field label={f.label + (f.required ? " *" : "")} hint={f.help} error={err}>{input}</Field></div>;
  };

  // group visible fields into sections; consecutive `half` fields share a row
  const groups: { title?: string; items: Field[][] }[] = [];
  for (const f of config.fields.filter((x) => x.type !== "hidden")) {
    if (f.section || !groups.length) groups.push({ title: f.section, items: [] });
    const g = groups[groups.length - 1];
    const last = g.items[g.items.length - 1];
    if (f.half && last && last.length === 1 && last[0].half) last.push(f); else g.items.push([f]);
  }
  const body = groups.map((g, i) => {
    const inner = g.items.map((pair) => pair.length === 2 ? <div key={pair[0].name} className="grid grid-cols-2 gap-3">{pair.map(control)}</div> : control(pair[0]));
    return g.title ? <FormSection key={i} title={g.title}>{inner}</FormSection> : <div key={i}>{inner}</div>;
  });

  const noun = config.noun ?? "item";
  const listTitle = config.title.replace(/ \(.*/, "");
  const heading = row ? String(row.title ?? row.name ?? row.email ?? row.phone_number ?? `Edit ${noun}`) || `Edit ${noun}` : `New ${noun}`;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="scroll-thin min-h-0 flex-1 overflow-auto px-8 pb-6 pt-6">
        <div className="mx-auto max-w-2xl">
          <nav aria-label="Breadcrumb" className="mb-1 text-[13px]"><button type="button" onClick={leave} className="inline-flex items-center gap-1 text-ink3 hover:text-ink"><Icon name="chevron" className="h-3.5 w-3.5 rotate-180" />{listTitle}</button></nav>
          <h1 className="mb-6 text-xl font-semibold">{heading}</h1>
          {config.path === "/documents/" && !row && (
            <div className="mb-5 flex flex-wrap items-center gap-2 rounded-lg border border-line bg-paper px-4 py-3 text-[13px] text-ink2">Start from a template:
              {Object.entries(DOC_TEMPLATES).map(([key, t]) => <Button key={key} small type="button" onClick={() => set({ kind: t.kind, title: t.title, body: t.body })}>{human(t.kind)}</Button>)}
            </div>
          )}
          <form onSubmit={(e) => { e.preventDefault(); submit(); }} noValidate>
            {body}
            {isListing && (
              <FormSection title="Showings">
                {row && (mine.length ? (
                  <ul className="mb-4 divide-y divide-line overflow-hidden rounded border border-line text-[13px]">
                    {mine.map((v) => (
                      <li key={v.id} className="flex items-center justify-between gap-3 px-3 py-2">
                        <span><b>{time(v.starts_at)}</b> <span className="text-ink3">· {human(v.viewing_type)}{v.viewing_type === "OPEN_HOUSE" ? `, ${v.booked}/${v.capacity} booked` : ""}{v.host_name ? ` · ${v.host_name}` : ""}</span></span>
                        <button type="button" className="text-xs text-ink3 underline hover:text-bad" onClick={() => confirm("Cancel this showing? Booked leads are not auto-messaged.") && cancelShowing.mutate(v.id)}>Cancel</button>
                      </li>
                    ))}
                  </ul>
                ) : <p className="mb-4 text-[13px] text-ink3">No upcoming showings.</p>)}
                <Field label="Add an open house" hint="Pick a start time to add one when you save. Private viewings are arranged from the inbox."><Input type="datetime-local" value={showing.starts_at} onChange={(e) => setShowing({ ...showing, starts_at: e.target.value })} /></Field>
                {showing.starts_at && <div className="grid grid-cols-2 gap-3">
                  <Field label="Length (hours)"><Input type="number" min="1" value={showing.hours} onChange={(e) => setShowing({ ...showing, hours: e.target.value })} /></Field>
                  <Field label="Capacity"><Input type="number" min="1" value={showing.capacity} onChange={(e) => setShowing({ ...showing, capacity: e.target.value })} /></Field>
                </div>}
              </FormSection>
            )}
          </form>
          {row && resource === "leads" && (
            <section className="mt-10 rounded-lg border border-line p-4" aria-label="Messaging consent">
              <h2 className="text-[13px] font-semibold text-ink">{optedOut ? "Do not message: on" : "Do not message"}</h2>
              <p className="mt-1 text-[13px] text-ink2">
                {optedOut
                  ? "Nothing is sent to this person, by the assistant or by staff. Their messages are still kept and shown."
                  : "Use this when someone tells you they don't want to be contacted. Nothing will be sent to them, and removal notices skip them. It is recorded with your name."}
              </p>
              {!optedOut && <div className="mt-3 max-w-md"><Input placeholder="Reason (optional), e.g. asked by phone" value={blockReason} onChange={(e) => setBlockReason(e.target.value)} /></div>}
              <div className="mt-3">
                {optedOut
                  ? <Button small onClick={() => confirm("Allow messages to this person again? They have not opted back in themselves. Only do this if they asked you to.") && doNotMessage.mutate(false)}>Allow messages again…</Button>
                  : <Button small onClick={() => confirm("Stop all messages to this person?") && doNotMessage.mutate(true)}>Do not message…</Button>}
              </div>
            </section>
          )}
          {row && (
            <section className="mt-10 rounded-lg border border-line p-4" aria-label="Danger zone">
              <h2 className="text-[13px] font-semibold text-bad">Delete this {noun}</h2>
              <p className="mt-1 text-[13px] text-ink2">It is hidden, and history is kept. {config.effect}</p>
              <div className="mt-3 flex gap-2">
                <Button variant="danger" small onClick={() => setRemoving(true)}><Icon name="trash" className="h-4 w-4" />Delete…</Button>
                {config.forget && <Button small onClick={() => confirm("Erase all personal data for this lead? Their bookings are cancelled and they are not messaged. This cannot be undone.") && forget.mutate()}>Erase personal data</Button>}
              </div>
            </section>
          )}
          {row && removing && <DeleteDialog noun={noun} path={config.path} hasImpact={Boolean(config.impact)} note={config.effect} targets={[{ id: row.id, label: heading }]} onClose={() => setRemoving(false)} onDone={() => { void queryClient.invalidateQueries(); navigate(`/${resource}`); }} />}
        </div>
      </div>
      <div className="border-t border-line bg-paper px-8 py-3">
        <div className="mx-auto flex max-w-2xl items-center gap-3">
          <span className="mr-auto min-w-0 truncate text-[13px]">
            {error ? <span role="alert" className="text-bad">{error}</span> : Object.keys(fieldErrors).length ? <span role="alert" className="text-bad">Fix the highlighted fields.</span> : dirty ? <span className="text-ink3"><span className="mr-1.5 inline-block h-1.5 w-1.5 rounded-full bg-warn align-middle" />Unsaved changes</span> : null}
          </span>
          <Button variant="quiet" onClick={leave}>Cancel</Button>
          <Button variant="primary" disabled={save.isPending} onClick={submit}>{save.isPending ? "Saving…" : row ? "Save changes" : `Add ${noun}`}</Button>
        </div>
      </div>
    </div>
  );
}
