import { expect, it } from "vitest";
import { hasMath, normalizeMath } from "./math";

it("turns every math delimiter into double dollars", () => {
  expect(normalizeMath("prove $\\alpha + \\beta$ holds")).toBe("prove $$\\alpha + \\beta$$ holds");
  expect(normalizeMath("so \\(x^2\\) is")).toBe("so $$x^2$$ is");
  expect(normalizeMath("\\[ a = b \\]")).toBe("\n$$\na = b\n$$\n");
  expect(normalizeMath("$$\nx\n$$")).toBe("$$\nx\n$$");
});

it("wraps bare environments without touching ones already in math", () => {
  const align = "\\begin{align*} a &= b \\\\ c &= d \\end{align*}";
  expect(normalizeMath(align)).toBe(`\n$$\n${align}\n$$\n`);
  const inside = "$$\n\\begin{aligned} a &= b \\end{aligned}\n$$";
  expect(normalizeMath(inside)).toBe(inside);
  expect(normalizeMath("\\[\\begin{align} x \\end{align}\\]")).toBe("\n$$\n\\begin{align} x \\end{align}\n$$\n");
  expect(hasMath("```math\nE = mc^2\n```")).toBe(true);
});

it("leaves prices and code alone", () => {
  for (const text of ["costs $5 and $10", "$15,000-$20,000 a year", "`echo $HOME$PATH`", "```\nx=$a$b\n```"]) {
    expect(normalizeMath(text)).toBe(text);
    expect(hasMath(normalizeMath(text))).toBe(false);
  }
});
