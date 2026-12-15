"use client";
import { useEffect, useState } from "react";
import { Loader2, RefreshCw, X } from "lucide-react";
import { post } from "@/lib/api";
import type { PlanItem, Script } from "@/types/analytics";
import { Badge, CopyButton } from "@/components/ui";

export default function ScriptModal({ item, onClose }: { item: PlanItem; onClose: () => void }) {
  const [script, setScript] = useState<Script | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const rewrite = async () => {
    setLoading(true); setErr(null);
    try { setScript(await post<Script>(`/plan/${item.id}/script?regenerate=true`)); }
    catch (e) { setErr(e instanceof Error ? e.message : "Failed"); }
    finally { setLoading(false); }
  };
  useEffect(() => {
    let alive = true;
    post<Script>(`/plan/${item.id}/script?regenerate=false`)
      .then((s) => { if (alive) setScript(s); })
      .catch((e) => { if (alive) setErr(e instanceof Error ? e.message : "Failed"); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [item.id]);

  const text = script ? [`${script.title} (${script.total_seconds}s)`, "",
    ...script.beats.map((b) => `${b.t_start}-${b.t_end}s | ${b.visual} | VO: ${b.voiceover} | Text: ${b.on_screen_text}`), "", `Caption: ${script.caption}`,
    `Hashtags: ${script.hashtags.map((h) => "#" + h.replace("#", "")).join(" ")}`, `CTA: ${script.cta}`].join("\n") : "";

  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-start justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-neutral-900 border border-neutral-800 rounded-xl w-full max-w-3xl my-8 p-6 space-y-5" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div><h3 className="text-lg font-semibold">Filming script: {item.format}</h3>
            <div className="flex gap-2 mt-1"><Badge tone="rose">{item.pillar}</Badge><Badge>{item.duration_target_s}s</Badge>{script && <Badge tone={script._ai ? "blue" : "neutral"}>{script._ai ? "AI written" : "template"}</Badge>}</div></div>
          <button onClick={onClose} aria-label="Close" className="p-1.5 hover:bg-neutral-800 rounded-lg"><X className="w-5 h-5" /></button>
        </div>
        {loading && <p className="flex items-center gap-2 text-sm text-neutral-400"><Loader2 className="w-4 h-4 animate-spin" />Writing your script…</p>}
        {err && <p className="text-sm text-red-400">{err}</p>}
        {script && !loading && (<>
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead className="text-xs text-neutral-500 text-left"><tr><th className="py-2 pr-3">Time</th><th className="pr-3">Shot</th><th className="pr-3">Say</th><th>On-screen text</th></tr></thead>
            <tbody className="divide-y divide-neutral-800">{script.beats.map((b, i) => (
              <tr key={i} className="align-top"><td className="py-2.5 pr-3 whitespace-nowrap text-rose-400 font-mono text-xs">{b.t_start}–{b.t_end}s</td><td className="pr-3 text-neutral-200">{b.visual}</td><td className="pr-3 text-neutral-300">{b.voiceover}</td><td className="text-neutral-400">{b.on_screen_text}</td></tr>))}</tbody></table></div>
          <div className="grid md:grid-cols-2 gap-4 text-sm">
            <div><p className="text-xs uppercase tracking-wider text-neutral-500 mb-1">Light & framing</p><ul className="list-disc pl-4 space-y-1 text-neutral-300">{script.lighting_and_framing.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
            <div><p className="text-xs uppercase tracking-wider text-neutral-500 mb-1">Avoid</p><ul className="list-disc pl-4 space-y-1 text-neutral-300">{script.mistakes_to_avoid.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
          </div>
          <div className="bg-neutral-950 border border-neutral-800 rounded-lg p-3 text-sm space-y-1"><p className="text-neutral-200">{script.caption}</p><p className="text-sky-400 text-xs">{script.hashtags.map((h) => "#" + h.replace("#", "")).join(" ")}</p><p className="text-xs text-neutral-400">CTA: {script.cta}</p></div>
          <div className="flex gap-2"><CopyButton text={text} label="Copy full script" />
            <button onClick={rewrite} className="inline-flex items-center gap-1.5 text-xs bg-neutral-800 hover:bg-neutral-700 px-2.5 py-1.5 rounded-lg"><RefreshCw className="w-3.5 h-3.5" />Rewrite</button></div>
        </>)}
      </div>
    </div>
  );
}
