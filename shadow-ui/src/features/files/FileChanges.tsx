import { useEffect, useState } from "react";
import { ChevronIcon, HistoryIcon } from "@/components/icons";
import { getChanges, undoChanges, type FileChange, type ReplyChanges } from "@/lib/api";
import type { Message } from "@/types";
import GivenFiles from "./GivenFiles";

const STATUS: Record<FileChange["status"], string> = { new: "New", edited: "Edited", moved: "Moved", deleted: "Deleted" };
const TINT: Record<string, string> = { "+": "bg-phosphor/[0.1] text-ink", "-": "bg-danger/[0.1] text-ink", "@": "text-ink-faint" };

function Row({ file }: { file: FileChange }) {
  const [open, setOpen] = useState(false);
  const label = (
    <>
      <span className="w-14 shrink-0 text-[12px] text-ink-muted">{STATUS[file.status]}</span>
      <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-ink" title={file.path}>
        {file.was ? `${file.was} → ${file.path}` : file.path}
      </span>
      {file.added > 0 && <span className="font-mono text-[11.5px] tabular-nums text-phosphor" aria-label={`${file.added} lines added`}>+{file.added}</span>}
      {file.removed > 0 && <span className="font-mono text-[11.5px] tabular-nums text-danger" aria-label={`${file.removed} lines removed`}>−{file.removed}</span>}
    </>
  );
  if (!file.lines.length) return <li className="flex items-center gap-2.5 py-2 pl-4 pr-10">{label}</li>;
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2.5 py-2 pl-4 pr-3.5 text-left transition-colors duration-150 ease-smooth hover:bg-ink/[0.03]"
      >
        {label}
        <ChevronIcon width={13} height={13} className={`shrink-0 text-ink-muted transition-transform duration-150 ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div tabIndex={0} className="max-h-80 overflow-auto border-t border-line bg-panel-alt py-1.5">
          <pre className="w-max min-w-full font-mono text-[12px] leading-[1.6]">
            {file.lines.map((line, i) => (
              <div key={i} className={`px-4 ${TINT[line[0]] ?? "text-ink-muted"}`}>
                {line || " "}
              </div>
            ))}
            {file.cut > 0 && <div className="px-4 text-ink-faint">{file.cut} more lines</div>}
          </pre>
        </div>
      )}
    </li>
  );
}

/* What a reply did to the workspace's files, line by line, with one button to
   put them all back. The files it gives sit above, and go once it is undone. */
export default function FileChanges({ message, busy }: { message: Message; busy?: boolean }) {
  const [changes, setChanges] = useState<ReplyChanges | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [undone, setUndone] = useState(!!message.undone);
  const [working, setWorking] = useState(false);

  useEffect(() => {
    if (undone) return;
    let left = false;
    getChanges(message.id)
      .then((c) => !left && setChanges(c))
      .catch((e: Error) => !left && setProblem(e.message));
    return () => {
      left = true;
    };
  }, [message.id, undone]);

  async function undo() {
    setWorking(true);
    setProblem(null);
    try {
      await undoChanges(message.id);
      setUndone(true);
    } catch (e) {
      setProblem((e as Error).message);
    }
    setWorking(false);
  }

  if (undone) {
    return (
      <p role="status" className="flex items-center gap-2 text-[13px] text-ink-muted">
        <HistoryIcon width={14} height={14} className="shrink-0" />
        Undone. The files are back to how they were before this reply.
      </p>
    );
  }
  const files = changes?.files ?? [];
  const note = problem ?? (files.length ? changes?.blocked : null);
  return (
    <>
      {(changes || problem) && (
        <GivenFiles tools={message.tools ?? []} listed={files.filter((f) => f.status === "edited" && f.lines.length).map((f) => f.path)} />
      )}
      {(files.length > 0 || problem) && (
        <section aria-label="File changes" className="animate-rise overflow-hidden rounded-2xl border border-line bg-panel">
          <header className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 pl-4 pr-2">
            <h3 className="flex-1 text-[13px] font-medium text-ink">
              {changes?.total ? `${changes.total} ${changes.total === 1 ? "file" : "files"} changed` : "File changes"}
            </h3>
            {files.length > 0 && !changes?.blocked && (
              <button
                type="button"
                onClick={undo}
                disabled={working || busy}
                className="rounded-lg border border-line px-2.5 py-1.5 text-[12.5px] text-ink transition-[background-color,border-color,scale] duration-150 ease-smooth enabled:hover:border-ink/25 enabled:hover:bg-ink/[0.04] enabled:active:scale-[0.97] disabled:opacity-50"
              >
                {working ? "Undoing…" : "Undo"}
              </button>
            )}
            {note && (
              <p role={problem ? "alert" : undefined} className={`basis-full pb-1 text-[12px] ${problem ? "text-danger" : "text-ink-muted"}`}>
                {note}
              </p>
            )}
          </header>
          {files.length > 0 && (
            <ul className="max-h-96 divide-y divide-line overflow-y-auto border-t border-line">
              {files.map((f) => (
                <Row key={`${f.status}:${f.path}`} file={f} />
              ))}
              {changes && changes.total > files.length && (
                <li className="px-4 py-2 text-[12px] text-ink-muted">and {changes.total - files.length} more</li>
              )}
            </ul>
          )}
        </section>
      )}
    </>
  );
}
