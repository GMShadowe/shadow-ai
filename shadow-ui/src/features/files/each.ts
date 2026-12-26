import type { ToolEntry } from "@/types";

function moved(line: string): { source: string; dest: string } | null {
  const words = line.replace(/^Moved /, "").replace(/\.$/, "").split(" to ");
  for (let cut = 1; cut < words.length; cut++) {
    const source = words.slice(0, cut).join(" to ");
    const dest = words.slice(cut).join(" to ");
    if (source.split("/").pop() === dest.split("/").pop()) return { source, dest };
  }
  return null;
}

/* A call that changed many files, as one call for each file. The same reading
   as the brain's changes.each. */
export function eachFile(call: ToolEntry): ToolEntry[] {
  if (call.kind === "permission") return [call];
  const lines = (call.result ?? "").split("\n");
  if (call.name === "move_files") {
    return lines.flatMap((line) => {
      const args = line.startsWith("Moved ") ? moved(line) : null;
      return args ? [{ ...call, name: "move_file", args, result: line }] : [];
    });
  }
  if (call.name === "replace_everywhere") {
    return lines.flatMap((line) => {
      const path = /^Edited (.+): replaced \d+ occurrences?\./.exec(line)?.[1];
      return path ? [{ ...call, name: "edit_file", args: { path }, result: line }] : [];
    });
  }
  return [call];
}
