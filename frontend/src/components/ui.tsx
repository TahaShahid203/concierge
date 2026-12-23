import { type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes, useEffect } from "react";

export const cx = (...parts: (string | false | null | undefined)[]): string => parts.filter(Boolean).join(" ");
export const human = (value: string): string => (value ? value.toLowerCase().replace(/_/g, " ") : "");

type Tone = "neutral" | "good" | "bad" | "warn" | "acc";
const tones: Record<Tone, string> = {
  neutral: "bg-s2 text-ink2", good: "bg-good-soft text-good", bad: "bg-bad-soft text-bad", warn: "bg-warn-soft text-warn", acc: "bg-acc-soft text-acc",
};

/** A status pill. Use sparingly: only for things that need a decision or explain a state. */
export function Tag({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={cx("inline-flex h-5 items-center whitespace-nowrap rounded-full px-2 text-xs font-medium", tones[tone])}>{children}</span>;
}

export function statusTone(status: string): Tone {
  if (["URGENT", "FAILED", "ERROR", "BLOCKED_BY_CHECK", "AWAITING_HUMAN"].includes(status)) return "bad";
  if (["AWAITING_STAFF", "OFFERS_SENT", "AWAITING_LEAD_CONFIRM", "HUMAN_ACTIVE"].includes(status)) return "warn";
  if (["CONFIRMED", "QUALIFIED", "OK", "REPLIED"].includes(status)) return "good";
  return "neutral";
}

const buttons = {
  primary: "bg-acc text-acc-ink border-acc hover:bg-acc-hover hover:border-acc-hover",
  default: "bg-paper text-ink border-line hover:bg-s2",
  quiet: "bg-transparent text-ink2 border-transparent hover:bg-s2 hover:text-ink",
  danger: "bg-paper text-bad border-line hover:bg-bad-soft",
};
export function Button({ variant = "default", small, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof buttons; small?: boolean }) {
  return <button {...rest} className={cx("inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded border font-medium transition-colors disabled:opacity-50", small ? "h-8 px-3 text-[13px]" : "h-9 px-3.5", buttons[variant], className)} />;
}

const field = "w-full rounded border border-line bg-paper px-3 text-ink placeholder:text-ink3 focus:border-acc focus:outline-none focus:ring-2 focus:ring-[var(--ring)]";
export const Input = ({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cx(field, "h-9", className)} />;
export const Textarea = ({ className, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cx(field, "py-2", className)} />;
export const Select = ({ className, ...p }: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cx(field, "h-9", className)} />;

export function Field({ label, hint, error, children }: { label: string; hint?: string; error?: string; children: ReactNode }) {
  return (
    <label className="mb-4 block">
      <span className="mb-1 block text-[13px] font-medium text-ink2">{label}</span>
      {children}
      {error ? <span role="alert" className="mt-1 block text-xs text-bad">{error}</span> : hint && <span className="mt-1 block text-xs text-ink3">{hint}</span>}
    </label>
  );
}

/** A checkbox with its label on the same line, so the box and its words stay aligned. */
export function CheckField({ label, hint, checked, onChange }: { label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="mb-4 flex cursor-pointer items-start gap-2.5">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--acc)]" />
      <span><span className="block text-[13px] font-medium text-ink2">{label}</span>{hint && <span className="block text-xs text-ink3">{hint}</span>}</span>
    </label>
  );
}

/** A titled group of fields inside a form. */
export function FormSection({ title, children }: { title: string; children: ReactNode }) {
  return <fieldset className="mb-6 border-0 p-0"><legend className="mb-3 w-full border-b border-line pb-1.5 text-xs font-semibold uppercase tracking-wide text-ink3">{title}</legend>{children}</fieldset>;
}

/** Segmented control: the selected option is the accent. */
export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; label: string }) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex rounded bg-s2 p-0.5">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={cx("rounded px-3 py-1 text-[13px] font-medium transition-colors", value === o.value ? "bg-paper text-ink shadow-[0_0_0_1px_var(--line)]" : "text-ink2 hover:text-ink")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Side drawer for editing and details: keeps the page behind it visible and the interface calm. */
export function Drawer({ title, onClose, children, width = 420, footer }: { title: ReactNode; onClose: () => void; children: ReactNode; width?: number; footer?: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/20" onClick={onClose}>
      <aside role="dialog" aria-label={typeof title === "string" ? title : "Details"} style={{ width }} className="flex h-full max-w-full flex-col border-l border-line bg-paper" onClick={(e) => e.stopPropagation()}>
        <header className="flex items-center justify-between border-b border-line px-5 py-3">
          <h2 className="text-base font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded p-1 text-ink3 hover:bg-s2 hover:text-ink"><Icon name="x" /></button>
        </header>
        <div className="scroll-thin min-h-0 flex-1 overflow-auto p-5">{children}</div>
        {footer && <footer className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
      </aside>
    </div>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" onClick={onClose} role="dialog" aria-label={title}>
      <div className="max-h-[85vh] w-full max-w-lg overflow-auto rounded-lg border border-line bg-paper p-5" onClick={(e) => e.stopPropagation()}>
        <div className="mb-3 flex items-center justify-between"><h2 className="text-base font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded p-1 text-ink3 hover:bg-s2"><Icon name="x" /></button></div>
        {children}
      </div>
    </div>
  );
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return <div className="px-6 py-14 text-center"><p className="font-medium text-ink2">{title}</p>{hint && <p className="mt-1 text-[13px] text-ink3">{hint}</p>}</div>;
}

/** A bordered list with divided rows: the one container pattern used everywhere (no nested cards). */
export function List({ children, className }: { children: ReactNode; className?: string }) {
  return <ul className={cx("divide-y divide-line overflow-hidden rounded-lg border border-line bg-paper", className)}>{children}</ul>;
}

export function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="mb-6">
      <div className="mb-2 flex items-center justify-between"><h3 className="text-[13px] font-semibold text-ink2">{title}</h3>{action}</div>
      {children}
    </section>
  );
}

const paths: Record<string, string> = {
  inbox: "M3 13h5l1.5 3h5L16 13h5M3 13l2.5-8h13L21 13v6H3z", calendar: "M7 3v4M17 3v4M4 9h16M5 5h14a1 1 0 011 1v13a1 1 0 01-1 1H5a1 1 0 01-1-1V6a1 1 0 011-1z",
  home: "M4 11l8-7 8 7v9H4z", users: "M9 11a3 3 0 100-6 3 3 0 000 6zM3 20a6 6 0 0112 0M17 8a3 3 0 010 5M21 20a6 6 0 00-3-5", doc: "M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5",
  map: "M12 21s7-6 7-11a7 7 0 10-14 0c0 5 7 11 7 11zM12 12a2 2 0 100-4 2 2 0 000 4z", staff: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0", gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12a7 7 0 00-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 00-2-1.2L14.2 3h-4l-.4 2.6a7 7 0 00-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 000 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 002 1.2l.4 2.6h4l.4-2.6a7 7 0 002-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z",
  pulse: "M3 12h4l2-6 4 12 2-6h6", list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01", search: "M11 18a7 7 0 100-14 7 7 0 000 14zM21 21l-4.3-4.3", x: "M6 6l12 12M18 6L6 18",
  send: "M4 12l16-8-6 16-3-7z", more: "M5 12h.01M12 12h.01M19 12h.01", panel: "M4 5h16v14H4zM15 5v14", phone: "M8 3h8a1 1 0 011 1v16a1 1 0 01-1 1H8a1 1 0 01-1-1V4a1 1 0 011-1zM11 18h2",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3", check: "M5 12l5 5 9-10", chevron: "M9 6l6 6-6 6", spark: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z",
};
export function Icon({ name, className }: { name: keyof typeof paths | string; className?: string }) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden className={cx("h-[18px] w-[18px] shrink-0", className)}><path d={paths[name] ?? ""} /></svg>;
}
