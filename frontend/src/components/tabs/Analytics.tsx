"use client";
import { useMemo, useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis, BarChart, LineChart } from "recharts";
import { ArrowDown, ArrowUp, ExternalLink } from "lucide-react";
import type { Analytics as A, Group, VideoRow } from "@/types/analytics";
import { Badge, Card, Empty, H, LiftBars, chartTip } from "@/components/ui";
import { dshort, k, pct, x } from "@/lib/fmt";

const toRows = (g: Group[]) => g.map((r) => ({ key: r.key, n: r.n, value: r.median_views, lift: r.lift }));

function Heatmap({ cells }: { cells: A["heatmap"] }) {
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const blocks = ["Morning 6-11", "Midday 11-15", "Afternoon 15-18", "Evening 18-22", "Late night 22-6"];
  const get = (d: string, b: string) => cells.find((c) => c.day === d && c.block === b);
  if (!cells.length) return <Empty>Need a few more posts.</Empty>;
  return (
    <div className="overflow-x-auto"><table className="text-xs border-separate border-spacing-1">
      <thead><tr><th />{blocks.map((b) => <th key={b} className="font-normal text-neutral-500 px-1 text-left w-24">{b.split(" ")[0]}<br /><span className="text-[10px]">{b.split(" ").slice(1).join(" ")}</span></th>)}</tr></thead>
      <tbody>{days.map((d) => (<tr key={d}><td className="text-neutral-400 pr-2">{d}</td>{blocks.map((b) => {
        const c = get(d, b); const l = c?.lift ?? null;
        const bg = !c ? "bg-neutral-900" : l == null ? "bg-neutral-800" : l >= 1.5 ? "bg-emerald-500/70" : l >= 1.1 ? "bg-emerald-500/35" : l >= 0.8 ? "bg-neutral-700" : "bg-amber-500/35";
        return <td key={b} title={c ? `${c.n} posts · median ${k(c.median_views)} views · ${x(c.lift)}` : "no posts"} className={`${bg} rounded h-9 text-center text-[11px] text-neutral-100`}>{c ? `${x(l)}` : ""}<span className="block text-[9px] text-neutral-300/70">{c ? `n=${c.n}` : ""}</span></td>;
      })}</tr>))}</tbody></table>
      <p className="text-[11px] text-neutral-500 mt-2">Colour = median views vs your overall median. Green better, amber worse. Cells with n&lt;3 are noise.</p></div>
  );
}

function Th({ id, sort, desc, onSort, children }: { id: SortKey; sort: SortKey; desc: boolean; onSort: (id: SortKey) => void; children: string }) {
  return (
    <th className="py-2 pr-3 font-medium cursor-pointer select-none whitespace-nowrap hover:text-neutral-200" onClick={() => onSort(id)}>
      {children}{sort === id && (desc ? <ArrowDown className="inline w-3 h-3 ml-0.5" /> : <ArrowUp className="inline w-3 h-3 ml-0.5" />)}</th>);
}
type SortKey = "posted_at" | "views" | "er" | "save_rate" | "outlier_x" | "full_watch_pct" | "duration_s";
function VideosTable({ videos, studio }: { videos: VideoRow[]; studio: boolean }) {
  const [sort, setSort] = useState<SortKey>("posted_at");
  const [desc, setDesc] = useState(true);
  const [pillar, setPillar] = useState("all");
  const pillars = useMemo(() => ["all", ...Array.from(new Set(videos.map((v) => v.pillar)))], [videos]);
  const rows = useMemo(() => {
    const r = videos.filter((v) => pillar === "all" || v.pillar === pillar);
    return [...r].sort((a, b) => { const av = (a[sort] ?? -Infinity) as number | string, bv = (b[sort] ?? -Infinity) as number | string; return (av > bv ? 1 : av < bv ? -1 : 0) * (desc ? -1 : 1); });
  }, [videos, sort, desc, pillar]);
  const onSort = (id: SortKey) => { if (sort === id) setDesc(!desc); else { setSort(id); setDesc(true); } };
  return (
    <div>
      <div className="flex gap-2 mb-3 flex-wrap">{pillars.map((p) => <button key={p} onClick={() => setPillar(p)} className={`text-xs px-2.5 py-1 rounded-full border ${pillar === p ? "border-rose-500 text-rose-400" : "border-neutral-800 text-neutral-400 hover:text-neutral-200"}`}>{p}</button>)}</div>
      <div className="overflow-x-auto"><table className="w-full text-xs">
        <thead className="text-neutral-500 text-left"><tr><Th sort={sort} desc={desc} onSort={onSort} id="posted_at">Posted</Th><th className="pr-3">Video</th><Th sort={sort} desc={desc} onSort={onSort} id="duration_s">Length</Th><Th sort={sort} desc={desc} onSort={onSort} id="views">Views</Th><Th sort={sort} desc={desc} onSort={onSort} id="er">ER</Th><Th sort={sort} desc={desc} onSort={onSort} id="save_rate">Saves</Th><Th sort={sort} desc={desc} onSort={onSort} id="outlier_x">vs your norm</Th>{studio && <Th sort={sort} desc={desc} onSort={onSort} id="full_watch_pct">Watched fully</Th>}<th /></tr></thead>
        <tbody className="divide-y divide-neutral-800">{rows.slice(0, 60).map((v) => (
          <tr key={v.video_id} className="hover:bg-neutral-800/40 align-top">
            <td className="py-2 pr-3 whitespace-nowrap text-neutral-400">{dshort(v.posted_at)}</td>
            <td className="pr-3 max-w-xs"><p className="truncate text-neutral-200">{v.caption || "(no caption)"}</p><div className="flex gap-1 mt-1"><Badge tone="rose">{v.pillar}</Badge>{!v.mature && <Badge tone="amber">still gaining</Badge>}</div></td>
            <td className="pr-3 text-neutral-400">{v.duration_s ?? "–"}s</td><td className="pr-3 text-neutral-100 font-medium">{k(v.views)}</td><td className="pr-3">{pct(v.er)}</td>
            <td className="pr-3">{v.save_rate == null ? "–" : pct(v.save_rate)}</td>
            <td className={`pr-3 font-medium ${v.outlier_x && v.outlier_x >= 2 ? "text-emerald-400" : v.outlier_x && v.outlier_x < 0.6 ? "text-amber-400" : ""}`}>{x(v.outlier_x)}</td>
            {studio && <td className="pr-3">{v.full_watch_pct == null ? "–" : pct(v.full_watch_pct, 0)}</td>}
            <td>{v.url && <a href={v.url} target="_blank" rel="noreferrer" aria-label="Open video"><ExternalLink className="w-3.5 h-3.5 text-neutral-400 hover:text-white" /></a>}</td></tr>))}</tbody></table></div>
    </div>
  );
}

export default function Analytics({ a }: { a: A }) {
  if (a.empty) return <Empty>No analytics yet. Run the agent first.</Empty>;
  const perf = a.performance.map((p) => ({ ...p, label: p.day }));
  return (
    <div className="space-y-6">
      <Card>
        <H sub="Bars = views per video, dotted line = your own typical video at that point. Taller than the line = beat your norm. Right axis = engagement rate.">Performance of your last {perf.length} videos</H>
        <div className="h-72"><ResponsiveContainer width="100%" height="100%"><ComposedChart data={perf}>
          <CartesianGrid stroke="#262626" vertical={false} strokeDasharray="3 3" />
          <XAxis dataKey="label" stroke="#737373" fontSize={10} tickLine={false} axisLine={false} minTickGap={16} />
          <YAxis yAxisId="l" stroke="#737373" fontSize={11} tickLine={false} axisLine={false} tickFormatter={(v: number) => k(v)} width={40} />
          <YAxis yAxisId="r" orientation="right" stroke="#10b981" fontSize={11} tickLine={false} axisLine={false} tickFormatter={(v: number) => `${v}%`} width={40} />
          <Tooltip {...chartTip} labelFormatter={(_, p) => (p?.[0]?.payload?.caption ?? "").slice(0, 60)} />
          <Bar isAnimationActive={false} yAxisId="l" dataKey="views" name="Views" fill="#e11d48" radius={[3, 3, 0, 0]} />
          <Line isAnimationActive={false} yAxisId="l" dataKey="baseline" name="Your norm" stroke="#a3a3a3" strokeDasharray="4 4" dot={false} />
          <Line isAnimationActive={false} yAxisId="r" dataKey="er" name="Engagement %" stroke="#10b981" strokeWidth={2} dot={{ r: 2 }} />
        </ComposedChart></ResponsiveContainer></div>
      </Card>

      <div className="grid lg:grid-cols-2 gap-6">
        <Card><H sub="Median views per bucket. Badge = vs your overall median. Pale bars = fewer than 5 videos.">Best video length</H><LiftBars rows={toRows(a.breakdown.duration)} fmt={k} /></Card>
        <Card><H sub="Which kind of content earns the most views for you.">Content pillars</H><LiftBars rows={toRows(a.breakdown.pillar)} fmt={k} /></Card>
        <Card><H sub="Detected from caption text (spoken hooks need transcripts).">Caption hook style</H><LiftBars rows={toRows(a.breakdown.hook)} fmt={k} /></Card>
        <Card><H>Formats</H><LiftBars rows={toRows(a.breakdown.format)} fmt={k} /></Card>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <Card><H sub={`When you post, in ${a.timezone}`}>Best time to post</H><Heatmap cells={a.heatmap} /></Card>
        <Card><H sub="Posts per week over the last 12 weeks.">Consistency</H>
          <div className="h-48"><ResponsiveContainer width="100%" height="100%"><BarChart data={a.cadence.weekly}><XAxis dataKey="week_start" tickFormatter={(v: string) => v.slice(5)} stroke="#737373" fontSize={10} tickLine={false} axisLine={false} /><YAxis allowDecimals={false} stroke="#737373" fontSize={11} tickLine={false} axisLine={false} width={24} /><Tooltip {...chartTip} /><Bar isAnimationActive={false} dataKey="posts" fill="#e11d48" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer></div>
          <p className="text-xs text-neutral-400 mt-2">Longest gap in the last 30 days: <b className="text-neutral-200">{a.cadence.longest_gap_30d ?? "–"} days</b></p></Card>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2"><H sub="Correlation, not proof. Needs n≥3 per tag.">Hashtags tied to your reach</H>
          {a.hashtags.length ? <div className="flex flex-wrap gap-2">{a.hashtags.map((t) => <span key={t.tag} className={`text-xs px-2.5 py-1 rounded-full border ${t.generic ? "border-neutral-800 text-neutral-500" : (t.lift ?? 0) >= 1.2 ? "border-emerald-500/40 text-emerald-300" : "border-neutral-700 text-neutral-300"}`}>#{t.tag} <b>{x(t.lift)}</b> <span className="text-neutral-500">n={t.n}</span></span>)}</div> : <Empty>Use each tag 3+ times to see its effect.</Empty>}</Card>
        <Card><H>Sounds</H>
          <ul className="text-xs space-y-2 text-neutral-300">
            {a.sounds.original && <li>Original audio: <b>{k(a.sounds.original.median_views)}</b> median · {x(a.sounds.original.lift)} (n={a.sounds.original.n})</li>}
            {a.sounds.other && <li>Library/trending sounds: <b>{k(a.sounds.other.median_views)}</b> median · {x(a.sounds.other.lift)} (n={a.sounds.other.n})</li>}
            {a.sounds.top.slice(0, 4).map((s) => <li key={s.sound} className="text-neutral-400">♪ {s.sound} · {k(s.median_views)} (n={s.n})</li>)}
            {!a.sounds.original && !a.sounds.other && <li className="text-neutral-500">No sound data yet.</li>}</ul></Card>
      </div>

      <Card><H sub={a.has_studio ? `Based on ${a.studio?.n} videos from your TikTok Studio export.` : "Only you can see this inside TikTok Studio. Import your export in the Data tab."}>Retention & traffic</H>
        {a.studio ? (<div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-center">
            {[["Watched to the end", pct(a.studio.median_full_watch_pct, 0)], ["Avg watch time", a.studio.median_avg_watch_s != null ? `${a.studio.median_avg_watch_s.toFixed(1)}s` : "–"],
              ["Share of length watched", a.studio.median_avg_watch_ratio != null ? pct(a.studio.median_avg_watch_ratio * 100, 0) : "–"], ["Views from For You", pct(a.studio.median_for_you_pct, 0)]].map(([l, v]) => (
              <div key={l} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3"><p className="text-xl font-bold">{v}</p><p className="text-[11px] text-neutral-400">{l}</p></div>))}</div>
          <div className="grid md:grid-cols-2 gap-4 text-xs">
            {([["Best retention (copy these)", a.studio.best_retention, "text-emerald-400"], ["Weakest retention (fix the opening)", a.studio.worst_retention, "text-amber-400"]] as const).map(([t, rows, c]) => (
              <div key={t}><p className={`font-semibold mb-2 ${c}`}>{t}</p><ul className="space-y-1.5">{rows.map((r, i) => <li key={i} className="text-neutral-300"><span className="truncate block">{r.caption || "(no caption)"}</span><span className="text-neutral-500">{pct(r.full_watch_pct, 0)} watched fully · {r.avg_watch_s ?? "–"}s of {r.duration_s ?? "–"}s</span></li>)}</ul></div>))}</div></div>) : <Empty>No Studio export imported yet.</Empty>}
      </Card>

      {a.velocity.length > 0 && <Card><H sub="Views gained per day between your last two snapshots. A video that is still climbing may deserve a follow-up.">Still growing</H>
        <ul className="grid md:grid-cols-2 gap-2 text-xs">{a.velocity.slice(0, 6).map((v) => <li key={v.video_id} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3"><p className="truncate text-neutral-200">{v.caption || "(no caption)"}</p><p className="text-emerald-400 mt-1">+{k(v.velocity)}/day <span className="text-neutral-500">· {k(v.views)} total · {v.age_days.toFixed(0)}d old</span></p></li>)}</ul></Card>}

      {a.studio_daily.length > 1 && <Card><H sub="From your Studio overview export.">Daily views (Studio)</H><div className="h-48"><ResponsiveContainer width="100%" height="100%"><LineChart data={a.studio_daily}><XAxis dataKey="day" tickFormatter={(v: string) => v.slice(5)} stroke="#737373" fontSize={10} tickLine={false} axisLine={false} /><YAxis stroke="#737373" fontSize={11} tickLine={false} axisLine={false} width={40} tickFormatter={(v: number) => k(v)} /><Tooltip {...chartTip} /><Line isAnimationActive={false} dataKey="views" stroke="#e11d48" dot={false} strokeWidth={2} /><Line isAnimationActive={false} dataKey="profile_views" stroke="#38bdf8" dot={false} /></LineChart></ResponsiveContainer></div></Card>}

      <Card><H sub="Click a column to sort. “vs your norm” = views ÷ your median of your last 30 mature videos (needs 5+).">All your videos</H><VideosTable videos={a.videos} studio={a.has_studio} /></Card>
    </div>
  );
}
