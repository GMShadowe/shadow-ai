import { describe, expect, it } from "vitest";
import type { ToolEntry } from "@/types";
import { givenFiles } from "./given";

const ran = (name: string, args: Record<string, unknown>, result: string) => ({ name, args, result }) as ToolEntry;
const wrote = (path: string) => ran("write_file", { path, content: "x" }, `Wrote ${path}.`);

describe("givenFiles", () => {
  it("hands over what was written, not what was only read or failed", () => {
    const tools = [
      ran("read_file", { path: "a.txt" }, "hello"),
      ran("write_file", { path: "b.docx" }, "Error: no"),
      wrote("report.pdf"),
      ran("give_file", { path: "physics/" }, "Shown: a card"),
    ];
    expect(givenFiles(tools)).toEqual({ paths: ["report.pdf", "physics"], more: 0 });
  });

  it("follows a file that was moved or deleted", () => {
    const tools = [wrote("a.txt"), ran("move_file", { source: "a.txt", dest: "b.txt" }, "Moved a.txt to b.txt."), wrote("c.txt"), ran("delete_file", { path: "c.txt" }, "Deleted c.txt.")];
    expect(givenFiles(tools).paths).toEqual(["b.txt"]);
  });

  it("shows the folder when a reply wrote many files in it", () => {
    expect(givenFiles(["site/index.html", "site/a.css", "site/js/b.js", "site/c.js"].map(wrote))).toEqual({ paths: ["site"], more: 0 });
    expect(givenFiles(["1.txt", "2.txt", "3.txt", "4.txt"].map(wrote))).toEqual({ paths: ["2.txt", "3.txt", "4.txt"], more: 1 });
  });
});
