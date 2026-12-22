import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { api } from "./api";
import { Icon, cx } from "./components/ui";
import { LiveBadge, LiveProvider } from "./live";
import Demo from "./pages/Demo";
import Assistant from "./pages/Assistant";
import Health from "./pages/Health";
import Inbox from "./pages/Inbox";
import Login from "./pages/Login";
import { Records } from "./pages/Records";
import { Resources } from "./pages/Resources";
import Settings from "./pages/Settings";
import Simulator from "./pages/Simulator";
import Viewings, { NewOpenHouse } from "./pages/Viewings";
import type { Staff } from "./types";

const MAIN = [["/", "Inbox", "inbox"], ["/assistant", "Assistant", "spark"], ["/viewings", "Viewings", "calendar"], ["/listings", "Listings", "home"]] as const;
const MANAGE = [["/leads", "Leads", "users"], ["/documents", "Knowledge", "doc"], ["/staff", "Team", "staff"], ["/settings", "Settings", "gear"]] as const;
const SYSTEM = [["/health", "Health", "pulse"], ["/records", "Records", "list"]] as const;

function NavItem({ to, label, icon, badge }: { to: string; label: string; icon: string; badge?: number }) {
  return (
    <NavLink to={to} end={to === "/"} className={({ isActive }) => cx("flex h-9 items-center gap-2.5 rounded px-3 text-[14px]", isActive ? "bg-s3 font-medium text-ink" : "text-ink2 hover:bg-s2 hover:text-ink")}>
      <Icon name={icon} />{label}
      {badge ? <span className="ml-auto rounded-full bg-acc px-1.5 text-[11px] font-semibold text-acc-ink">{badge}</span> : null}
    </NavLink>
  );
}

function Shell({ me }: { me: Staff }) {
  const queryClient = useQueryClient();
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<{ needs_you: number }>("/health/"), refetchInterval: 15_000 });
  const demo = useLocation().pathname === "/demo";
  if (demo) {
    return (
      <LiveProvider>
        <div className="flex h-full flex-col">
          <div className="flex h-10 items-center gap-3 border-b border-line bg-paper px-4 text-[13px]"><Link to="/" className="text-ink2 hover:text-ink">← Back to inbox</Link><span className="text-ink3">The lead's phone on the left, the staff screen on the right</span><span className="ml-auto"><LiveBadge /></span></div>
          <div className="min-h-0 flex-1"><Demo /></div>
        </div>
      </LiveProvider>
    );
  }
  return (
    <LiveProvider>
      <div className="flex h-full">
        <nav aria-label="Main" className="flex w-56 shrink-0 flex-col border-r border-line bg-paper px-3 py-4">
          <div className="mb-5 flex items-center gap-2 px-3"><span className="h-5 w-5 rounded bg-acc" /><strong className="text-[15px]">Concierge</strong></div>
          <div className="space-y-0.5">{MAIN.map(([to, label, icon]) => <NavItem key={to} to={to} label={label} icon={icon} badge={to === "/" ? health.data?.needs_you : undefined} />)}</div>
          <p className="mb-1 mt-6 px-3 text-[11px] font-semibold uppercase tracking-wide text-ink3">Manage</p>
          <div className="space-y-0.5">{MANAGE.map(([to, label, icon]) => <NavItem key={to} to={to} label={label} icon={icon} />)}</div>
          <p className="mb-1 mt-6 px-3 text-[11px] font-semibold uppercase tracking-wide text-ink3">System</p>
          <div className="space-y-0.5">{SYSTEM.map(([to, label, icon]) => <NavItem key={to} to={to} label={label} icon={icon} />)}</div>
          <div className="mt-auto space-y-2 border-t border-line px-3 pt-3 text-[13px]">
            <NavLink to="/demo" className="flex items-center gap-2 text-ink2 hover:text-ink"><Icon name="phone" />Demo view</NavLink>
            <div className="flex items-center justify-between text-ink3"><span className="truncate">{me.display_name || me.name}</span><LiveBadge /></div>
            <button className="text-ink3 hover:text-ink hover:underline" onClick={async () => { await api("/auth/logout/", { method: "POST" }); queryClient.clear(); location.href = "/"; }}>Sign out</button>
          </div>
        </nav>
        <main className="min-w-0 flex-1">
          <Routes>
            <Route path="/" element={<Inbox />} />
            <Route path="/assistant" element={<Assistant me={me} />} />
            <Route path="/viewings" element={<Viewings />} />
            <Route path="/viewings/new" element={<NewOpenHouse />} />
            <Route path="/health" element={<Health />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/records" element={<Records />} />
            <Route path="/demo" element={<Demo />} />
            <Route path="/:resource" element={<Resources />} />
            <Route path="/:resource/:id" element={<Resources />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </main>
      </div>
    </LiveProvider>
  );
}

export default function App() {
  const sim = location.pathname.startsWith("/sim");
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Staff>("/auth/me/"), retry: false, enabled: !sim });
  if (sim) return <Simulator />;
  if (me.isLoading) return <p className="p-8 text-ink3">Loading…</p>;
  if (me.isError || !me.data) return <Login />;
  return <Shell me={me.data} />;
}
