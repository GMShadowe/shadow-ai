import { useEffect, useState } from "react";
import { DownloadIcon, FileIcon, FolderIcon } from "@/components/icons";
import { fileDownloadUrl, getFileInfo, openWorkspaceFile, type FileInfo } from "@/lib/api";
import { formatBytes } from "@/features/settings/format";
import type { ToolEntry } from "@/types";
import { givenFiles } from "./given";

const BUTTON =
  "rounded-lg border border-line px-2.5 py-1.5 text-[12.5px] text-ink transition-[background-color,border-color,scale] duration-150 ease-smooth hover:border-ink/25 hover:bg-ink/[0.04] enabled:active:scale-[0.97]";

function FileCard({ path }: { path: string }) {
  const [file, setFile] = useState<FileInfo | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let gone = false;
    getFileInfo(path)
      .then((f) => !gone && setFile(f))
      .catch((e: Error) => !gone && setProblem(e.message));
    return () => {
      gone = true;
    };
  }, [path]);

  const open = (reveal: boolean) => {
    setProblem(null);
    openWorkspaceFile(path, reveal).catch((e: Error) => setProblem(e.message));
  };
  const name = file?.name ?? path.split("/").pop() ?? path;
  const Icon = file?.folder ? FolderIcon : FileIcon;

  return (
    <section aria-label={name} className="animate-rise flex flex-wrap items-center gap-x-3 gap-y-2.5 rounded-2xl border border-line bg-panel p-3">
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-signal/15 text-signal">
        <Icon width={18} height={18} />
      </span>
      <div className="min-w-0 flex-1 basis-40">
        <p className="truncate text-[14px] font-medium text-ink" title={path}>
          {name}
        </p>
        <p role={problem ? "alert" : undefined} className={`text-[12px] ${problem ? "text-danger" : "text-ink-muted"}`}>
          {problem ?? (file ? [file.kind, file.folder && `${file.files} ${file.files === 1 ? "file" : "files"}`, formatBytes(file.bytes)].filter(Boolean).join(" · ") : "\u00a0")}
        </p>
      </div>
      {/* Holds its place while loading, so the chat doesn't jump. */}
      {(file || !problem) && (
        <div className={`flex items-center gap-1.5 ${file ? "" : "invisible"}`}>
          <button type="button" className={BUTTON} onClick={() => open(false)}>
            Open
          </button>
          <button type="button" className={BUTTON} onClick={() => open(true)}>
            Show in folder
          </button>
          <a
            href={fileDownloadUrl(path)}
            download
            title={file?.folder ? "Download as a zip" : "Download a copy"}
            aria-label={file?.folder ? `Download ${name} as a zip` : `Download ${name}`}
            className={`${BUTTON} grid h-[2.05rem] w-[2.05rem] place-items-center !p-0`}
          >
            <DownloadIcon width={14} height={14} />
          </a>
        </div>
      )}
    </section>
  );
}

/* The files a reply made or was asked for, as things to open and keep, less
   those already `listed` with their changes. */
export default function GivenFiles({ tools, listed = [] }: { tools: ToolEntry[]; listed?: string[] }) {
  const { paths: given, more } = givenFiles(tools);
  const paths = given.filter((p) => !listed.includes(p));
  if (!paths.length) return null;
  return (
    <div className="space-y-2">
      {paths.map((p) => (
        <FileCard key={p} path={p} />
      ))}
      {more > 0 && <p className="px-1 text-[12px] text-ink-faint">and {more} more in the steps above</p>}
    </div>
  );
}
