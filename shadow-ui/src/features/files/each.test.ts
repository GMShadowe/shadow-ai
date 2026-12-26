import { describe, expect, it } from "vitest";
import { touchedFiles } from "@/features/chat/lib/conversation";
import { givenFiles } from "./given";

const move = {
  name: "move_files",
  args: { sources: ["d/*"], dest_folder: "pics" },
  result: "Moved d/Road to Goa.png to pics/Road to Goa.png.\nMoved d/a.png to pics/a.png.\nNot moved: 'x' does not exist.",
};
const replace = {
  name: "replace_everywhere",
  args: { find: "calc", replace: "tax" },
  result: "Edited main.py: replaced 2 occurrences. The previous version was kept in Shadow's backups as b.\nLeft alone, because they aren't exactly 'calc': recalculated.",
};

describe("a call that changed many files", () => {
  it("hands over each file", () => {
    expect(givenFiles([move, replace]).paths).toEqual(["pics/Road to Goa.png", "pics/a.png", "main.py"]);
  });
  it("makes each one a chip", () => {
    const files = touchedFiles([move, replace]);
    expect(files.get("a.png")).toBe("pics/a.png");
    expect(files.has("main.py")).toBe(true);
  });
  it("gives nothing when it failed", () => {
    expect(givenFiles([{ ...move, result: "Error: nothing was moved: 'x' does not exist." }]).paths).toEqual([]);
  });
});
