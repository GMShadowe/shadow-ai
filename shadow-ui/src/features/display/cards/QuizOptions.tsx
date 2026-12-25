import { CheckIcon, CloseIcon } from "@/components/icons";
import type { QuizQuestion } from "../panels";

function optionStyle(q: QuizQuestion, picked: number | null, i: number) {
  if (picked === null) return "border-line text-ink hover:border-ink/25 hover:bg-ink/[0.03]";
  if (i === q.answer) return "border-phosphor/60 bg-phosphor/[0.08] text-ink";
  if (i === picked) return "border-danger/50 bg-danger/[0.07] text-ink";
  return "border-line text-ink-muted";
}

interface QuizOptionsProps {
  question: QuizQuestion;
  picked: number | null;
  onPick: (option: number) => void;
  label: string;
}

/* One question's options, and what was right once one is picked. */
export default function QuizOptions({ question: q, picked, onPick, label }: QuizOptionsProps) {
  return (
    <>
      <div className="mt-2.5 space-y-1.5" role="group" aria-label={label}>
        {q.options.map((option, oi) => (
          <button
            key={oi}
            type="button"
            disabled={picked !== null}
            onClick={() => onPick(oi)}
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
    </>
  );
}
