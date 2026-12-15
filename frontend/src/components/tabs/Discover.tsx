"use client";
import { useState } from "react";
import { ExternalLink, Loader2, Plus, Search, X } from "lucide-react";
import { post } from "@/lib/api";
import type { Discovery } from "@/types/analytics";
import { Badge, Card, Empty, H } from "@/components/ui";
import { k, pct } from "@/lib/fmt";

const bandTone = (b: string | null) => (b === "similar size" || b === "next step up" ? "green" : b === "much bigger" ? "amber" : "neutral") as "green" | "amber" | "neutral";

export default function Discover({ disc, reload, searching }: { disc: Discovery; reload: () => void; searching: boolean }) {
  const [queries, setQueries] = useState(disc.default_queries.join(", "));
  const [handle, setHandle] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [tier, setTier] = useState<"local" | "international">("local");

  const act = async (h: string, status: "tracked" | "dismissed" | "remove", t: "local" | "international" = tier) => {
    setBusy(h); setMsg(null);
    try { await post("/watch", { handle: h, status, tier: t }); reload(); if (status === "tracked") setMsg(`@${h} is tracked as ${t === "international" ? "an international benchmark" : "a local peer"}. Their posts are pulled on the next agent run. (This does not follow them on TikTok; it only reads their public posts.)`); }
    catch (e) { setMsg(e instanceof Error ? e.message : "Failed"); } finally { setBusy(null); }
  };
  const search = async (q: string) => {
    setMsg(null);
    try { await post("/discover", { queries: q.split(",").map((x) => x.trim()).filter(Boolean) }); reload(); }
    catch (e) { setMsg(e instanceof Error ? e.message : "Failed"); }
  };

  return (
    <Card>
      <H sub="Creators found in your hashtag scans and keyword searches, ranked by how far their typical post travels beyond their followers (reach ratio) and how often they appear. Tracking does not follow anyone on TikTok. It only reads their public posts each day so you can learn from them, and you choose whether each is a local peer or an international benchmark. Size band is relative to your follower count.">Discover creators in your niche</H>

      <div className="grid md:grid-cols-5 gap-3 mb-4">
        <div className="md:col-span-3 flex gap-2">
          <input value={queries} onChange={(e) => setQueries(e.target.value)} aria-label="Search keywords" placeholder="keywords, comma separated" className="flex-1 bg-neutral-950 border border-neutral-800 rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-rose-500" />
          <button onClick={() => search(queries)} disabled={!disc.can_search || searching} title={disc.can_search ? "" : "Needs APIFY_API_TOKEN in backend/.env"}
            className="inline-flex items-center gap-2 bg-rose-600 hover:bg-rose-500 disabled:opacity-50 px-3 py-2 rounded-lg text-xs font-medium whitespace-nowrap">
            {searching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}{searching ? "Searching…" : "Search TikTok"}</button>
        </div>
        <form className="md:col-span-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (handle.trim()) { void act(handle.trim().replace(/^@/, ""), "tracked"); setHandle(""); } }}>
          <input value={handle} onChange={(e) => setHandle(e.target.value)} aria-label="Add a handle" placeholder="@handle to track" className="flex-1 bg-neutral-950 border border-neutral-800 rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-rose-500" />
          <button className="bg-neutral-800 hover:bg-neutral-700 px-3 py-2 rounded-lg text-xs">Add</button></form>
      </div>
      <div className="flex flex-wrap items-center gap-3 mb-4 text-xs">
        <span className="text-neutral-400">Track new creators as:</span>
        {(["local", "international"] as const).map((t) => <button key={t} onClick={() => setTier(t)} className={`px-3 py-1 rounded-full border ${tier === t ? "border-rose-500 text-rose-400" : "border-neutral-800 text-neutral-400 hover:text-neutral-200"}`}>{t === "local" ? "Local peer" : "International benchmark"}</button>)}
        <button onClick={() => { setTier("international"); void search(disc.international_queries.join(", ")); }} disabled={!disc.can_search || searching} title={disc.can_search ? "Searches luxury/international-style phrases" : "Needs APIFY_API_TOKEN"}
          className="ml-auto inline-flex items-center gap-1.5 bg-neutral-800 hover:bg-neutral-700 disabled:opacity-50 px-3 py-1.5 rounded-lg"><Search className="w-3.5 h-3.5" />Search international creators</button>
      </div>
      {!disc.can_search && <p className="text-[11px] text-neutral-500 mb-3">Keyword search needs an Apify token. Candidates still appear from your niche-hashtag scans and demo data, and you can add handles manually.</p>}
      {disc.state.error && <p className="text-xs text-red-400 mb-3">Search failed: {disc.state.error}</p>}
      {disc.state.last && !searching && <p className="text-[11px] text-emerald-400 mb-3">Last search found {disc.state.last.profiles_found} public profiles.</p>}
      {msg && <p className="text-xs text-sky-300 mb-3">{msg}</p>}

      {disc.candidates.length === 0 ? <Empty>No candidates yet. Run the agent with NICHE_HASHTAGS set, or press Search TikTok.</Empty> : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">{disc.candidates.slice(0, 12).map((c) => (
          <div key={c.handle} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3 flex flex-col gap-2">
            <div className="flex items-center justify-between gap-2"><a href={c.url} target="_blank" rel="noreferrer" className="text-sm font-semibold text-rose-400 hover:underline inline-flex items-center gap-1 truncate">@{c.handle}<ExternalLink className="w-3 h-3" /></a>
              {c.band && <Badge tone={bandTone(c.band)}>{c.band}</Badge>}</div>
            {c.bio && <p className="text-xs text-neutral-400 line-clamp-2">{c.bio}</p>}
            <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-neutral-300">
              <span>{k(c.followers)} followers</span>
              {c.reach_ratio != null ? <span>reach {pct(c.reach_ratio * 100, 0)}</span> : <span className="text-neutral-500">{c.videos_seen > 0 ? "follower count unknown" : "no posts scanned yet"}</span>}
              {c.median_views != null && <span>typical {k(c.median_views)} views</span>}
              {c.videos_seen > 0 && <span>{c.videos_seen} posts seen</span>}
              {c.top_pillar && <Badge>{c.top_pillar}</Badge>}</div>
            <div className="flex gap-2 mt-auto pt-2 border-t border-neutral-800">
              <button disabled={busy === c.handle} onClick={() => act(c.handle, "tracked")} className="inline-flex items-center gap-1 text-xs bg-rose-600 hover:bg-rose-500 px-2.5 py-1.5 rounded-lg font-medium"><Plus className="w-3.5 h-3.5" />Track as {tier === "international" ? "international" : "peer"}</button>
              <button disabled={busy === c.handle} onClick={() => act(c.handle, "dismissed")} className="inline-flex items-center gap-1 text-xs text-neutral-400 hover:text-white px-2 py-1.5"><X className="w-3.5 h-3.5" />Not relevant</button></div>
          </div>))}</div>)}

      {disc.tracked.length > 0 && <div className="mt-5 pt-4 border-t border-neutral-800"><p className="text-xs uppercase tracking-wider text-neutral-500 mb-2">Tracked peers ({disc.tracked.length})</p>
        <div className="flex flex-wrap gap-2">{disc.tracked.map((t) => (
          <span key={t.handle} className="inline-flex items-center gap-1.5 text-xs bg-neutral-800 rounded-full pl-3 pr-2 py-1">@{t.handle}<span className={t.tier === "international" ? "text-sky-400" : "text-neutral-500"}>{t.tier === "international" ? "intl" : "local"}</span>{t.followers != null && <span className="text-neutral-500">{k(t.followers)}</span>}
            {t.env ? <span title="Set in backend/.env" className="text-neutral-600">env</span> : <button aria-label={`Stop tracking ${t.handle}`} onClick={() => act(t.handle, "remove")} className="hover:text-red-400"><X className="w-3 h-3" /></button>}</span>))}</div></div>}
    </Card>
  );
}
