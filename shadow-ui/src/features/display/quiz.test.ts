import { describe, expect, it } from "vitest";
import { missedMessage } from "./quiz";
import { answerIndex, panelFor } from "./panels";

const call = (questions: unknown) => ({
  name: "show_quiz",
  args: { title: "Basics", questions },
  result: "Shown: a quiz",
});

const QUESTIONS = [
  { question: "Capital of France?", options: ["Paris", "Lyon"], answer: "Paris", explain: "Since 987." },
  { question: "2 + 2?", options: ["3", "4"], answer: "B" },
];

describe("quiz panel", () => {
  it("reads answers as option text or letter, like the brain", () => {
    expect(answerIndex("paris", ["Paris", "Lyon"])).toBe(0);
    expect(answerIndex("b)", ["a", "b"])).toBe(1);
    expect(answerIndex(1, ["a", "b"])).toBeNull();
    expect(answerIndex("C", ["a", "b"])).toBeNull();
  });

  it("draws a quiz from the arguments", () => {
    const panel = panelFor(call(QUESTIONS));
    expect(panel?.kind).toBe("quiz");
    if (panel?.kind === "quiz") expect(panel.questions.map((q) => q.answer)).toEqual([0, 1]);
  });

  it("draws nothing for a call the brain refused or a broken question", () => {
    expect(panelFor({ ...call(QUESTIONS), result: "Error: question 2 needs at least 2 options." })).toBeNull();
    expect(panelFor(call([{ question: "Q?", options: ["a"], answer: "a" }]))).toBeNull();
  });

  it("tells Shadow which ones were missed", () => {
    const panel = panelFor(call(QUESTIONS));
    if (panel?.kind !== "quiz") throw new Error("no quiz");
    const text = missedMessage(panel, [0, 0]);
    expect(text).toContain("1 of 2 right");
    expect(text).toContain('Q2: 2 + 2? I picked "3", the answer is "4".');
    expect(text).not.toContain("Capital of France");
  });
});
