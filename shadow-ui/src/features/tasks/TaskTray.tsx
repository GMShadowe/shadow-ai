import { useCallback, useEffect, useRef, useState } from "react";
import type { Json } from "@/lib/api/client";
import { dismissTask, getChatTasks, getTask, stopTask } from "@/lib/api";
import { CloseIcon } from "@/components/icons";
import { useNow } from "@/hooks/useNow";

const POLL_MS = 2000;
const LOG_POLL_MS = 1500;

function clock(seconds: number) {
  const s = Math.max(0, Math.floor(seconds));
  return s < 3600 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m`;
}

const DOT: Record<string, string> = {
  running: "bg-signal animate-pulse",
  exited: "bg-phosphor",
  failed: "bg-danger",
  stopped: "bg-ink-muted",
};

function ended(task: Json) {
  if (task.status === "running") return "running";
  if (task.status === "stopped") return "stopped";
  return task.code === 0 || task.code === null ? "finished" : `exit ${task.code}`;
}

/* What this chat left running, under the conversation: a chip per task with
   its state, port and clock; one opens to show its output as it arrives. */
export default function TaskTray({ chatId, busy, onOpenPaper }: { chatId: string; busy: boolean; onOpenPaper?: () => void }) {
  const [list, setList] = useState<Json[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [detail, setDetail] = useState<Json>(null);
  const [error, setError] = useState<string | null>(null);
  const logRef = useRef<HTMLPreElement>(null);
  const running = list.some((t) => t.status === "running");
  const now = useNow(running, 1000);

  const refresh = useCallback(() => {
    getChatTasks(chatId)
      .then((r) => setList(r.tasks))
      .catch((e: Error) => setError(e.message));
  }, [chatId]);

  // A reply can start a task at any moment, and a running one can end.
  useEffect(() => {
    if (!busy && !running) return;
    const timer = window.setInterval(refresh, POLL_MS);
    return () => window.clearInterval(timer);
  }, [busy, running, refresh]);

  useEffect(() => {
    if (!busy) refresh();
  }, [busy, refresh]);

  useEffect(() => {
    if (!open) return;
    let live = true;
    const read = () =>
      getTask(open)
        .then((r) => live && setDetail(r.task))
        .catch(() => live && setOpen(null));
    read();
    const task = list.find((t) => t.id === open);
    if (task?.status !== "running") return () => void (live = false);
    const timer = window.setInterval(read, LOG_POLL_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, [open, list]);

  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [detail?.tail]);

  if (!list.length) return null;
  const shown = open ? detail : null;

  async function act(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    }
    refresh();
  }

  return (
    <div className="px-4 pb-2">
      <div className="mx-auto max-w-[48rem]">
        {shown && shown.id === open && (
          <div className="animate-rise mb-2 overflow-hidden rounded-xl border border-line bg-panel">
            <div className="flex items-center gap-2 border-b border-line px-3 py-2">
              <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[shown.status] ?? "bg-ink-muted"}`} />
              <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-ink" title={shown.title}>
                {shown.title}
              </span>
              <span className="shrink-0 font-mono text-[11px] tabular-nums text-ink-muted">
                {ended(shown)} · {clock((shown.ended ?? now / 1000) - shown.started)}
              </span>
              {shown.status === "running" ? (
                <button
                  type="button"
                  onClick={() => act(() => stopTask(shown.id))}
                  className="shrink-0 rounded-md px-2 py-0.5 text-[12px] text-danger transition-[background-color,scale] duration-150 ease-smooth hover:bg-danger/10 enabled:active:scale-[0.96]"
                >
                  Stop
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => act(async () => { await dismissTask(shown.id); setOpen(null); })}
                  className="shrink-0 rounded-md px-2 py-0.5 text-[12px] text-ink-muted transition-[background-color,color,scale] duration-150 ease-smooth hover:bg-ink/[0.06] hover:text-ink enabled:active:scale-[0.96]"
                >
                  Clear
                </button>
              )}
              <button
                type="button"
                onClick={() => setOpen(null)}
                aria-label="Close output"
                className="grid h-6 w-6 shrink-0 place-items-center rounded-md text-ink-muted transition-[background-color,color,scale] duration-150 ease-smooth hover:bg-ink/[0.06] hover:text-ink enabled:active:scale-[0.92]"
              >
                <CloseIcon width={11} height={11} />
              </button>
            </div>
            <pre
              ref={logRef}
              className="max-h-48 overflow-y-auto overscroll-contain whitespace-pre-wrap break-words px-3 py-2 font-mono text-[11.5px] leading-relaxed text-ink-muted"
            >
              {shown.tail || "(nothing printed yet)"}
            </pre>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-1.5" role="list" aria-label="Background tasks">
          {list.map((task) => (
            <div
              key={task.id}
              role="listitem"
              className={`animate-pop flex h-7 max-w-full items-center gap-1.5 rounded-full border pl-2.5 pr-1 transition-[background-color,border-color] duration-150 ease-smooth ${
                open === task.id ? "border-ink/20 bg-panel" : "border-line bg-ink/[0.025] hover:border-ink/15"
              }`}
            >
              <button
                type="button"
                onClick={() =>
                  task.kind === "newspaper" && task.status === "exited" && onOpenPaper
                    ? onOpenPaper()
                    : setOpen(open === task.id ? null : task.id)
                }
                aria-expanded={open === task.id}
                className="flex min-w-0 items-center gap-1.5 rounded-full text-left enabled:active:scale-[0.98]"
                title={`${task.title} · ${ended(task)}`}
              >
                <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${DOT[task.status] ?? "bg-ink-muted"}`} />
                <span className="max-w-[22ch] truncate font-mono text-[11.5px] text-ink/90">{task.title}</span>
                <span className="shrink-0 font-mono text-[11px] tabular-nums text-ink-muted">
                  {task.status === "running"
                    ? clock(now / 1000 - task.started)
                    : task.kind === "newspaper" && task.status === "exited"
                      ? "ready · open"
                      : ended(task)}
                </span>
              </button>
              {(task.ports ?? []).map((port: number) => (
                <a
                  key={port}
                  href={`http://localhost:${port}`}
                  target="_blank"
                  rel="noreferrer"
                  className="shrink-0 rounded-full px-1.5 font-mono text-[11px] text-signal hover:bg-signal/10"
                >
                  :{port}
                </a>
              ))}
              <span className="w-0.5" />
            </div>
          ))}
          {error && <span className="text-[11px] text-danger">{error}</span>}
        </div>
      </div>
    </div>
  );
}
