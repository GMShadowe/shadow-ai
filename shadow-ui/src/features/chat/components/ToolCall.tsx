import { useState } from "react";
import { CheckIcon, ChevronIcon, CloseIcon } from "@/components/icons";
import SearchResults from "@/features/display/SearchResults";
import { parseResults, searchLabel } from "@/features/display/searchParse";
import { seconds, useNow } from "@/hooks/useNow";
import type { ToolRun } from "@/types";
import { planOf, planSummary, type Plan } from "./planList";

/* Tools that take long enough to deserve words while they run. */
const RUNNING_LABEL: Record<string, string> = { watch_video: "Watching the video" };

function shorten(value: unknown) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  const flat = (text ?? "").replace(/\s+/g, " ");
  return flat.length > 70 ? flat.slice(0, 70) + "…" : flat;
}

interface ToolCallProps {
  call: ToolRun;
  /** 1-based position in this turn's timeline. */
  step: number;
  /** The newest plan in this reply shows its list without a click. */
  latestPlan?: boolean;
}

/* The task list as a checklist: finished steps ticked and faded, the next one
   marked in the accent, the rest waiting. */
function PlanChecklist({ plan }: { plan: Plan }) {
  return (
    <ol className="space-y-1 border-t border-line px-3 py-2.5">
      {plan.steps.map((text, i) => {
        const state = i < plan.done ? "done" : i === plan.done ? "next" : "todo";
        return (
          <li key={i} className="flex items-start gap-2 text-[12.5px] leading-snug">
            <span
              className={`mt-[2px] grid h-3.5 w-3.5 shrink-0 place-items-center rounded-full border transition-[background-color,border-color] duration-200 ease-smooth ${
                state === "done" ? "border-phosphor bg-phosphor/15" : state === "next" ? "border-signal" : "border-line"
              }`}
            >
              {state === "done" && <CheckIcon width={9} height={9} className="animate-pop text-phosphor" />}
              {state === "next" && <span className="h-1.5 w-1.5 rounded-full bg-signal" />}
            </span>
            <span className={state === "done" ? "text-ink-muted line-through decoration-ink-muted/40" : state === "next" ? "text-ink" : "text-ink-muted"}>
              {text}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/* One step on the reply's tool timeline: a node on the rail, the step
   number, the tool and its arguments, how long it took, and the result
   one click away. Durations are measured in the page, so a chat reopened
   later shows the steps without them rather than a made-up number. */
export default function ToolCall({ call, step, latestPlan = false }: ToolCallProps) {
  const [open, setOpen] = useState(false);
  const plan = call.name === "plan" ? planOf(call.args) : null;
  const running = call.result === null || call.result === undefined;
  const now = useNow(running && !!call.startedAt, 100);
  const result = call.result ?? "";
  const failed = !running && /^(Error|Blocked|Internal error)/.test(result);
  // A finished row must never expand into nothing.
  const body = running || result.trim() ? result : "(this tool returned no output)";
  const results = !running && !failed && call.name === "web_search" ? parseResults(result) : null;
  const args = plan ? planSummary(plan) : Object.entries(call.args || {})
    .filter(([k]) => k !== "auto")
    .map(([k, v]) => `${k}: ${shorten(v)}`)
    .join("  ");
  const took = call.startedAt ? (call.endedAt ?? (running ? now : undefined)) : undefined;
  const lines = result ? result.split("\n").length : 0;

  return (
    <li className="animate-rise relative grid grid-cols-[1.25rem_1fr] gap-x-2.5">
      {/* The node sits on the rail drawn by the list. */}
      <span className="relative z-10 mt-[9px] grid h-[18px] w-[18px] place-items-center rounded-full border border-line bg-bg">
        {running ? (
          <span className="spinner !h-2.5 !w-2.5" aria-label="Running" />
        ) : failed ? (
          <CloseIcon width={10} height={10} className="text-danger" aria-label="Failed" />
        ) : (
          <CheckIcon width={10} height={10} className="text-phosphor" aria-label="Done" />
        )}
      </span>

      <div
        className={`min-w-0 overflow-hidden rounded-xl border transition-[background-color,border-color] duration-150 ${
          open ? "border-ink/15 bg-panel" : failed ? "border-danger/30 bg-danger/[0.05]" : "border-line bg-ink/[0.025]"
        }`}
      >
        <button
          type="button"
          onClick={() => !running && setOpen((o) => !o)}
          aria-expanded={running ? undefined : open}
          aria-disabled={running || undefined}
          className={`flex w-full items-center gap-2.5 px-3 py-2 text-left font-mono text-xs ${running ? "cursor-default" : "hover:bg-ink/[0.03]"}`}
        >
          <span className="shrink-0 tabular-nums text-ink-muted/70">{String(step).padStart(2, "0")}</span>
          <span className={`shrink-0 ${running ? "shimmer" : "text-ink/90"}`}>{(running && RUNNING_LABEL[call.name]) || call.name}</span>
          <span className="min-w-0 flex-1 truncate text-ink-muted">{args}</span>
          {!!call.args?.auto && <span className="shrink-0 text-[10px] uppercase tracking-[0.05em] text-ink-muted">auto</span>}
          {took !== undefined && call.startedAt && (
            <span className="shrink-0 tabular-nums text-ink-muted">{seconds(took - call.startedAt)}</span>
          )}
          {!running && (
            <ChevronIcon className={`shrink-0 text-ink-muted transition-transform duration-200 ease-smooth ${open ? "rotate-180" : ""}`} />
          )}
        </button>
        {plan && !failed && latestPlan && !open && <PlanChecklist plan={plan} />}
        <div className="expander" data-open={open}>
          <div>
            {plan && !failed ? (
              <PlanChecklist plan={plan} />
            ) : results ? (
              <div className="max-h-96 overflow-y-auto overscroll-contain border-t border-line px-3 py-2.5">
                <SearchResults items={results} query={searchLabel(call.args)} />
              </div>
            ) : (
              <>
                <pre className="max-h-72 overflow-y-auto overscroll-contain whitespace-pre-wrap break-words border-t border-line px-3 py-2.5 font-mono text-xs leading-relaxed text-ink-muted">
                  {body}
                </pre>
                {lines > 1 && (
                  <div className="border-t border-line px-3 py-1.5 font-mono text-[10.5px] tabular-nums text-ink-muted/80">
                    {lines} lines · {result.length.toLocaleString()} chars
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </li>
  );
}
