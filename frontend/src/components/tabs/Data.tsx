"use client";
import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Download, Loader2, Stethoscope, Upload, XCircle, MinusCircle } from "lucide-react";
import { api } from "@/lib/api";
import type { Doctor, ImportResult, ImportRow, Run, Status } from "@/types/analytics";
import { Badge, Card, Empty, H } from "@/components/ui";

const Dot = ({ ok, warn }: { ok: boolean; warn?: boolean }) => ok ? <CheckCircle2 className="w-4 h-4 text-emerald-400" /> : warn ? <MinusCircle className="w-4 h-4 text-amber-400" /> : <XCircle className="w-4 h-4 text-neutral-600" />;

export default function Data({ status, reload }: { status: Status; reload: () => void }) {
  const [imports, setImports] = useState<ImportRow[]>([]); const [runs, setRuns] = useState<Run[]>([]);
  const [res, setRes] = useState<ImportResult | null>(null); const [err, setErr] = useState<string | null>(null); const [up, setUp] = useState(false);
  const ref = useRef<HTMLInputElement>(null);
  const [doc, setDoc] = useState<Doctor | null>(null); const [checking, setChecking] = useState(false);
  const check = async () => { setChecking(true); try { setDoc(await api<Doctor>("/doctor")); } catch (e) { setErr(e instanceof Error ? e.message : "Self-check failed"); } finally { setChecking(false); } };
  const refresh = async () => { const [i, r] = await Promise.all([api<ImportRow[]>("/imports"), api<Run[]>("/runs?limit=8")]); setImports(i); setRuns(r); };
  useEffect(() => {
    let alive = true;
    Promise.all([api<ImportRow[]>("/imports"), api<Run[]>("/runs?limit=8")]).then(([i, r]) => { if (alive) { setImports(i); setRuns(r); } }).catch(() => undefined);
    return () => { alive = false; };
  }, []);
  const upload = async (file: File) => {
    setUp(true); setErr(null); setRes(null);
    try { const fd = new FormData(); fd.append("file", file); setRes(await api<ImportResult>("/import/studio", { method: "POST", body: fd })); await refresh(); reload(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Upload failed"); } finally { setUp(false); if (ref.current) ref.current.value = ""; }
  };
  const s = status.sources;
  return (
    <div className="space-y-6">
      <Card><H sub="Mix and match. The more sources, the richer the picture. Everything works with none of them in demo mode.">Data sources</H>
        <ul className="grid md:grid-cols-2 gap-3 text-sm">
          {[
            [s.official_api, "Official TikTok API", "Your followers, views, likes, comments, shares. Clean and ToS-friendly. Needs an approved TikTok developer app. No saves/retention.", false],
            [s.studio_import, "TikTok Studio export", "Retention, watch time, traffic sources, audience, 60-day history. Only you can see these. Upload below.", false],
            [s.apify, "Apify scraping", `Your saves + ${s.peers_configured} peer creators + ${s.niche_hashtags.length} niche hashtags. Check TikTok’s terms; costs credits (capped per run).`, false],
            [status.llm.ready, `Local AI (${status.llm.model})`, status.llm.detail + ". Without it you still get rule-based briefs and template plans.", !status.llm.ready],
            [s.demo_mode, "Demo mode", "Synthetic data so you can explore. Removed automatically when real data arrives.", true],
          ].map(([ok, t, d, w], i) => (<li key={i} className="flex gap-3 bg-neutral-950 border border-neutral-800 rounded-lg p-3"><Dot ok={ok as boolean} warn={w as boolean} /><div><p className="font-medium">{t as string}</p><p className="text-xs text-neutral-400 mt-0.5">{d as string}</p></div></li>))}</ul></Card>

      <Card><H right={<button onClick={check} disabled={checking} className="inline-flex items-center gap-2 bg-rose-600 hover:bg-rose-500 disabled:opacity-60 px-3 py-1.5 rounded-lg text-xs font-medium">{checking ? <Loader2 className="w-4 h-4 animate-spin" /> : <Stethoscope className="w-4 h-4" />}Run self-check</button>}
        sub="Tests YOUR real setup: token refresh, TikTok endpoints, and whether Apify accepts our scraper inputs (checked with Apify’s own validator, no scraping, no credits spent).">Self-check</H>
        {!doc ? <p className="text-xs text-neutral-500">Press the button after you add your keys to backend/.env.</p> : <ul className="space-y-2">{doc.results.map((r, i) => (
          <li key={i} className="flex gap-2 text-xs"><span className={`font-semibold w-10 shrink-0 ${r.level === "pass" ? "text-emerald-400" : r.level === "fail" ? "text-red-400" : r.level === "warn" ? "text-amber-400" : "text-neutral-500"}`}>{r.level.toUpperCase()}</span>
            <div><span className="text-neutral-200">{r.label}</span>{r.detail && <span className="text-neutral-400"> · {r.detail}</span>}{r.fix && (r.level === "fail" || r.level === "warn") && <p className="text-amber-300 mt-0.5">Fix: {r.fix}</p>}</div></li>))}</ul>}
      </Card>

      <Card><H sub="TikTok Studio on desktop → Analytics → download data (TikTok keeps about 60 days, so export regularly). .csv or .xlsx. Upload each file (Overview, Content, Followers…).">Import TikTok Studio analytics</H>
        <input ref={ref} type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        <button onClick={() => ref.current?.click()} disabled={up} className="inline-flex items-center gap-2 border border-dashed border-neutral-700 hover:border-rose-500 rounded-lg px-5 py-4 text-sm w-full justify-center">{up ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}{up ? "Reading file…" : "Choose a Studio export file"}</button>
        {err && <p className="text-xs text-red-400 mt-3">{err}</p>}
        {res && <div className="mt-4 space-y-2">{res.tables.map((t, i) => (
          <div key={i} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3 text-xs space-y-1">
            <div className="flex gap-2 items-center"><Badge tone={t.kind === "unknown" ? "amber" : "green"}>{t.kind}</Badge><span className="text-neutral-300">{t.rows} rows</span>{t.matched != null && <span className="text-neutral-300">· matched {t.matched} of your videos, {t.unmatched} not found</span>}{t.days != null && <span>· {t.days} days</span>}</div>
            {t.metrics_found && <p className="text-neutral-400">Understood: {t.metrics_found.join(", ") || "nothing"}</p>}
            <p className="text-neutral-500">Columns: {t.columns.join(" | ")}</p>{t.notes.map((n, j) => <p key={j} className="text-amber-300">{n}</p>)}</div>))}</div>}
        {imports.length > 0 && <details className="mt-4 text-xs text-neutral-400"><summary className="cursor-pointer">Previous imports ({imports.length})</summary><ul className="mt-2 space-y-1">{imports.map((i) => <li key={i.id}>{new Date(i.imported_at).toLocaleString("en-ZA")} · {i.filename} · {i.kind}</li>)}</ul></details>}
      </Card>

      <Card><H right={<a href="/api/export/videos.csv" className="inline-flex items-center gap-1.5 text-xs bg-neutral-800 hover:bg-neutral-700 px-2.5 py-1.5 rounded-lg"><Download className="w-3.5 h-3.5" />Export my videos (CSV)</a>}
        sub={`Automatic run daily at ${String(status.daily_run_hour).padStart(2, "0")}:00 (${status.timezone}); if the machine was off, a catch-up runs on startup.`}>Run history</H>
        {runs.length === 0 ? <Empty>No runs yet.</Empty> : <ul className="space-y-3">{runs.map((r) => (
          <li key={r.id} className="text-xs"><div className="flex gap-2 items-center"><Badge tone={r.status === "success" ? "green" : r.status === "partial" ? "amber" : r.status === "failed" ? "red" : "blue"}>{r.status}</Badge><span className="text-neutral-300">{new Date(r.started_at).toLocaleString("en-ZA")}</span><span className="text-neutral-500">· {r.trigger}</span></div>
            <ul className="mt-1 ml-2 text-neutral-500 space-y-0.5">{r.steps.map((st, i) => <li key={i}>{st.status === "done" ? "✓" : st.status === "failed" ? "✗" : st.status === "skipped" ? "–" : "…"} {st.name}{st.detail ? ` · ${st.detail}` : ""}</li>)}</ul></li>))}</ul>}</Card>
    </div>
  );
}
