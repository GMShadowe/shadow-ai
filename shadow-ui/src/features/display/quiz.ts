import type { Panel } from "./panels";

/* What "Go over the ones I missed" sends: the score and only the questions
   that were wrong, so Shadow explains those and not the whole quiz again. */
export function missedMessage(quiz: Extract<Panel, { kind: "quiz" }>, answers: (number | null)[]) {
  const right = quiz.questions.filter((q, i) => answers[i] === q.answer).length;
  const missed = quiz.questions
    .map((q, i) => ({ q, i, picked: answers[i] }))
    .filter(({ q, picked }) => picked !== q.answer)
    .map(
      ({ q, i, picked }) =>
        `- Q${i + 1}: ${q.question} I picked "${picked == null ? "nothing" : q.options[picked]}", the answer is "${q.options[q.answer]}".`,
    );
  return `I finished the quiz "${quiz.title}": ${right} of ${quiz.questions.length} right. I missed:\n${missed.join("\n")}\nExplain the ones I got wrong.`;
}
