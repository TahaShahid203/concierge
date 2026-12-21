import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Navigate, useParams } from "react-router-dom";

import { api } from "../api";
import { Button, Drawer, Empty, Field, Input, List, Select, Textarea, human } from "../components/ui";
import type { Page } from "../types";

type FieldType = "text" | "number" | "money" | "textarea" | "select" | "tags" | "bool" | "date" | "password";
interface Field { name: string; label: string; type: FieldType; options?: string[]; help?: string; required?: boolean; optionsFrom?: "areas" }
interface Config {
  title: string; path: string; columns: [string, string, string?][]; fields: Field[]; impact?: boolean; forget?: boolean; search?: boolean;
}

const PROPERTY = ["APARTMENT", "HOUSE", "TOWNHOUSE", "STUDIO"];
const CONFIGS: Record<string, Config> = {
  leads: {
    title: "Leads", path: "/leads/", impact: true, forget: true, search: true,
    columns: [["name", "Name"], ["phone_number", "Phone"], ["budget_max", "Budget"]],
    fields: [
      { name: "phone_number", label: "Phone number", type: "text", required: true, help: "E.164 format, e.g. +14155550123." },
      { name: "name", label: "Name", type: "text" }, { name: "email", label: "Email", type: "text" },
      { name: "budget_max", label: "Maximum budget", type: "money", help: "In dollars; stored in cents." },
      { name: "bedrooms_min", label: "Bedrooms (min)", type: "number" },
      { name: "timeline", label: "Timeline", type: "select", options: ["", "ASAP", "ONE_TO_THREE_MONTHS", "THREE_TO_SIX_MONTHS", "BROWSING"] },
    ],
  },
  listings: {
    title: "Listings", path: "/listings/", impact: true, search: true,
    columns: [["title", "Listing", "address_line"], ["area_name", "Area"], ["price", "Price"], ["status", "Status"]],
    fields: [
      { name: "ref", label: "Ref", type: "text", required: true, help: "Human code such as ML-0016." }, { name: "title", label: "Title", type: "text", required: true },
      { name: "address_line", label: "Address", type: "text", required: true }, { name: "area", label: "Area", type: "select", optionsFrom: "areas", required: true },
      { name: "city", label: "City", type: "text", required: true }, { name: "property_type", label: "Type", type: "select", options: PROPERTY },
      { name: "bedrooms", label: "Bedrooms", type: "number", required: true }, { name: "bathrooms", label: "Bathrooms", type: "number", required: true },
      { name: "price", label: "Price", type: "money", required: true, help: "In dollars; stored in cents." },
      { name: "status", label: "Status", type: "select", options: ["AVAILABLE", "UNDER_OFFER", "SOLD"] },
      { name: "description", label: "Description", type: "textarea", help: "Searchable prose. Saving re-indexes it." },
      { name: "features", label: "Features", type: "tags", help: "Comma separated." },
      { name: "access_method", label: "Access method", type: "select", options: ["AGENT_MEETS", "LOCKBOX", "SMART_LOCK", "KEY_PICKUP", "TENANT_OCCUPIED"] },
      { name: "access_info", label: "Access info (shareable)", type: "textarea" },
      { name: "access_secret", label: "Access secret", type: "textarea", help: "Codes. Only shared with a lead who has a confirmed booking, or when you explicitly allow it." },
    ],
  },
  areas: { title: "Areas", path: "/areas/", columns: [["name", "Name"], ["slug", "Slug"]], fields: [{ name: "name", label: "Name", type: "text", required: true }, { name: "slug", label: "Slug", type: "text", required: true }] },
  documents: {
    title: "Documents (FAQ, policies, neighbourhoods)", path: "/documents/",
    columns: [["title", "Title"], ["kind", "Kind"], ["chunk_count", "Chunks"], ["embedded", "Embedded"]],
    fields: [{ name: "kind", label: "Kind", type: "select", options: ["FAQ", "POLICY", "NEIGHBORHOOD"] }, { name: "title", label: "Title", type: "text", required: true }, { name: "body", label: "Body", type: "textarea", required: true, help: "Saving splits and embeds it for search." }],
  },
  staff: {
    title: "Staff", path: "/staff/", columns: [["name", "Name"], ["email", "Email"]],
    fields: [
      { name: "email", label: "Email", type: "text", required: true }, { name: "name", label: "Name", type: "text", required: true },
      { name: "display_name", label: "Display name", type: "text" }, { name: "public_phone", label: "Public phone", type: "text" },
      { name: "public_email", label: "Public email", type: "text" },
      { name: "share_contact_with_leads", label: "Bot may share my phone/email with leads", type: "bool", help: "Off by default." },
      { name: "password", label: "Password", type: "password", help: "Leave empty to keep the current one." },
    ],
  },
};

type Row = Record<string, unknown> & { id: number };

export function Resources() {
  const { resource } = useParams();
  const config = resource ? CONFIGS[resource] : undefined;
  if (!config) return <Navigate to="/" />;
  return <ResourcePage key={resource} config={config} />;
}

function display(value: unknown, name: string): string {
  if (name === "price" || name === "budget_max") return value == null ? "Not shared" : `$${Math.round(Number(value) / 100).toLocaleString()}`;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "string" && /^[A-Z_]+$/.test(value)) return human(value);
  return value == null || value === "" ? "-" : String(value);
}

function ResourcePage({ config }: { config: Config }) {
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState<Row | "new" | null>(null);
  const rows = useQuery({ queryKey: ["resource", config.path, q], queryFn: () => api<Page<Row>>(`${config.path}${config.search ? `?q=${encodeURIComponent(q)}` : ""}`) });
  const results = rows.data?.results ?? [];
  return (
    <div className="h-full overflow-auto px-8 py-6">
      <div className="mx-auto max-w-4xl">
        <div className="mb-4 flex items-center gap-3">
          <h1 className="text-xl font-semibold">{config.title}</h1>
          <div className="ml-auto flex items-center gap-2">
            {config.search && <Input className="w-56" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />}
            {config.path === "/documents/" && <Button small onClick={async () => { await api("/documents/reindex/", { method: "POST" }); void queryClient.invalidateQueries(); }}>Re-index</Button>}
            <Button variant="primary" onClick={() => setEditing("new")}>Add</Button>
          </div>
        </div>
        {results.length === 0 ? <List><li><Empty title="Nothing here yet" hint="Use Add to create the first one." /></li></List> : (
          <List>
            <li className="hidden grid-cols-[repeat(var(--n),minmax(0,1fr))] gap-4 bg-bg px-4 py-2 text-xs font-medium text-ink3 sm:grid" style={{ "--n": config.columns.length } as React.CSSProperties}>
              {config.columns.map(([, label]) => <span key={label}>{label}</span>)}
            </li>
            {results.map((row) => (
              <li key={row.id}>
                <button onClick={() => setEditing(row)} className="grid w-full grid-cols-[repeat(var(--n),minmax(0,1fr))] gap-4 px-4 py-3 text-left hover:bg-bg" style={{ "--n": config.columns.length } as React.CSSProperties}>
                  {config.columns.map(([name, label, sub], i) => (
                    <span key={label} className="min-w-0">
                      <span className={i === 0 ? "block truncate font-medium" : "block truncate text-ink2"}>{display(row[name], name)}</span>
                      {sub && <span className="block truncate text-[13px] text-ink3">{display(row[sub], sub)}</span>}
                    </span>
                  ))}
                </button>
              </li>
            ))}
          </List>
        )}
      </div>
      {editing && <EditDrawer config={config} row={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function EditDrawer({ config, row, onClose }: { config: Config; row: Row | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const areas = useQuery({ queryKey: ["areas"], queryFn: () => api<Page<{ id: number; name: string }>>("/areas/") });
  const [values, setValues] = useState<Record<string, unknown>>(() => Object.fromEntries(config.fields.map((f) => [f.name, f.type === "money" ? (row?.[f.name] ? Number(row[f.name]) / 100 : "") : f.type === "tags" ? ((row?.[f.name] as string[]) ?? []).join(", ") : (row?.[f.name] ?? (f.type === "bool" ? false : ""))])));
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const impact = useQuery({ queryKey: ["impact", config.path, row?.id], queryFn: () => api<Record<string, number>>(`${config.path}${row!.id}/delete-impact/`), enabled: Boolean(config.impact && row && confirming) });
  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = {};
      for (const f of config.fields) {
        const v = values[f.name];
        if (f.type === "password" && !v) continue;
        body[f.name] = f.type === "money" ? (v === "" ? null : Math.round(Number(v) * 100)) : f.type === "number" ? (v === "" ? null : Number(v)) : f.type === "tags" ? String(v).split(",").map((x) => x.trim()).filter(Boolean) : f.optionsFrom ? Number(v) : v;
      }
      return row ? api(`${config.path}${row.id}/`, { method: "PATCH", body }) : api(config.path, { method: "POST", body });
    },
    onSuccess: () => { void queryClient.invalidateQueries(); onClose(); },
    onError: (e) => setError(JSON.stringify((e as { body?: unknown }).body ?? e.message)),
  });
  const remove = useMutation({ mutationFn: () => api(`${config.path}${row!.id}/`, { method: "DELETE" }), onSuccess: () => { void queryClient.invalidateQueries(); onClose(); }, onError: (e) => setError((e as Error).message) });
  const forget = useMutation({ mutationFn: () => api(`${config.path}${row!.id}/forget/`, { method: "POST" }), onSuccess: () => { void queryClient.invalidateQueries(); onClose(); } });
  return (
    <Drawer title={row ? "Edit" : `New: ${config.title.toLowerCase()}`} onClose={onClose}
      footer={<>
        {row && !confirming && <Button variant="danger" small className="mr-auto" onClick={() => setConfirming(true)}>Delete…</Button>}
        <Button variant="quiet" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={save.isPending} onClick={() => save.mutate()}>Save</Button>
      </>}>
      {confirming && row && (
        <div className="mb-5 rounded-lg border border-line bg-bad-soft p-3 text-[13px]">
          <p className="font-medium">Delete this? It is hidden, and history is kept.</p>
          {config.impact && <ul className="mt-1 list-disc pl-5 text-ink2">{Object.entries(impact.data ?? {}).map(([k, v]) => <li key={k}>{v} {human(k)}{k === "confirmed_bookings" && v > 0 ? " (left for staff; leads are not messaged)" : " will be cancelled or hidden"}</li>)}</ul>}
          <div className="mt-3 flex gap-2">
            <Button variant="danger" small onClick={() => remove.mutate()}>Delete</Button>
            {config.forget && <Button small onClick={() => confirm("Erase all personal data for this lead? This cannot be undone.") && forget.mutate()}>Erase personal data</Button>}
            <Button variant="quiet" small onClick={() => setConfirming(false)}>Keep</Button>
          </div>
        </div>
      )}
      {config.fields.map((f) => (
        <Field key={f.name} label={f.label + (f.required ? " *" : "")} hint={f.help}>
          {f.type === "textarea" ? <Textarea rows={3} value={String(values[f.name] ?? "")} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
            : f.type === "select" ? (
              <Select value={String(values[f.name] ?? "")} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}>
                {f.optionsFrom === "areas" ? <><option value="">Choose…</option>{areas.data?.results.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</> : f.options?.map((o) => <option key={o} value={o}>{o ? human(o) : "None"}</option>)}
              </Select>)
              : f.type === "bool" ? <input type="checkbox" checked={Boolean(values[f.name])} onChange={(e) => setValues({ ...values, [f.name]: e.target.checked })} />
                : <Input type={f.type === "number" || f.type === "money" ? "number" : f.type === "password" ? "password" : "text"} value={String(values[f.name] ?? "")} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />}
        </Field>
      ))}
      {error && <p role="alert" className="break-words text-[13px] text-bad">{error}</p>}
    </Drawer>
  );
}
