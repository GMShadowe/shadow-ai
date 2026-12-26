import type { ToolEntry } from "@/types";
import { eachFile } from "./each";

const SHOWN = 3;
const DONE: Record<string, { arg: string; result: RegExp }> = {
  write_file: { arg: "path", result: /^Wrote / },
  edit_file: { arg: "path", result: /^Edited / },
  move_file: { arg: "dest", result: /^Moved / },
  give_file: { arg: "path", result: /^Shown: / },
};
const GONE: Record<string, string> = { move_file: "source", delete_file: "path", delete_dir: "path" };

/* The files a reply hands over: what its tools wrote, moved or were asked to
   give, and that weren't moved on or deleted after. Many files from one folder
   become that folder. */
export function givenFiles(tools: ToolEntry[] = []): { paths: string[]; more: number } {
  const given = new Set<string>();
  for (const call of tools.flatMap(eachFile)) {
    if (call.kind === "permission" || !call.result || /^(Error|Blocked|Internal error)/.test(call.result)) continue;
    const gone = GONE[call.name] && call.args?.[GONE[call.name]];
    if (typeof gone === "string") for (const p of given) if (p === gone || p.startsWith(`${gone}/`)) given.delete(p);
    const kind = DONE[call.name];
    const path = kind && call.args?.[kind.arg];
    if (typeof path === "string" && kind.result.test(call.result)) given.add(path.trim().replace(/\/+$/, ""));
  }
  const paths = [...given];
  if (paths.length <= SHOWN) return { paths, more: 0 };
  const top = paths[0].split("/")[0];
  if (top && top !== "Attachments" && paths.every((p) => p.startsWith(`${top}/`))) return { paths: [top], more: 0 };
  return { paths: paths.slice(-SHOWN), more: paths.length - SHOWN };
}
