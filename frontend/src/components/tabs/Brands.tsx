"use client";
import { useState } from "react";
import { CheckCircle2, Circle, Info, Loader2, Send, Trash2 } from "lucide-react";
import { api, post } from "@/lib/api";
import type { Lead, MediaKit, Pitch, Readiness } from "@/types/analytics";
import { Badge, Card, CopyButton, Empty, H } from "@/components/ui";
import { k, pct } from "@/lib/fmt";

const STATUSES = ["idea", "pitched", "replied", "negotiating", "won", "lost"];
const inputCls = "w-full bg-neutral-950 border border-neutral-800 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-rose-500";

export default function Brands({ readiness, kit, leads, setLeads, reload }: { readiness: Readiness; kit: MediaKit; leads: Lead[]; setLeads: (l: Lead[]) => void; reload: () => void }) {
  const [brand, setBrand] = useState(""); const [vertical, setVertical] = useState("Beauty & Skincare");
  const [deliv, setDeliv] = useState("1x TikTok video"); const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false); const [pitch, setPitch] = useState<Pitch | null>(null); const [err, setErr] = useState<string | null>(null);

  const kitText = `CREATOR MEDIA KIT: @${kit.handle ?? ""}${kit.city ? ` (${kit.city})` : ""}
• Followers: ${k(kit.followers)}
• Typical views per video: ${k(kit.median_views)}
• Engagement rate (median, last 10): ${pct(kit.median_er)}
• Posting rhythm: ${kit.posts_per_week ?? "–"} posts/week
• Views on posts from the last 28 days: ${k(kit.views_28d)}
• Strongest content pillar: ${kit.top_pillar ?? "–"}${kit.full_watch_pct != null ? `\n• Watched to the end (median): ${pct(kit.full_watch_pct, 0)}` : ""}
(Figures from the creator's own analytics; send a TikTok Studio screenshot on request.)`;

  const gen = async (e: React.FormEvent) => {
    e.preventDefault(); if (!brand.trim()) return; setBusy(true); setErr(null);
    try { setPitch(await post<Pitch>("/pitch", { brand, vertical, deliverables: deliv, notes, save_lead: true })); reload(); }
    catch (e2) { setErr(e2 instanceof Error ? e2.message : "Failed"); } finally { setBusy(false); }
  };
  const setStatus = async (id: number, status: string) => setLeads(await api<Lead[]>(`/leads/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }));
  const del = async (id: number) => setLeads(await api<Lead[]>(`/leads/${id}`, { method: "DELETE" }));

  return (
    <div className="space-y-6">
      <div className="grid lg:grid-cols-5 gap-6">
        <Card className="lg:col-span-3">
          <H sub={readiness.caveat} right={<span className="text-3xl font-bold text-rose-400">{readiness.score ?? "–"}<span className="text-sm text-neutral-500">/100</span></span>}>Brand readiness</H>
          <ul className="space-y-3">{readiness.components.map((c) => (
            <li key={c.name}><div className="flex justify-between text-xs mb-1"><span className="text-neutral-200">{c.name}</span><span className="text-neutral-400">{c.score}/{c.max}</span></div>
              <div className="h-2 bg-neutral-800 rounded"><div className="h-full bg-rose-500 rounded" style={{ width: `${(c.score / c.max) * 100}%` }} /></div><p className="text-[11px] text-neutral-500 mt-1">{c.detail}</p></li>))}</ul>
        </Card>
        <Card className="lg:col-span-2">
          <H sub={readiness.gates_source}>TikTok One routes</H>
          <ul className="space-y-4">{readiness.gates.map((g) => (
            <li key={g.name}><div className="flex items-center gap-2 text-sm">{g.kind === "info" ? <Info className="w-4 h-4 text-sky-400" /> : g.met ? <CheckCircle2 className="w-4 h-4 text-emerald-400" /> : <Circle className="w-4 h-4 text-neutral-600" />}<span className="font-medium">{g.name}</span></div>
              <p className="text-xs text-neutral-400 ml-6">{g.needs}</p>
              {g.kind !== "info" && g.target != null && <><div className="ml-6 mt-1.5 h-1.5 bg-neutral-800 rounded"><div className={`h-full rounded ${g.met ? "bg-emerald-500" : "bg-rose-500"}`} style={{ width: `${Math.min(100, (g.current / g.target) * 100)}%` }} /></div>
              <p className="ml-6 text-[11px] text-neutral-500 mt-1">{g.current}/{g.target} followers{g.met ? " · reached, now make sure you’ve signed up in the app" : ""}</p></>}
              {g.kind === "info" && <p className="ml-6 text-[11px] text-neutral-500 mt-1">TikTok doesn’t say how agencies choose whom to invite. A clear niche and an up-to-date media kit (below) can only help.</p>}</li>))}</ul>
          <p className="text-[11px] text-neutral-500 mt-4">Each campaign also sets its own requirements, so meeting a follower minimum doesn’t guarantee a match.</p>
        </Card>
      </div>

      <div className="grid lg:grid-cols-5 gap-6">
        <Card className="lg:col-span-2">
          <H right={<CopyButton text={kitText} label="Copy kit" />} sub="Auto-updated from your own data. Only your real numbers.">Media kit snapshot</H>
          <pre className="whitespace-pre-wrap text-xs text-neutral-300 bg-neutral-950 border border-neutral-800 rounded-lg p-4 font-sans leading-relaxed">{kitText}</pre>
        </Card>
        <Card className="lg:col-span-3">
          <H sub="Drafts a short pitch using only the numbers in your media kit, and saves the brand to your tracker.">Pitch generator</H>
          <form onSubmit={gen} className="space-y-3">
            <div className="grid sm:grid-cols-2 gap-3">
              <input className={inputCls} placeholder="Brand (e.g. a local skincare label)" value={brand} onChange={(e) => setBrand(e.target.value)} required />
              <select className={inputCls} value={vertical} onChange={(e) => setVertical(e.target.value)}>{["Beauty & Skincare", "Fragrance", "Makeup", "Fashion & Footwear", "Lifestyle & Home", "Vlog integration"].map((o) => <option key={o}>{o}</option>)}</select></div>
            <input className={inputCls} value={deliv} onChange={(e) => setDeliv(e.target.value)} placeholder="Deliverables" />
            <textarea className={inputCls} rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Anything specific? (a product you love, a contact name…)" />
            <button disabled={busy} className="inline-flex items-center gap-2 bg-rose-600 hover:bg-rose-500 disabled:opacity-60 px-4 py-2 rounded-lg text-sm font-medium">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}Draft pitch</button>
          </form>
          {err && <p className="text-xs text-red-400 mt-3">{err}</p>}
          {pitch && <div className="mt-4 bg-neutral-950 border border-neutral-800 rounded-lg p-4 space-y-3 text-sm">
            <div className="flex justify-between"><Badge tone={pitch._ai ? "blue" : "neutral"}>{pitch._ai ? "AI draft" : "template draft"}</Badge><CopyButton text={`Subject: ${pitch.subject_line}\n\n${pitch.email_body}`} label="Copy email" /></div>
            <p className="font-medium">{pitch.subject_line}</p><p className="whitespace-pre-wrap text-neutral-300">{pitch.email_body}</p>
            <p className="text-xs text-neutral-400"><b>Concept:</b> {pitch.creative_concept}</p><p className="text-xs text-neutral-500"><b>Follow-up:</b> {pitch.follow_up}</p></div>}
        </Card>
      </div>

      <Card><H sub="Move brands through the funnel. “won” rows are your portfolio proof.">Outreach tracker</H>
        {leads.length === 0 ? <Empty>No brands yet. Generate a pitch above and it appears here.</Empty> :
          <ul className="divide-y divide-neutral-800">{leads.map((l) => (
            <li key={l.id} className="py-3 flex items-center gap-3 flex-wrap"><div className="min-w-0 flex-1"><p className="text-sm font-medium">{l.brand}</p><p className="text-xs text-neutral-500">{l.vertical} · updated {new Date(l.updated_at).toLocaleDateString("en-ZA")}</p></div>
              <select value={l.status} onChange={(e) => setStatus(l.id, e.target.value)} className="bg-neutral-950 border border-neutral-800 rounded-lg px-2 py-1.5 text-xs">{STATUSES.map((s) => <option key={s}>{s}</option>)}</select>
              <button onClick={() => del(l.id)} aria-label={`Delete ${l.brand}`} className="p-1.5 text-neutral-500 hover:text-red-400"><Trash2 className="w-4 h-4" /></button></li>))}</ul>}
      </Card>
    </div>
  );
}
