import { useState } from "react";
import { CheckIcon, CloseIcon, QuizIcon } from "@/components/icons";
import { saveQuizAnswers } from "@/lib/api";
import type { Panel, QuizQuestion } from "../panels";
import { missedMessage } from "../quiz";
import Frame from "./Frame";

type Quiz = Extract<Panel, { kind: "quiz" }>;
type Answers = (number | null)[];

export interface QuizPlace {
  messageId: string;
  index: number;
  saved?: Answers;
  /** Sends a message in this chat; absent where there is no chat to send to. */
  onAsk?: (text: string) => void;
  busy?: boolean;
  /** In an anonymous chat answers aren't kept: there is no saved reply to keep them on. */
  unsaved?: boolean;
}

function optionStyle(q: QuizQuestion, picked: number | null, i: number) {
  if (picked === null) return "border-line text-ink hover:border-ink/25 hover:bg-ink/[0.03]";
  if (i === q.answer) return "border-phosphor/60 bg-phosphor/[0.08] text-ink";
  if (i === picked) return "border-danger/50 bg-danger/[0.07] text-ink";
  return "border-line text-ink-muted";
}

/* A quiz Shadow was asked for. The answers are hidden until an option is
   picked; picks are saved on the reply, and the result can go back to the
   chat as a message so Shadow can go over what was missed. */
export default function QuizCard({ panel, place }: { panel: Quiz; place?: QuizPlace }) {
  const total = panel.questions.length;
  const [answers, setAnswers] = useState<Answers>(() =>
    panel.questions.map((_, i) => place?.saved?.[i] ?? null),
  );
  const [error, setError] = useState<string | null>(null);

  const answered = answers.filter((a) => a !== null).length;
  const right = panel.questions.filter((q, i) => answers[i] === q.answer).length;
  const done = answered === total;

  async function keep(next: Answers) {
    setAnswers(next);
    if (!place || place.unsaved) return;
    try {
      await saveQuizAnswers(place.messageId, place.index, next);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const pick = (qi: number, oi: number) => answers[qi] === null && keep(answers.map((a, i) => (i === qi ? oi : a)));

  const copyText = [
    panel.title,
    ...panel.questions.map(
      (q, i) => `${i + 1}. ${q.question}\n${q.options.map((o, j) => `   ${String.fromCharCode(65 + j)}) ${o}`).join("\n")}`,
    ),
  ].join("\n\n");

  return (
    <Frame icon={QuizIcon} title={panel.title} meta={done ? `${right} / ${total}` : `${answered} of ${total}`} copyText={copyText}>
      <div className="border-b border-line px-5 py-2 text-[12px] text-ink-muted">
        {panel.source ? `From ${panel.source}` : "From Shadow's own knowledge, not checked against a source"}
      </div>

      <ol className="divide-y divide-line">
        {panel.questions.map((q, qi) => {
          const picked = answers[qi];
          return (
            <li key={qi} className="px-5 py-4">
              <div className="grid grid-cols-[1.75rem_1fr] gap-x-2">
                <span className="pt-px font-mono text-[11px] tabular-nums text-ink-muted">{String(qi + 1).padStart(2, "0")}</span>
                <div className="min-w-0">
                  <p className="text-[14.5px] font-medium leading-snug text-ink">{q.question}</p>
                  <div className="mt-2.5 space-y-1.5" role="group" aria-label={`Options for question ${qi + 1}`}>
                    {q.options.map((option, oi) => (
                      <button
                        key={oi}
                        type="button"
                        disabled={picked !== null}
                        onClick={() => pick(qi, oi)}
                        className={`flex w-full items-center gap-2.5 rounded-lg border px-3 py-2 text-left text-[13.5px] leading-snug transition-[background-color,border-color,color,scale] duration-150 ease-smooth enabled:active:scale-[0.99] disabled:cursor-default ${optionStyle(q, picked, oi)}`}
                      >
                        <span className="font-mono text-[11px] text-ink-muted">{String.fromCharCode(65 + oi)}</span>
                        <span className="min-w-0 flex-1">{option}</span>
                        {picked !== null && oi === q.answer && <CheckIcon width={14} height={14} className="shrink-0 text-phosphor" />}
                        {picked === oi && oi !== q.answer && <CloseIcon width={14} height={14} className="shrink-0 text-danger" />}
                      </button>
                    ))}
                  </div>
                  {picked !== null && q.explain && (
                    <p className="animate-rise mt-2 text-[13px] leading-normal text-ink-muted">{q.explain}</p>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ol>

      {(done || error) && (
        <footer className="flex flex-wrap items-center gap-2 border-t border-line px-5 py-3">
          {done && (
            <span className="text-[13px] text-ink">
              {right === total ? `All ${total} right.` : `${right} of ${total} right.`}
            </span>
          )}
          {error && <span className="text-[12px] text-danger">{error}</span>}
          <div className="ml-auto flex gap-2">
            {done && right < total && place?.onAsk && (
              <button
                type="button"
                disabled={place.busy}
                onClick={() => place.onAsk?.(missedMessage(panel, answers))}
                className="rounded-md border border-line px-2.5 py-1 text-[12.5px] text-ink transition-[background-color,scale] duration-150 ease-smooth hover:bg-ink/[0.05] enabled:active:scale-[0.96] disabled:opacity-50"
              >
                Go over the ones I missed
              </button>
            )}
            {done && (
              <button
                type="button"
                onClick={() => keep(panel.questions.map(() => null))}
                className="rounded-md px-2.5 py-1 text-[12.5px] text-ink-muted transition-[background-color,color,scale] duration-150 ease-smooth hover:bg-ink/[0.05] hover:text-ink enabled:active:scale-[0.96]"
              >
                Try again
              </button>
            )}
          </div>
        </footer>
      )}
    </Frame>
  );
}
