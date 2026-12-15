"use client";
import { ExternalLink } from "lucide-react";
import type { Aspiration as A } from "@/types/analytics";
import { Badge, Card, Empty, H } from "@/components/ui";
import { k, pct } from "@/lib/fmt";

const f = (v: number | null, fmt: string) => (v == null ? "–" : fmt.replace("{:.0f}", v.toFixed(0)).replace("{:.1f}", v.toFixed(1)));

export default function Aspiration({ a }: { a: A }) {
  if (!a.have_international) return (
    <Card><H sub="Learn what internationally recognised creators do differently, as measured from their public posts.">Benchmark against international creators</H>
      <Empty>No international creators tracked yet. In Discover above, choose <b>International benchmark</b>, then press <b>Search international creators</b> (or add a handle you trust), and run the agent.</Empty></Card>);
  const g = a.groups, mix = (rows?: { key: string; share: number }[]) => (rows ?? []).map((r) => `${r.key} ${r.share.toFixed(0)}%`).join(" · ") || "–";
  return (
    <div className="space-y-6">
      <Card>
        <H sub={a.caveat}>What international creators do differently</H>
        {a.enough ? <ul className="space-y-2 mb-5">{a.differences.slice(0, 7).map((d, i) => <li key={i} className="flex gap-2 text-sm text-neutral-200"><span className={d.direction === "more" ? "text-emerald-400" : "text-amber-400"}>{d.direction === "more" ? "▲" : "▼"}</span>{d.text}</li>)}
          {a.differences.length === 0 && <li className="text-sm text-neutral-400">No large differences yet in what they post. The gap is probably in production quality: use the study list below.</li>}</ul>
          : <p className="text-xs text-amber-300 mb-4">Not enough international videos yet (need 10+). Track 3+ creators so one person’s style doesn’t mislead you.</p>}
        <div className="overflow-x-auto"><table className="w-full text-xs"><thead className="text-neutral-500 text-left"><tr><th className="py-2 pr-3">Metric</th><th className="pr-3">You</th><th className="pr-3">Local peers</th><th className="pr-3 text-sky-400">International</th></tr></thead>
          <tbody className="divide-y divide-neutral-800">{a.rows.map((r) => <tr key={r.metric}><td className="py-2 pr-3 text-neutral-300">{r.metric}</td><td className="pr-3 font-medium text-rose-400">{f(r.me, r.fmt)}</td><td className="pr-3">{f(r.local, r.fmt)}</td><td className="pr-3 text-sky-300">{f(r.international, r.fmt)}</td></tr>)}
            <tr><td className="py-2 pr-3 text-neutral-300">Top pillars</td><td className="pr-3">{mix(g.me?.pillars)}</td><td className="pr-3">{mix(g.local?.pillars)}</td><td className="pr-3">{mix(g.international?.pillars)}</td></tr>
            <tr><td className="py-2 pr-3 text-neutral-300">Top caption hooks</td><td className="pr-3">{mix(g.me?.hooks)}</td><td className="pr-3">{mix(g.local?.hooks)}</td><td className="pr-3">{mix(g.international?.hooks)}</td></tr></tbody></table></div>
        <p className="text-[11px] text-neutral-500 mt-3">Reach ratio is deliberately not compared: a creator with 1M followers and one with 1K are not on the same scale.</p>
      </Card>

      <div className="grid lg:grid-cols-2 gap-6">
        <Card><H sub="Accounts @mentioned in sponsored/gifted posts by creators you track (excluding the creators themselves). These are brands actively working with creators like you, so they double as a pitch list. Verify each is really a brand.">Brand partnership radar</H>
          {a.brand_radar.length === 0 ? <Empty>No sponsored posts with brand mentions found yet.</Empty> : <ul className="divide-y divide-neutral-800">{a.brand_radar.map((b) => (
            <li key={b.account} className="py-2.5 flex items-center justify-between gap-3 text-sm"><div><a href={`https://www.tiktok.com/@${b.account}`} target="_blank" rel="noreferrer" className="text-rose-400 hover:underline">@{b.account}</a><p className="text-[11px] text-neutral-500">{b.creators.length} creator{b.creators.length > 1 ? "s" : ""} · {b.posts} post{b.posts > 1 ? "s" : ""}</p></div>
              {b.url && <a href={b.url} target="_blank" rel="noreferrer" aria-label="Example post" className="text-neutral-500 hover:text-white"><ExternalLink className="w-4 h-4" /></a>}</li>))}</ul>}</Card>
        <Card><H sub="How each international creator operates.">Creators tracked</H>
          <ul className="space-y-3">{a.creators.map((c) => <li key={c.handle} className="text-sm"><div className="flex items-center gap-2"><span className="font-medium">@{c.handle}</span><Badge tone="blue">{k(c.followers)} followers</Badge></div>
            <p className="text-xs text-neutral-400 mt-0.5">{c.posts_per_week.toFixed(1)} posts/week · {pct(c.sponsored_share, 0)} sponsored/gifted · {c.videos} videos scanned{c.brands.length ? ` · brands: ${c.brands.map((b) => "@" + b).join(", ")}` : ""}</p></li>)}</ul></Card>
      </div>

      <Card><H sub="The numbers above can’t see craft. Watch these 6, with the checklist beside you, and write down what each does that you don’t. Learn the technique; don’t copy the content.">Study list</H>
        <div className="grid lg:grid-cols-3 gap-5">
          <ul className="lg:col-span-2 grid md:grid-cols-2 gap-3">{a.study_list.map((v, i) => (
            <li key={i} className="bg-neutral-950 border border-neutral-800 rounded-lg p-3 text-xs space-y-1.5"><div className="flex justify-between"><span className="text-sky-400 font-semibold">@{v.handle}</span>{v.sponsored && <Badge tone="amber">sponsored</Badge>}</div>
              <p className="text-neutral-300 line-clamp-2">{v.caption || "(no caption)"}</p><div className="flex gap-1 flex-wrap"><Badge>{v.pillar}</Badge><Badge>{v.duration_s ?? "–"}s</Badge><Badge>{k(v.views)} views</Badge></div>
              {v.url && <a href={v.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-white hover:underline">Watch <ExternalLink className="w-3 h-3" /></a>}</li>))}</ul>
          <div><p className="text-xs uppercase tracking-wider text-neutral-500 mb-2">Watch checklist</p><ol className="list-decimal pl-4 space-y-1.5 text-xs text-neutral-300">{(a.checklist ?? []).map((c, i) => <li key={i}>{c}</li>)}</ol></div></div></Card>
    </div>
  );
}
