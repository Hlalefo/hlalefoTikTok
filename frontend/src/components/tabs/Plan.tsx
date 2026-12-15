"use client";
import { useState } from "react";
import { Camera, CheckCircle2, FlaskConical, SkipForward } from "lucide-react";
import { post } from "@/lib/api";
import type { PlanItem } from "@/types/analytics";
import { Badge, Card, CopyButton, Empty, H } from "@/components/ui";
import { dlong } from "@/lib/fmt";

const STATES = [["planned", "To film", Camera], ["filmed", "Filmed", Camera], ["posted", "Posted", CheckCircle2], ["skipped", "Skip", SkipForward]] as const;

export default function Plan({ plan, openScript, reload, aiUsed }: { plan: PlanItem[]; openScript: (p: PlanItem) => void; reload: () => void; aiUsed: boolean }) {
  const [busy, setBusy] = useState<number | null>(null);
  if (!plan.length) return <Empty>No plan yet. Run the agent.</Empty>;
  const done = plan.filter((p) => p.status === "posted").length;
  const setStatus = async (id: number, status: string) => { setBusy(id); try { await post(`/plan/${id}/status`, { status }); reload(); } finally { setBusy(null); } };
  return (
    <div className="space-y-5">
      <Card className="flex items-center justify-between gap-4 flex-wrap">
        <div><H sub="Dates and times come from your own best posting windows; the ideas come from your winning patterns and the niche’s breakouts.">This week’s content plan</H></div>
        <div className="flex items-center gap-3"><Badge tone={aiUsed ? "blue" : "neutral"}>{aiUsed ? "AI ideas" : "template ideas (start Ollama for custom ones)"}</Badge><span className="text-sm text-neutral-300">{done}/{plan.length} posted</span></div>
      </Card>
      <div className="grid lg:grid-cols-2 gap-5">
        {plan.map((p) => (
          <Card key={p.id} className={p.status === "posted" || p.status === "skipped" ? "opacity-60" : ""}>
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2"><Badge tone="rose">{p.pillar}</Badge><Badge>{p.format}</Badge>{p.experiment && <Badge tone="amber"><FlaskConical className="inline w-3 h-3 mr-1" />experiment</Badge>}</div>
              <span className="text-xs text-neutral-400">{dlong(p.plan_date)} · {p.post_time} · ~{p.duration_target_s}s</span></div>
            <p className="text-lg font-semibold mt-3 leading-snug">“{p.hook}”</p>
            <p className="text-sm text-neutral-300 mt-2">{p.concept}</p>
            <ol className="mt-3 space-y-1 text-xs text-neutral-300 list-decimal pl-4">{p.shot_list.map((s, i) => <li key={i}>{s}</li>)}</ol>
            <div className="mt-3 bg-neutral-950 border border-neutral-800 rounded-lg p-3 text-xs space-y-1"><p className="text-neutral-200">{p.caption}</p><p className="text-sky-400">{p.hashtags.map((h) => "#" + h.replace("#", "")).join(" ")}</p><p className="text-neutral-500">Sound: {p.sound_note}</p></div>
            <p className="text-xs text-emerald-400/90 mt-3"><b>Why:</b> {p.why_this_works}</p><p className="text-xs text-amber-300/90 mt-1"><b>Brand angle:</b> {p.brand_angle}</p>
            <p className="text-[11px] text-neutral-500 mt-1">~{p.filming_minutes} min to film · {p.difficulty}</p>
            <div className="flex flex-wrap items-center gap-2 mt-4 pt-3 border-t border-neutral-800">
              <button onClick={() => openScript(p)} className="text-xs bg-rose-600 hover:bg-rose-500 px-3 py-1.5 rounded-lg font-medium">{p.has_script ? "Open script" : "Generate script"}</button>
              <CopyButton text={`${p.caption}\n${p.hashtags.map((h) => "#" + h.replace("#", "")).join(" ")}`} label="Copy caption" />
              <div className="ml-auto flex gap-1">{STATES.map(([s, l]) => <button key={s} disabled={busy === p.id} onClick={() => setStatus(p.id, s)} className={`text-[11px] px-2 py-1 rounded-md border ${p.status === s ? "border-rose-500 text-rose-400" : "border-neutral-800 text-neutral-500 hover:text-neutral-200"}`}>{l}</button>)}</div></div>
          </Card>))}
      </div>
    </div>
  );
}
