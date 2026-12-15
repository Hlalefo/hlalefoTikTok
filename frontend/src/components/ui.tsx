"use client";
import { useState, type ReactNode } from "react";
import { AlertTriangle, Check, Copy, Info, Lightbulb, Trophy } from "lucide-react";
import type { Conf, Kind } from "@/types/analytics";

export const Card = ({ children, className = "" }: { children: ReactNode; className?: string }) => (
  <section className={`bg-neutral-900 border border-neutral-800 rounded-xl p-5 ${className}`}>{children}</section>
);
export const H = ({ children, sub, right }: { children: ReactNode; sub?: ReactNode; right?: ReactNode }) => (
  <div className="flex items-start justify-between gap-3 mb-4">
    <div><h2 className="text-base font-semibold text-neutral-100">{children}</h2>{sub && <p className="text-xs text-neutral-400 mt-0.5 max-w-3xl">{sub}</p>}</div>{right}
  </div>
);
export const Stat = ({ label, value, sub, tone = "" }: { label: string; value: ReactNode; sub?: ReactNode; tone?: string }) => (
  <Card className="!p-4"><p className="text-xs text-neutral-400">{label}</p><p className={`text-2xl font-bold mt-1 ${tone}`}>{value}</p>{sub && <p className="text-xs text-neutral-500 mt-1">{sub}</p>}</Card>
);
export const Badge = ({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "rose" | "green" | "amber" | "red" | "blue" }) => {
  const t = { neutral: "bg-neutral-800 text-neutral-300", rose: "bg-rose-500/10 text-rose-400", green: "bg-emerald-500/10 text-emerald-400",
    amber: "bg-amber-500/10 text-amber-400", red: "bg-red-500/10 text-red-400", blue: "bg-sky-500/10 text-sky-400" }[tone];
  return <span className={`inline-block text-[11px] font-medium px-2 py-0.5 rounded-full ${t}`}>{children}</span>;
};
export const ConfBadge = ({ c }: { c: Conf }) => <Badge tone={c === "high" ? "green" : c === "medium" ? "amber" : "red"}>{c} confidence</Badge>;
export const KindIcon = ({ kind }: { kind: Kind }) => {
  const cls = "w-4 h-4 shrink-0 mt-0.5";
  if (kind === "win") return <Trophy className={`${cls} text-emerald-400`} />;
  if (kind === "warning") return <AlertTriangle className={`${cls} text-amber-400`} />;
  if (kind === "opportunity") return <Lightbulb className={`${cls} text-rose-400`} />;
  return <Info className={`${cls} text-sky-400`} />;
};
export const Empty = ({ children }: { children: ReactNode }) => (
  <div className="border border-dashed border-neutral-800 rounded-lg p-6 text-sm text-neutral-400 text-center">{children}</div>
);
export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button onClick={() => { navigator.clipboard.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500); }); }}
      className="inline-flex items-center gap-1.5 text-xs bg-neutral-800 hover:bg-neutral-700 px-2.5 py-1.5 rounded-lg transition">
      {done ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}{done ? "Copied" : label}
    </button>
  );
}
/** Horizontal bar list used for "what works" breakdowns. Bar = median views; badge = lift vs the creator's own median. */
export function LiftBars({ rows, fmt, empty = "Not enough data yet" }: { rows: { key: string; n: number; value: number | null; lift: number | null; conf?: Conf }[]; fmt: (n: number | null) => string; empty?: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value ?? 0));
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.key}>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-neutral-200">{r.key} <span className="text-neutral-500">· n={r.n}</span></span>
            <span className="text-neutral-400">{fmt(r.value)}{r.lift != null && <b className={`ml-2 ${r.lift >= 1.2 ? "text-emerald-400" : r.lift <= 0.8 ? "text-amber-400" : "text-neutral-300"}`}>{r.lift.toFixed(1)}×</b>}</span>
          </div>
          <div className="h-2 rounded bg-neutral-800 overflow-hidden"><div className={`h-full rounded ${r.n < 5 ? "bg-rose-500/40" : "bg-rose-500"}`} style={{ width: `${Math.max(3, ((r.value ?? 0) / max) * 100)}%` }} /></div>
        </li>
      ))}
    </ul>
  );
}
export const chartTip = { contentStyle: { backgroundColor: "#0a0a0a", borderColor: "#262626", borderRadius: 8, fontSize: 12, color: "#f5f5f5" } };
