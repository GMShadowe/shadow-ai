import { describe, expect, it } from "vitest";
import { fromFolderInput, splitFiles } from "./files";

function inFolder(path: string) {
  const file = new File(["x"], path.split("/").pop()!);
  Object.defineProperty(file, "webkitRelativePath", { value: path });
  return file;
}

describe("splitFiles", () => {
  it("takes the brain's attachment lines out of the text", () => {
    const saved = "Compare these\n\n[Attached file: Attachments/essay 2.docx]\n\n[Attached folder: Attachments/physics]";
    expect(splitFiles(saved)).toEqual({
      text: "Compare these",
      files: [
        { path: "Attachments/essay 2.docx", name: "essay 2.docx", folder: false },
        { path: "Attachments/physics", name: "physics", folder: true },
      ],
    });
    expect(splitFiles("plain [text]")).toEqual({ text: "plain [text]", files: [] });
  });
});

describe("fromFolderInput", () => {
  it("groups files under their folder and leaves hidden and generated ones out", () => {
    const got = fromFolderInput(["app/a.ts", "app/src/b.ts", "app/.env", "app/node_modules/x/y.js"].map(inFolder));
    expect(got).toHaveLength(1);
    expect(got[0].name).toBe("app");
    expect(got[0].files.map((f) => f.path)).toEqual(["app/a.ts", "app/src/b.ts"]);
  });
});
