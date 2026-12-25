import { describe, expect, it } from "vitest";
import { ASKS, askedId, SELECTED, withSelection } from "./selection";

describe("withSelection", () => {
  it("puts the question first and the text after the mark the brain looks for", () => {
    expect(withSelection(" translate this ", "hola")).toBe("translate this\n\n[Selected text]\nhola");
    expect(SELECTED).toBe("\n\n[Selected text]\n");
  });

  it("explains the text when nothing was asked", () => {
    expect(withSelection(" ", "hola")).toBe(`${ASKS[0].ask}\n\n[Selected text]\nhola`);
  });

  it("commits to nothing when a reply was sent unfinished", () => {
    expect(withSelection("Write a reply saying ", "Coming?")).toBe(
      "Write a reply saying I got this and will get back to them soon.\n\n[Selected text]\nComing?",
    );
  });
});

describe("askedId", () => {
  it("takes only an id the brain could have made", () => {
    const id = "a1".repeat(16);
    expect(askedId(`?ask=${id}`)).toBe(id);
    expect(askedId("?ask=../settings")).toBeNull();
    expect(askedId("?voice")).toBeNull();
  });
});
