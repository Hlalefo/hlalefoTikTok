"use client";
import { ExternalLink } from "lucide-react";
import type { Analytics as A, Discovery, Status } from "@/types/analytics";
import Discover from "@/components/tabs/Discover";
import Aspiration from "@/components/tabs/Aspiration";
import { Badge, Card, Empty, H, LiftBars } from "@/components/ui";
import { k, pct, x } from "@/lib/fmt";

const LABELS: Record<string, string> = { pillar: "Content pillar", hook: "Caption hook", format: "Format", dur_bucket: "Length", block: "Time of day" };

export default function Niche({ a, status, disc, reload }: { a: A; status: Status; disc: Discovery; reload: () => void }) {
  const noPeers = a.niche_counts.peer_videos === 0 && a.niche_counts.niche_videos === 0;
  const discover = <Discover disc={disc} reload={reload} searching={status.discovery_running} />;
  if (a.empty || noPeers) return (
    <div className="space-y-6">{discover}<Empty>
      No niche data yet. Add <b>real</b> creators to <code>COMPETITOR_HANDLES</code> and an <code>APIFY_API_TOKEN</code> in <code>backend/.env</code> (or use DEMO_MODE), then run the agent.
      <br />Peers configured: {status.sources.peers_configured} · hashtags: {status.sources.niche_hashtags.join(", ") || "none"}
    </Empty></div>);
  const pats = a.patterns.patterns;
  return (
    <div className="space-y-6">
      {discover}
      <Aspiration a={a.aspiration} />
      <Card>
        <H sub="Reach ratio = a typical post’s views ÷ followers. Above 100% means posts travel beyond the creator’s own audience.">You vs creators like you</H>
        <div className="overflow-x-auto"><table className="w-full text-xs">
          <thead className="text-neutral-500 text-left"><tr><th className="py-2 pr-3">Creator</th><th className="pr-3">Followers</th><th className="pr-3">Growth/wk</th><th className="pr-3">Typical views</th><th className="pr-3">Reach ratio</th><th className="pr-3">ER</th><th className="pr-3">Posts/wk</th><th className="pr-3">Most-posted pillar</th><th>Best video</th></tr></thead>
          <tbody className="divide-y divide-neutral-800">{a.peers.map((p) => (
            <tr key={p.handle} className={p.is_me ? "bg-rose-500/5" : ""}>
              <td className="py-2.5 pr-3 font-medium text-neutral-100">@{p.handle} {p.is_me && <Badge tone="rose">you</Badge>}{p.tier === "international" && <Badge tone="blue">intl</Badge>}</td>
              <td className="pr-3">{k(p.followers)}</td><td className="pr-3">{p.growth_pct_per_week == null ? "–" : pct(p.growth_pct_per_week)}</td>
              <td className="pr-3">{k(p.median_views)}</td><td className="pr-3">{p.reach_ratio == null ? "–" : pct(p.reach_ratio * 100, 0)}</td>
              <td className="pr-3">{pct(p.median_er)}</td><td className="pr-3">{p.posts_per_week ?? "–"}</td><td className="pr-3">{p.top_pillar ?? "–"}</td>
              <td>{p.best_video_url ? <a href={p.best_video_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">{k(p.best_video_views)} <ExternalLink className="w-3 h-3" /></a> : "–"}</td></tr>))}</tbody></table></div>
      </Card>

      <Card>
        <H sub={<>What do breakout videos have in common? Based on ${a.patterns.n_breakouts} breakouts out of ${a.patterns.n_pool} scanned. Lift = how over-represented the trait is among breakouts. A breakout is {a.thresholds.breakout_x}×+ the creator’s own norm (or views {a.thresholds.reach_x}×+ their followers when there is no baseline). These cut-offs are my heuristics; tune BREAKOUT_X in .env.</>}>Winning patterns in your niche</H>
        {Object.keys(pats).length === 0 ? <Empty>Need at least 3 breakouts across 10+ scanned videos. Add more peers or hashtags.</Empty> :
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">{Object.entries(pats).filter(([, v]) => v.length).map(([col, rows]) => (
            <div key={col}><p className="text-xs uppercase tracking-wider text-neutral-500 mb-3">{LABELS[col] ?? col}</p>
              <LiftBars rows={rows.map((r) => ({ key: r.key, n: r.n, value: r.breakout_share, lift: r.lift }))} fmt={(n) => (n == null ? "–" : `${n.toFixed(0)}% of breakouts`)} /></div>))}</div>}
      </Card>

      <div className="grid lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2"><H sub="Videos that beat their creator’s norm. Open them, then remake the idea in your own style. Never copy.">Breakout feed</H>
          <div className="grid md:grid-cols-2 gap-3">{a.breakouts.slice(0, 8).map((v) => (
            <div key={v.video_id} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3 flex flex-col gap-2">
              <div className="flex justify-between items-center"><span className="text-sm font-semibold text-rose-400">@{v.handle}</span><Badge tone="amber">{v.outlier_x ? `${x(v.outlier_x)} their norm` : `${x(v.reach_ratio)} their followers`}</Badge></div>
              <p className="text-xs text-neutral-300 line-clamp-3">{v.caption || "(no caption)"}</p>
              <div className="flex flex-wrap gap-1"><Badge>{v.pillar}</Badge><Badge>{v.hook}</Badge><Badge>{v.dur_bucket}</Badge></div>
              <div className="flex justify-between text-[11px] text-neutral-400 pt-2 border-t border-neutral-800"><span>{k(v.views)} views · {pct(v.er)} ER{v.save_rate != null ? ` · ${pct(v.save_rate)} saves` : ""}</span>{v.url && <a href={v.url} target="_blank" rel="noreferrer" className="text-white inline-flex items-center gap-1 hover:underline">Watch <ExternalLink className="w-3 h-3" /></a>}</div></div>))}
          </div>{a.breakouts.length === 0 && <Empty>No breakouts detected yet.</Empty>}</Card>
        <Card><H sub="Non-generic hashtags on niche videos, by median views.">Niche hashtags</H>
          {a.niche_hashtags.length ? <LiftBars rows={a.niche_hashtags.slice(0, 10).map((t) => ({ key: "#" + t.tag, n: t.n, value: t.median_views, lift: t.lift }))} fmt={k} /> : <Empty>Add NICHE_HASHTAGS and an Apify token.</Empty>}</Card>
      </div>
    </div>
  );
}
