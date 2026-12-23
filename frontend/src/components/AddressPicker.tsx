import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api } from "../api";
import { Field, Input, cx } from "./ui";
import { PinMap } from "./Map";

export interface Place { label: string; address_line: string; second_line: string; has_number: boolean; city: string; state: string; postal_code: string; neighborhood: string; latitude: number; longitude: number }
export interface Where { address_line: string; city: string; neighborhood: string; latitude: number | null; longitude: number | null }

const typedNumber = (q: string) => /^\s*(\d+[A-Za-z]?)\b/.exec(q)?.[1];
const summary = (w: Where) => [w.address_line, w.city].filter(Boolean).join(", ");

/** Type an address and pick a suggestion, or click the map; either fills street, city, area and pin. The fields stay editable. */
export function AddressPicker({ value, onChange, error }: { value: Where; onChange: (patch: Partial<Where>) => void; error?: string }) {
  const [query, setQuery] = useState(() => summary(value));
  const [picked, setPicked] = useState(() => summary(value));
  const [debounced, setDebounced] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [note, setNote] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setDebounced(query.trim()), 250);
    return () => clearTimeout(t);
  }, [query]);
  const searching = open && debounced.length >= 3 && debounced === query.trim() && query !== picked;
  const suggestions = useQuery({ queryKey: ["geocode", debounced], queryFn: () => api<Place[]>(`/geocode/?q=${encodeURIComponent(debounced)}`), enabled: searching, staleTime: 5 * 60_000, retry: false });
  const places = searching ? suggestions.data ?? [] : [];
  useEffect(() => setActive(0), [debounced]);

  const apply = (p: Place, typed = "") => {
    const number = typedNumber(typed);
    const guessed = Boolean(number) && !p.has_number && p.address_line !== "";
    const address_line = guessed ? `${number} ${p.address_line}` : p.address_line;
    onChange({ address_line, city: p.city, neighborhood: p.neighborhood, latitude: p.latitude, longitude: p.longitude });
    const text = [address_line, p.second_line].filter(Boolean).join(", ");
    setQuery(text); setPicked(text); setOpen(false);
    setNote(guessed ? "That street was found, but not the exact house. The pin is on the street; drag it to the building if needed." : "");
  };
  const reverse = useMutation({
    mutationFn: ({ lat, lng }: { lat: number; lng: number }) => api<Place[]>(`/geocode/?lat=${lat}&lng=${lng}`),
    onSuccess: (found, v) => { if (found[0]) apply({ ...found[0], latitude: v.lat, longitude: v.lng }); else onChange({ latitude: v.lat, longitude: v.lng }); },
    onError: (_e, v) => { onChange({ latitude: v.lat, longitude: v.lng }); setNote("Pin placed. Address lookup is unavailable, so fill in the street and city."); },
  });
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setActive((i) => Math.min(i + 1, Math.max(places.length - 1, 0))); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
    else if (e.key === "Enter") { if (open && places[active]) { e.preventDefault(); apply(places[active], query); } else e.preventDefault(); }
    else if (e.key === "Escape") setOpen(false);
  };
  const outage = suggestions.isError ? ((suggestions.error as { body?: { detail?: string } }).body?.detail ?? "Search failed.") : "";

  return (
    <>
      <Field label="Find the address" hint="Start typing, then pick a suggestion. Or click the map to drop a pin. Street, city and area fill in for you.">
        <div className="relative">
          <Input role="combobox" aria-expanded={open && places.length > 0} aria-controls="address-options" aria-autocomplete="list" autoComplete="off"
            value={query} placeholder="e.g. 1600 Pennsylvania Ave, Washington"
            onChange={(e) => { setQuery(e.target.value); setOpen(true); setNote(""); }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 120)} onKeyDown={onKey} />
          {open && searching && (
            <ul id="address-options" role="listbox" className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded border border-line bg-paper shadow-lg">
              {suggestions.isFetching && !places.length && <li className="px-3 py-2 text-[13px] text-ink3">Searching…</li>}
              {!suggestions.isFetching && !places.length && !outage && <li className="px-3 py-2 text-[13px] text-ink3">No matches. Try the street and city, or click the map.</li>}
              {outage && <li className="px-3 py-2 text-[13px] text-warn">{outage}</li>}
              {places.map((p, i) => (
                <li key={p.label} role="option" aria-selected={i === active}>
                  <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => apply(p, query)} onMouseEnter={() => setActive(i)}
                    className={cx("block w-full px-3 py-2 text-left", i === active && "bg-s2")}>
                    <span className="block text-[14px] text-ink">{!p.has_number && p.address_line && typedNumber(query) ? `${typedNumber(query)} ${p.address_line}` : p.address_line || p.city}</span>
                    <span className="block text-xs text-ink3">{p.second_line}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Field>
      {note && <p className="-mt-2 mb-3 text-xs text-warn">{note}</p>}
      <div className="mb-4"><PinMap latitude={value.latitude} longitude={value.longitude} height={300} onPick={(lat, lng) => { onChange({ latitude: lat, longitude: lng }); reverse.mutate({ lat, lng }); }} /></div>
      <div className="grid grid-cols-[2fr_1fr] gap-3">
        <Field label="Street address *"><Input value={value.address_line} onChange={(e) => onChange({ address_line: e.target.value })} /></Field>
        <Field label="City *"><Input value={value.city} onChange={(e) => onChange({ city: e.target.value })} /></Field>
      </div>
      {error && <p role="alert" className="-mt-2 mb-3 text-xs text-bad">{error}</p>}
      {value.neighborhood && <p className="-mt-2 mb-4 text-xs text-ink3">Area: {value.neighborhood} (from the map)</p>}
    </>
  );
}
