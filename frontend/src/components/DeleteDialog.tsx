import { useQueries } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import { Button, Modal } from "./ui";

export interface Target { id: number; label: string }
interface Effect { key: string; count: number; one: string; many: string; plain: boolean }
interface Notify { count: number; skipped_opted_out: number; by_kind: Record<string, number>; example: string }
interface Impact { effects: Effect[]; notify: Notify | null; hosts: string[] }
interface Summary {
  cancelled?: Record<string, number>; notified?: { lead: string; why: string }[]; not_notified?: string[]; skipped_opted_out?: string[];
  hosts_to_tell?: string[]; chats_closed?: number; chats_handed_back?: number; viewings_without_host?: number[];
}

const SKIP_PREFIX = "concierge.skipDelete.";
const skipAsking = (path: string) => { try { return localStorage.getItem(SKIP_PREFIX + path) === "1"; } catch { return false; } };
export const forgetDeleteChoices = () => { try { Object.keys(localStorage).filter((k) => k.startsWith(SKIP_PREFIX)).forEach((k) => localStorage.removeItem(k)); } catch { /* storage unavailable */ } };
const effectText = (e: Effect) => (e.plain ? e.one : `${e.count} ${e.count === 1 ? e.one : e.many}`);

function merge(impacts: (Impact | undefined)[]): Impact {
  const effects = new Map<string, Effect>();
  let notify = null as Notify | null;
  const hosts = new Set<string>();
  for (const i of impacts) {
    if (!i) continue;
    for (const e of i.effects) { const cur = effects.get(e.key); effects.set(e.key, cur ? { ...cur, count: cur.count + e.count } : { ...e }); }
    if (i.notify) notify = notify ? { ...notify, count: notify.count + i.notify.count, skipped_opted_out: notify.skipped_opted_out + i.notify.skipped_opted_out } : { ...i.notify };
    i.hosts.forEach((h) => hosts.add(h));
  }
  return { effects: [...effects.values()], notify, hosts: [...hosts] };
}

/** Confirms removing one or many records. It shows what else the removal does, lets staff choose whether to tell the
 *  affected people, then removes them one by one (each is audited) and reports exactly what happened.
 *  "Don't ask again" skips the dialog only when nothing else is affected. */
export function DeleteDialog({ noun, path, targets, hasImpact, note, cancel = false, onClose, onDone }: {
  noun: string; path: string; targets: Target[]; hasImpact: boolean; note?: string; cancel?: boolean; onClose: () => void; onDone: () => void;
}) {
  const verb = cancel ? "Cancel" : "Delete";
  const queries = useQueries({ queries: targets.map((t) => ({ queryKey: ["impact", path, t.id], queryFn: () => api<Impact>(`${path}${t.id}/delete-impact/`), enabled: hasImpact })) });
  const loaded = !hasImpact || queries.every((q) => q.isSuccess || q.isError);
  const impact = merge(queries.map((q) => q.data));
  const quiet = impact.effects.length === 0 && !impact.notify;
  const [notify, setNotify] = useState(true);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string[]>([]);
  const [results, setResults] = useState<Summary[] | null>(null);
  const [dontAsk, setDontAsk] = useState(false);
  const [skip] = useState(() => skipAsking(path));
  const started = useRef(false);

  const run = async () => {
    if (started.current) return;
    started.current = true;
    setBusy(true);
    if (dontAsk) { try { localStorage.setItem(SKIP_PREFIX + path, "1"); } catch { /* storage unavailable */ } }
    const errors: string[] = [];
    const summaries: Summary[] = [];
    for (const t of targets) {
      try { summaries.push(await api<Summary>(`${path}${t.id}/?notify=${notify ? 1 : 0}`, { method: "DELETE" })); }
      catch (e) { const body = (e as { body?: unknown }).body; errors.push(`${t.label}: ${body ? Object.values(body as Record<string, unknown>).flat().join(" ") : (e as Error).message}`); }
    }
    setBusy(false);
    started.current = false;
    if (errors.length) setFailed(errors);
    const interesting = summaries.some((s) => (s.notified?.length ?? 0) + (s.not_notified?.length ?? 0) + (s.skipped_opted_out?.length ?? 0) + (s.hosts_to_tell?.length ?? 0) + (s.chats_handed_back ?? 0) + (s.viewings_without_host?.length ?? 0) > 0 || Object.values(s.cancelled ?? {}).some((n) => n > 0));
    if (!errors.length && !interesting) onDone(); else setResults(summaries);
  };
  const silent = skip && loaded && quiet;
  useEffect(() => { if (silent) void run(); }, [silent]);
  if (silent || (skip && !loaded)) return null;

  if (results) return <Report noun={noun} cancel={cancel} summaries={results} failed={failed} onDone={onDone} />;

  const names = targets.length === 1 ? targets[0].label : targets.slice(0, 4).map((t) => t.label).join(", ") + (targets.length > 4 ? `, and ${targets.length - 4} more` : "");
  return (
    <Modal title={targets.length === 1 ? `${verb} this ${noun}?` : `${verb} ${targets.length} ${noun}s?`} onClose={onClose}>
      <p className="text-[13px] font-medium">{names}</p>
      {note && <p className="mt-2 text-[13px] text-ink2">{note}</p>}
      {impact.effects.length > 0 && (
        <div className="mt-3 rounded bg-warn-soft p-3 text-[13px]">
          <p className="font-medium text-warn">This also affects other records:</p>
          <ul className="mt-1 list-disc pl-5 text-ink2">{impact.effects.map((e) => <li key={e.key}>{effectText(e)}</li>)}</ul>
        </div>
      )}
      {impact.notify && (
        <div className="mt-3 rounded border border-line p-3 text-[13px]">
          {impact.notify.count > 0 ? (
            <>
              <label className="flex cursor-pointer items-start gap-2 font-medium"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-[var(--acc)]" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
                Tell {impact.notify.count} {impact.notify.count === 1 ? "person" : "people"} on WhatsApp</label>
              {notify && impact.notify.example && <p className="mt-2 rounded bg-s2 p-2 text-ink2">“{impact.notify.example}”</p>}
              {!notify && <p className="mt-2 text-warn">They will not be told. Anyone with a booking may turn up.</p>}
            </>
          ) : null}
          {impact.notify.skipped_opted_out > 0 && <p className="mt-2 text-ink3">{impact.notify.skipped_opted_out} opted out of messages, so they will not be told.</p>}
        </div>
      )}
      {impact.hosts.length > 0 && <p className="mt-3 text-[13px] text-ink2">Hosts to tell yourself: <b>{impact.hosts.join(", ")}</b> (teammates are not messaged automatically).</p>}
      <p className="mt-3 text-[13px] text-ink3">{cancel ? "" : "Nothing is erased: deleted records are hidden and kept in the history. "}Every change is recorded in the audit log.</p>
      {!hasImpact || (loaded && quiet) ? (
        <label className="mt-3 flex cursor-pointer items-center gap-2 text-[13px] text-ink2"><input type="checkbox" className="h-4 w-4 accent-[var(--acc)]" checked={dontAsk} onChange={(e) => setDontAsk(e.target.checked)} />Don&rsquo;t ask me again when nothing else is affected</label>
      ) : null}
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="quiet" onClick={onClose}>{cancel ? "Keep" : "Cancel"}</Button>
        <Button variant="danger" disabled={busy || !loaded} onClick={() => void run()}>{busy ? "Working…" : cancel ? `Cancel ${noun}` : "Delete"}</Button>
      </div>
    </Modal>
  );
}

function Report({ noun, cancel, summaries, failed, onDone }: { noun: string; cancel: boolean; summaries: Summary[]; failed: string[]; onDone: () => void }) {
  const sum = (k: string) => summaries.reduce((n, s) => n + (s.cancelled?.[k] ?? 0), 0);
  const list = (pick: (s: Summary) => string[] | undefined) => summaries.flatMap((s) => pick(s) ?? []);
  const told = summaries.flatMap((s) => s.notified ?? []);
  const NAMES = { requests: ["viewing request", "viewing requests"], bookings: ["booking", "bookings"], viewings: ["viewing", "viewings"] } as const;
  const cancelled = (Object.keys(NAMES) as (keyof typeof NAMES)[]).filter((k) => sum(k) > 0).map((k) => `${sum(k)} ${NAMES[k][sum(k) === 1 ? 0 : 1]}`);
  const idle = list((s) => s.not_notified), optedOut = list((s) => s.skipped_opted_out), hosts = [...new Set(list((s) => s.hosts_to_tell))];
  const handed = summaries.reduce((n, s) => n + (s.chats_handed_back ?? 0), 0), hostless = summaries.reduce((n, s) => n + (s.viewings_without_host?.length ?? 0), 0);
  return (
    <Modal title={failed.length ? "Done, with problems" : cancel ? `${noun[0].toUpperCase()}${noun.slice(1)} cancelled` : "Deleted"} onClose={onDone}>
      <ul className="list-disc space-y-1 pl-5 text-[13px] text-ink2">
        {cancelled.length > 0 && <li>Cancelled: {cancelled.join(", ")}.</li>}
        {told.length > 0 && <li>Told on WhatsApp: {told.map((t) => `${t.lead} (${t.why})`).join(", ")}.</li>}
        {idle.length > 0 && <li className="text-warn">Not told, as you chose: {idle.join(", ")}.</li>}
        {optedOut.length > 0 && <li>Not messaged, because they opted out: {optedOut.join(", ")}.</li>}
        {hosts.length > 0 && <li className="text-warn">Tell these hosts yourself: {hosts.join(", ")}.</li>}
        {handed > 0 && <li>{handed} chat{handed === 1 ? "" : "s"} handed back to the assistant.</li>}
        {hostless > 0 && <li className="text-warn">{hostless} upcoming viewing{hostless === 1 ? "" : "s"} now without a host.</li>}
        {told.length + idle.length + cancelled.length === 0 && handed + hostless === 0 && <li>Nothing else was affected.</li>}
      </ul>
      {failed.length > 0 && <div role="alert" className="mt-3 rounded bg-bad-soft p-2 text-[13px] text-bad">{failed.length} could not be removed:<ul className="list-disc pl-5">{failed.map((f) => <li key={f} className="break-words">{f}</li>)}</ul></div>}
      <p className="mt-3 text-xs text-ink3">Everything above is in the audit log (Records).</p>
      <div className="mt-4 flex justify-end"><Button variant="primary" onClick={onDone}>Done</Button></div>
    </Modal>
  );
}
