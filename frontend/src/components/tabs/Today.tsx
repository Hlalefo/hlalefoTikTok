"use client";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Sparkles, Target } from "lucide-react";
import type { Dashboard, PlanItem } from "@/types/analytics";
import { Badge, Card, ConfBadge, Empty, H, KindIcon, Stat, chartTip } from "@/components/ui";
import { delta, dlong, k, pct, signed } from "@/lib/fmt";

export default function Today({ d, openScript, goto }: { d: Dashboard; openScript: (p: PlanItem) => void; goto: (t: string) => void }) {
  const a = d.analytics, b = d.brief, kp = a.kpis, f = a.followers;
  const vd = delta(kp?.median_views_last10 ?? null, kp?.median_views_prev10 ?? null);
  const next = d.plan.filter((p) => p.status === "planned").slice(0, 2);
  const nm = f.next_milestone, cur = f.current ?? 0;
  if (a.empty) return <Empty>No data yet. Click <b>Run agent now</b> (or set DEMO_MODE=true to see the full dashboard).</Empty>;
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Stat label="Followers" value={k(f.current)} sub={<>{signed(f.delta_7d)} this week · {signed(f.delta_30d)} in 30d</>} tone="text-white" />
        <Stat label="Typical views (last 10)" value={k(kp.median_views_last10)} sub={vd == null ? "median per video" : <span className={vd >= 0 ? "text-emerald-400" : "text-amber-400"}>{vd >= 0 ? "▲" : "▼"} {Math.abs(vd).toFixed(0)}% vs previous 10</span>} />
        <Stat label="Engagement rate" value={pct(kp.median_er_last10)} sub={a.has_saves ? "likes+comments+shares+saves ÷ views" : "saves not available yet"} tone="text-emerald-400" />
        <Stat label="Posts / week" value={a.cadence.per_week_28d} sub={a.cadence.days_since_last != null ? `${a.cadence.days_since_last.toFixed(0)}d since last post` : ""} />
        <Stat label="Brand readiness" value={d.readiness.score == null ? "–" : `${d.readiness.score}/100`} sub={<button onClick={() => goto("brands")} className="underline hover:text-neutral-300">how it’s calculated</button>} tone="text-rose-400" />
      </div>

      {b && (
        <Card>
          <H sub={`Generated ${new Date(b.created_at).toLocaleString("en-ZA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`}
            right={<Badge tone={b.ai_used ? "blue" : "neutral"}>{b.ai_used ? `AI · ${b.model}` : "rule-based (Ollama off)"}</Badge>}>
            <span className="inline-flex items-center gap-2 text-rose-400"><Sparkles className="w-4 h-4" />What’s happening</span>
          </H>
          <p className="text-lg font-semibold text-white">{b.headline}</p>
          <p className="text-sm text-neutral-300 leading-relaxed mt-2 max-w-4xl">{b.plain_summary}</p>
          <div className="grid md:grid-cols-2 gap-4 mt-5">
            <div><p className="text-xs uppercase tracking-wider text-emerald-400 mb-2">Working</p><ul className="space-y-1.5 text-sm text-neutral-300">{b.whats_working.length ? b.whats_working.map((t, i) => <li key={i}>✓ {t}</li>) : <li className="text-neutral-500">Nothing stands out yet.</li>}</ul></div>
            <div><p className="text-xs uppercase tracking-wider text-amber-400 mb-2">Needs attention</p><ul className="space-y-1.5 text-sm text-neutral-300">{b.whats_not_working.length ? b.whats_not_working.map((t, i) => <li key={i}>• {t}</li>) : <li className="text-neutral-500">No red flags.</li>}</ul></div>
          </div>
          <div className="grid md:grid-cols-3 gap-3 mt-5">
            {b.priorities.map((p, i) => (
              <div key={i} className="bg-neutral-950 border border-neutral-800 rounded-lg p-4"><p className="text-xs text-rose-400 font-semibold mb-1">PRIORITY {i + 1}</p><p className="text-sm font-semibold">{p.title}</p><p className="text-xs text-neutral-400 mt-1">{p.why}</p><p className="text-xs text-neutral-200 mt-2">→ {p.how}</p></div>))}
          </div>
          <p className="text-xs text-amber-300/90 mt-4 border-t border-neutral-800 pt-3"><b>Brand angle:</b> {b.brand_angle}</p>
        </Card>
      )}

      <div className="grid lg:grid-cols-5 gap-6">
        <Card className="lg:col-span-3">
          <H sub={nm ? `Next milestone ${k(nm)}${f.days_to_next_milestone ? ` · ~${f.days_to_next_milestone} days at the current pace (a straight-line projection)` : ""}` : undefined}>Follower growth</H>
          {f.series.length > 1 ? (
            <div className="h-56"><ResponsiveContainer width="100%" height="100%"><AreaChart data={f.series}>
              <defs><linearGradient id="fg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#e11d48" stopOpacity={0.45} /><stop offset="100%" stopColor="#e11d48" stopOpacity={0} /></linearGradient></defs>
              <XAxis dataKey="day" tickFormatter={(v: string) => v.slice(5)} stroke="#737373" fontSize={11} tickLine={false} axisLine={false} minTickGap={30} />
              <YAxis stroke="#737373" fontSize={11} tickLine={false} axisLine={false} domain={["dataMin - 10", "dataMax + 10"]} width={44} />
              <Tooltip {...chartTip} /><Area isAnimationActive={false} type="monotone" dataKey="followers" stroke="#e11d48" strokeWidth={2} fill="url(#fg)" />
            </AreaChart></ResponsiveContainer></div>) : <Empty>Follower history builds up daily. Come back after a couple of runs.</Empty>}
          {nm && <div className="mt-3"><div className="h-1.5 bg-neutral-800 rounded"><div className="h-full bg-rose-500 rounded" style={{ width: `${Math.min(100, (cur / nm) * 100)}%` }} /></div><p className="text-[11px] text-neutral-500 mt-1">{k(cur)} / {k(nm)}</p></div>}
        </Card>
        <Card className="lg:col-span-2">
          <H sub="Your next planned posts" right={<button onClick={() => goto("plan")} className="text-xs text-rose-400 hover:underline">full week →</button>}><span className="inline-flex items-center gap-2"><Target className="w-4 h-4 text-rose-400" />Film next</span></H>
          {next.length === 0 ? <Empty>Everything in the plan is done. 🎉</Empty> : <div className="space-y-3">{next.map((p) => (
            <div key={p.id} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3">
              <div className="flex items-center gap-2 text-xs text-neutral-400"><Badge tone="rose">{p.pillar}</Badge>{dlong(p.plan_date)} · {p.post_time}</div>
              <p className="text-sm font-semibold mt-2">“{p.hook}”</p><p className="text-xs text-neutral-400 mt-1 line-clamp-2">{p.concept}</p>
              <button onClick={() => openScript(p)} className="mt-2 text-xs text-rose-400 hover:underline">Open filming script →</button></div>))}</div>}
        </Card>
      </div>

      <Card>
        <H sub="Every finding shows its sample size and confidence. Small samples are hints, not conclusions.">Insights</H>
        <ul className="divide-y divide-neutral-800">{d.insights.slice(0, 9).map((i) => (
          <li key={i.id} className="py-3 flex gap-3"><KindIcon kind={i.kind} /><div className="min-w-0">
            <p className="text-sm font-medium text-neutral-100">{i.title}</p><p className="text-xs text-neutral-400 mt-0.5">{i.detail}</p>
            <p className="text-xs text-neutral-200 mt-1">→ {i.action}</p>
            <div className="flex items-center gap-2 mt-1.5"><ConfBadge c={i.confidence} /><span className="text-[11px] text-neutral-500">{i.evidence}</span></div></div></li>))}</ul>
      </Card>
    </div>
  );
}
