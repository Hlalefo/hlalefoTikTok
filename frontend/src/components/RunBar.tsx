"use client";
import { CheckCircle2, CircleDashed, Loader2, RefreshCw, SkipForward, XCircle } from "lucide-react";
import type { Status } from "@/types/analytics";
import { ago } from "@/lib/fmt";

export default function RunBar({ status, busy, onRun }: { status: Status; busy: boolean; onRun: () => void }) {
  const run = status.last_run;
  const running = status.running || busy;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <button onClick={onRun} disabled={running}
          className="inline-flex items-center gap-2 bg-rose-600 hover:bg-rose-500 disabled:opacity-60 px-4 py-2.5 rounded-lg font-medium text-sm transition">
          <RefreshCw className={`w-4 h-4 ${running ? "animate-spin" : ""}`} />{running ? "Agent running…" : "Run agent now"}
        </button>
        <p className="text-xs text-neutral-400">
          Last successful run: <b className="text-neutral-200">{ago(status.hours_since_success)}</b>
          {status.next_scheduled && <> · next automatic run {new Date(status.next_scheduled).toLocaleString("en-ZA", { weekday: "short", hour: "2-digit", minute: "2-digit" })}</>}
        </p>
      </div>
      {running && run && (
        <ol className="bg-neutral-900 border border-neutral-800 rounded-lg p-3 space-y-1.5 text-xs">
          {run.steps.map((s, i) => (
            <li key={i} className="flex items-center gap-2">
              {s.status === "done" ? <CheckCircle2 className="w-4 h-4 text-emerald-400" /> : s.status === "failed" ? <XCircle className="w-4 h-4 text-red-400" /> :
                s.status === "skipped" ? <SkipForward className="w-4 h-4 text-neutral-500" /> : <Loader2 className="w-4 h-4 animate-spin text-rose-400" />}
              <span className="text-neutral-200">{s.name}</span><span className="text-neutral-500 truncate">{s.detail}</span>
            </li>
          ))}
          {run.steps.length === 0 && <li className="flex items-center gap-2 text-neutral-400"><CircleDashed className="w-4 h-4" />Starting…</li>}
        </ol>
      )}
    </div>
  );
}
