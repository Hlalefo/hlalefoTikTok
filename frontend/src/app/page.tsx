"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, BarChart3, CalendarDays, Database, Handshake, Home, Users } from "lucide-react";
import { api, post } from "@/lib/api";
import type { Dashboard, PlanItem, Status } from "@/types/analytics";
import RunBar from "@/components/RunBar";
import ScriptModal from "@/components/ScriptModal";
import Today from "@/components/tabs/Today";
import Analytics from "@/components/tabs/Analytics";
import Plan from "@/components/tabs/Plan";
import Niche from "@/components/tabs/Niche";
import Brands from "@/components/tabs/Brands";
import Data from "@/components/tabs/Data";

const TABS = [["today", "Today", Home], ["analytics", "Analytics", BarChart3], ["plan", "Content plan", CalendarDays], ["niche", "Niche & peers", Users], ["brands", "Brand deals", Handshake], ["data", "Data", Database]] as const;
type TabId = (typeof TABS)[number][0];

export default function Page() {
  const [d, setD] = useState<Dashboard | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<TabId>("today");
  const [script, setScript] = useState<PlanItem | null>(null);
  const [busy, setBusy] = useState(false);
  const wasRunning = useRef(false);

  const load = useCallback(async () => {
    try { const data = await api<Dashboard>("/dashboard"); setD(data); setStatus(data.status); setErr(null); }
    catch { setErr("Can’t reach the backend. Start it with: uvicorn app.main:app --port 8000 (inside /backend), then refresh."); }
  }, []);

  useEffect(() => {
    let alive = true;
    api<Dashboard>("/dashboard")
      .then((data) => { if (alive) { setD(data); setStatus(data.status); setErr(null); } })
      .catch(() => { if (alive) setErr("Can’t reach the backend. Start it with: uvicorn app.main:app --port 8000 (inside /backend), then refresh."); });
    return () => { alive = false; };
  }, []);

  // while the agent runs, poll status every 2s; when it finishes, reload everything
  useEffect(() => {
    const running = status?.running || status?.discovery_running || busy;
    if (!running) { if (wasRunning.current) { wasRunning.current = false; void load(); } return; }
    wasRunning.current = true;
    const t = setInterval(async () => { try { const s = await api<Status>("/status"); setStatus(s); if (!s.running) setBusy(false); } catch { /* keep polling */ } }, 2000);
    return () => clearInterval(t);
  }, [status?.running, status?.discovery_running, busy, load]);

  const run = async () => { setBusy(true); try { await post("/run"); setStatus((s) => (s ? { ...s, running: true } : s)); } catch (e) { setBusy(false); setErr(e instanceof Error ? e.message : "Could not start"); } };

  return (
    <main className="min-h-screen p-4 md:p-8">
      <div className="max-w-7xl mx-auto space-y-6">
        <header className="space-y-4 border-b border-neutral-800 pb-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div><h1 className="text-2xl font-bold tracking-tight">CreatorPulse <span className="text-rose-500">AI</span></h1>
              <p className="text-sm text-neutral-400">{status ? `@${status.handle}` : ""} · beauty · lifestyle · vlogs · fashion</p></div>
            {status && <RunBar status={status} busy={busy} onRun={run} />}
          </div>
          <nav className="flex gap-1 overflow-x-auto" aria-label="Sections">{TABS.map(([id, label, Icon]) => (
            <button key={id} onClick={() => setTab(id)} className={`flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm whitespace-nowrap transition ${tab === id ? "bg-neutral-800 text-white" : "text-neutral-400 hover:text-neutral-200 hover:bg-neutral-900"}`}><Icon className="w-4 h-4" />{label}</button>))}</nav>
        </header>

        {err && <div role="alert" className="flex items-center gap-2 bg-amber-500/10 border border-amber-500/30 text-amber-300 text-sm px-4 py-3 rounded-lg"><AlertCircle className="w-4 h-4 shrink-0" />{err}</div>}
        {d?.analytics.demo && <div className="bg-sky-500/10 border border-sky-500/30 text-sky-300 text-sm px-4 py-3 rounded-lg"><b>Demo data.</b> Everything you see is synthetic so you can explore. Add your tokens in backend/.env and run the agent; demo data disappears automatically.</div>}
        {d && status?.stale && !status.running && !d.analytics.demo && <div className="bg-amber-500/10 border border-amber-500/30 text-amber-300 text-sm px-4 py-3 rounded-lg">Your data is {status.hours_since_success == null ? "empty" : `${Math.round(status.hours_since_success)}h old`}. Click <b>Run agent now</b> to refresh.</div>}

        {!d && !err && <p className="text-neutral-400 text-sm">Loading…</p>}
        {d && (<>
          {tab === "today" && <Today d={d} openScript={setScript} goto={(t) => setTab(t as TabId)} />}
          {tab === "analytics" && <Analytics a={d.analytics} />}
          {tab === "plan" && <Plan plan={d.plan} openScript={setScript} reload={load} aiUsed={Boolean(d.brief?.ai_used)} />}
          {tab === "niche" && <Niche a={d.analytics} status={d.status} disc={d.discovery} reload={load} />}
          {tab === "brands" && <Brands readiness={d.readiness} kit={d.media_kit} leads={d.leads} setLeads={(leads) => setD({ ...d, leads })} reload={load} />}
          {tab === "data" && <Data status={d.status} reload={load} />}
        </>)}
      </div>
      {script && <ScriptModal item={script} onClose={() => { setScript(null); void load(); }} />}
    </main>
  );
}
