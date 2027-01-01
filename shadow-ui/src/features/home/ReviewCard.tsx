import { useEffect, useState, type ReactNode } from "react";
import { CloseIcon, QuizIcon } from "@/components/icons";
import QuizOptions from "@/features/display/cards/QuizOptions";
import { answerReview, getReview, removeReview, type ReviewQuestion } from "@/lib/api";

const BUTTON =
  "rounded-lg border border-line px-2.5 py-1.5 text-[12.5px] text-ink transition-[background-color,border-color,scale] duration-150 ease-smooth enabled:hover:border-ink/25 enabled:hover:bg-ink/[0.04] enabled:active:scale-[0.97] disabled:opacity-50";

/* Quiz questions the user got wrong, back on the empty screen when they are
   due. One at a time, in place of the starters (children) while one is open. */
export default function ReviewCard({ children }: { children: ReactNode }) {
  const [questions, setQuestions] = useState<ReviewQuestion[]>([]);
  const [at, setAt] = useState<number | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let left = false;
    getReview()
      .then((r) => !left && setQuestions(r.due))
      .catch((e: Error) => !left && setError(e.message));
    return () => {
      left = true;
    };
  }, []);

  const total = questions.length;
  if (!total && !error) return children;
  const q = at === null ? null : questions[at];

  async function pick(option: number) {
    if (!q || picked !== null) return;
    setPicked(option);
    try {
      const result = await answerReview(q.id, option);
      setNext(result.next === null ? "You know this one. It won't come back." : `Comes back in ${result.next} ${result.next === 1 ? "day" : "days"}.`);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function forward() {
    setPicked(null);
    setNext(null);
    setError(null);
    if (at !== null && at + 1 < total) setAt(at + 1);
    else {
      setAt(null);
      setQuestions([]);
    }
  }

  async function drop() {
    if (!q) return;
    try {
      await removeReview(q.id);
      forward();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
    <section aria-label="Questions to go over" className="animate-rise mx-auto mt-5 max-w-[48rem] rounded-2xl border border-line bg-panel p-3.5">
      <div className="flex min-h-8 items-center gap-2.5">
        <QuizIcon width={16} height={16} className="shrink-0 text-signal" />
        <h2 className="min-w-0 flex-1 text-[13px] font-medium text-ink">
          {q ? `Question ${(at ?? 0) + 1} of ${total}` : total ? `${total} quiz ${total === 1 ? "question" : "questions"} you missed, ready to try again` : "Questions to go over"}
        </h2>
        {!q && total > 0 && (
          <button type="button" className={BUTTON} onClick={() => setAt(0)}>
            Start
          </button>
        )}
        {q && (
          <button type="button" aria-label="Close the questions" onClick={() => setAt(null)} disabled={picked !== null} className="grid h-7 w-7 place-items-center rounded-md text-ink-muted transition-colors duration-150 enabled:hover:bg-ink/[0.07] enabled:hover:text-ink disabled:opacity-40">
            <CloseIcon width={12} height={12} />
          </button>
        )}
      </div>
      {q && (
        <div className="mt-1.5">
          <p className="text-[14.5px] font-medium leading-snug text-ink">{q.question}</p>
          <QuizOptions key={q.id} question={q} picked={picked} onPick={pick} label="Options" />
          <footer className="mt-3 flex flex-wrap items-center gap-2 text-[12px] text-ink-muted">
            <span role="status" className="min-w-0 flex-1 basis-40">
              {next ?? (q.source ? `From ${q.source}` : "From Shadow's own knowledge, not checked against a source")}
            </span>
            {picked === null ? (
              <button type="button" className={BUTTON} onClick={drop}>
                Don't ask again
              </button>
            ) : (
              <button type="button" className={BUTTON} onClick={forward} autoFocus>
                {(at ?? 0) + 1 < total ? "Next" : "Done"}
              </button>
            )}
          </footer>
        </div>
      )}
      {error && <p role="alert" className="mt-1.5 text-[12.5px] text-danger">{error}</p>}
    </section>
    {!q && children}
    </>
  );
}
