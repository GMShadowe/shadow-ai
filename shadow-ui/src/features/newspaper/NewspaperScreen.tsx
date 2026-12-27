import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import type { Json } from "@/lib/api/client";
import { getNewspaper, getNewspaperIssue, getTask, makeNewspaper } from "@/lib/api";
import { CloseIcon } from "@/components/icons";
import { interleave, issueNumber, pack, section, tileSize, type Placed } from "./layout";

const ROW_PX = 210;
const GAP_PX = 12;
const LABEL = "text-[11px] font-medium tracking-[0.02em]";

/* Photos come through the brain, so a news site never learns who is reading. */
const proxied = (url: string) => `/api/preview/image?u=${encodeURIComponent(url)}`;

function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function useColumns(ref: React.RefObject<HTMLElement | null>) {
  const [columns, setColumns] = useState(4);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => {
      const w = el.clientWidth;
      setColumns(w >= 1400 ? 8 : w >= 1050 ? 6 : w >= 640 ? 4 : 2);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref]);
  return columns;
}

function Photo({ src, className = "" }: { src: string; className?: string }) {
  const [broken, setBroken] = useState(false);
  if (broken) return null;
  return (
    <div className={`overflow-hidden bg-panel-alt ${className}`}>
      <img
        src={proxied(src)}
        alt=""
        loading="lazy"
        onError={() => setBroken(true)}
        className="size-full object-cover grayscale transition-[filter] duration-500 ease-smooth group-hover:grayscale-0"
      />
    </div>
  );
}

function Story({ article, onOpen }: { article: Json; onOpen: () => void }) {
  const kind = article.importance;
  const head = (cls: string) => (
    <h3 className={cls}>
      <button type="button" onClick={onOpen} className="text-left [text-align:inherit] after:absolute after:inset-0 after:content-['']">
        {article.title}
      </button>
    </h3>
  );
  const label = <p className={`${LABEL} text-signal`}>{section(article.category)}</p>;
  const byline = <p className="truncate text-[11px] text-ink-faint">{article.source}</p>;

  if (kind === "high") {
    return (
      <div className="flex size-full flex-col p-4">
        {article.image && <Photo src={article.image} className="min-h-0 flex-1" />}
        <div className={`flex flex-col items-center text-center ${article.image ? "pt-3.5" : "flex-1 justify-center px-2"}`}>
          {label}
          {head(`mt-1.5 font-serif leading-[1.08] tracking-[-0.01em] text-balance text-ink ${article.image ? "line-clamp-2 text-[26px]" : "line-clamp-4 text-[34px]"}`)}
          <p className={`mt-1.5 font-serif leading-snug text-ink-muted ${article.image ? "line-clamp-2 text-[14.5px]" : "line-clamp-4 text-[16px]"}`}>
            {article.summary}
          </p>
          <div className="mt-2 max-w-full">{byline}</div>
        </div>
      </div>
    );
  }
  if (kind === "medium") {
    return (
      <div className="flex size-full gap-3.5 p-3">
        {article.image && <Photo src={article.image} className="w-2/5 shrink-0" />}
        <div className="flex min-w-0 flex-1 flex-col justify-between py-1">
          {label}
          <div>
            {head("line-clamp-3 font-serif text-[20px] leading-[1.12] text-balance text-ink")}
            <p className="mt-1 line-clamp-2 font-serif text-[13.5px] leading-snug text-ink-muted">{article.summary}</p>
          </div>
          {byline}
        </div>
      </div>
    );
  }
  return (
    <div className="flex size-full flex-col items-center justify-between p-4 text-center">
      {label}
      {head("line-clamp-4 font-serif text-[18px] leading-[1.18] text-balance text-ink")}
      <div className="max-w-full">{byline}</div>
    </div>
  );
}

function Reading({ article, onClose }: { article: Json; onClose: () => void }) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  return (
    <div className="animate-fade fixed inset-0 z-50 grid place-items-center bg-black/50 p-4" onClick={onClose}>
      <article
        role="dialog"
        aria-modal="true"
        aria-label={article.title}
        onClick={(e) => e.stopPropagation()}
        className="glass-menu animate-pop relative max-h-[85vh] w-full max-w-xl overflow-y-auto rounded-2xl"
      >
        {article.image && <Photo src={article.image} className="aspect-[16/9] w-full" />}
        <div className="p-6">
          <p className={`${LABEL} text-signal`}>{section(article.category)}</p>
          <h2 className="mt-2 font-serif text-[30px] leading-[1.08] tracking-[-0.01em] text-balance text-ink">{article.title}</h2>
          <p className="mt-3 font-serif text-[17px] leading-relaxed text-ink/85">{article.summary}</p>
          <div className="mt-5 flex items-center justify-between gap-3 border-t border-line pt-3">
            <span className="truncate text-[12px] text-ink-muted">{article.source}</span>
            {article.link && (
              <a href={article.link} target="_blank" rel="noreferrer" className="shrink-0 text-[12.5px] text-signal hover:underline">
                Read the original
              </a>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-3 top-3 grid h-8 w-8 place-items-center rounded-pill bg-black/40 text-white transition-[background-color,scale] duration-150 ease-smooth hover:bg-black/60 active:scale-[0.92]"
        >
          <CloseIcon width={12} height={12} />
        </button>
      </article>
    </div>
  );
}

/* The paper, full screen: masthead, then the day as a bento of stories sized
   by importance. Made in the background; this screen also starts one. */
export default function NewspaperScreen({ chatId, name, onExit }: { chatId: string | null; name: string; onExit: () => void }) {
  const [front, setFront] = useState<Json>(null);
  const [paper, setPaper] = useState<Json>(null);
  const [making, setMaking] = useState<Json>(null);
  const [reading, setReading] = useState<Json>(null);
  const [error, setError] = useState<string | null>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const columns = useColumns(gridRef);

  const load = useCallback(() => {
    getNewspaper()
      .then((r) => {
        setFront(r);
        setPaper(r.paper);
        setMaking(r.making);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(load, [load]);

  useEffect(() => {
    if (!making) return;
    const timer = window.setInterval(() => {
      getTask(making.id)
        .then((r) => (r.task.status === "running" ? setMaking(r.task) : (setMaking(null), load())))
        .catch(() => setMaking(null));
    }, 1500);
    return () => window.clearInterval(timer);
  }, [making, load]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && !reading && onExit();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [reading, onExit]);

  async function make() {
    setError(null);
    try {
      const r = await makeNewspaper(chatId);
      setMaking({ id: r.task, tail: "Starting" });
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const articles: Json[] = paper ? interleave(paper.articles ?? []) : [];
  const tiles = paper
    ? [
        ...(paper.digest ? [{ key: "brief", width: 2, height: 2 }] : []),
        ...(paper.weather ? [{ key: "weather", width: 1, height: 1 }] : []),
        ...articles.map((a, i) => ({ key: `a${i}`, ...tileSize(a.importance) })),
      ]
    : [];
  const placed: Placed[] = pack(tiles, columns);
  const at = (t: Placed): CSSProperties => ({
    gridRow: `${t.row + 1} / span ${t.height}`,
    gridColumn: `${t.column + 1} / span ${t.width}`,
  });
  const isToday = paper?.date === today();
  const lastLine = String(making?.tail ?? "").split("\n").filter(Boolean).pop();

  return (
    <div className="animate-fade relative flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain">
      <div className="sticky top-0 z-10 flex items-center gap-2 border-b border-line bg-bg/90 px-5 py-2.5 backdrop-blur">
        <button
          type="button"
          onClick={onExit}
          className="rounded-lg px-2.5 py-1.5 text-[13px] text-ink-muted transition-[background-color,color,scale] duration-150 ease-smooth hover:bg-ink/[0.06] hover:text-ink active:scale-[0.96]"
        >
          ← Back to chat
        </button>
        <span className="flex-1" />
        {making ? (
          <span className="flex min-w-0 items-center gap-2 text-[12.5px] text-ink-muted">
            <span className="spinner !h-3 !w-3 shrink-0" />
            <span className="truncate">{lastLine || "Making today's paper"}</span>
          </span>
        ) : (
          !isToday && (
            <button
              type="button"
              onClick={make}
              className="rounded-control bg-ink px-3.5 py-1.5 text-[13px] font-medium text-bg transition-[opacity,scale] duration-150 ease-smooth hover:opacity-90 active:scale-[0.96]"
            >
              Make today's paper
            </button>
          )
        )}
        {(front?.archive ?? []).length > 1 && (
          <select
            value={paper?.date ?? ""}
            onChange={(e) => getNewspaperIssue(e.target.value).then((r) => setPaper(r.paper)).catch((er: Error) => setError(er.message))}
            className="rounded-lg border border-line bg-panel px-2 py-1.5 font-mono text-[12px] text-ink focus:border-signal focus:outline-none"
            aria-label="Earlier issues"
          >
            {front.archive.map((d: string) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        )}
      </div>

      <div ref={gridRef} className="mx-auto w-full max-w-[110rem] px-5 pb-10 pt-6">
        {error && <div className="mb-4 rounded-xl border border-danger/40 bg-danger/5 px-3 py-2 text-[13px] text-danger">{error}</div>}

        {!paper && front && (
          <div className="grid place-items-center py-24 text-center">
            <p className="font-serif text-[44px] leading-none tracking-[-0.02em] text-ink">No paper yet</p>
            <p className="mt-3 max-w-md text-[14px] leading-relaxed text-ink-muted">
              Shadow reads the morning's news feeds, picks what matters with the model on this computer, and lays it out
              here. It takes a few minutes; you can keep chatting meanwhile.
            </p>
          </div>
        )}

        {paper && (
          <>
            <header className="border-t-2 border-ink">
              <div className="grid items-center gap-3 border-b border-ink py-5 md:grid-cols-[1fr_auto_1fr]">
                <div className={`${LABEL} space-y-0.5 text-ink-muted max-md:hidden`}>
                  <p className="text-ink">No. {issueNumber(paper.date)}</p>
                  <p>{new Date(`${paper.date}T00:00:00`).toLocaleDateString(undefined, { weekday: "long" })}</p>
                  <p>{new Date(`${paper.date}T00:00:00`).toLocaleDateString(undefined, { dateStyle: "long" })}</p>
                </div>
                <h1 className="text-center font-serif text-[clamp(40px,7vw,104px)] leading-[0.9] tracking-[-0.03em] text-ink">
                  The Daily {paper.name || name}
                </h1>
                <div className={`${LABEL} space-y-0.5 text-right text-ink-muted max-md:hidden`}>
                  <p className="text-ink">{paper.place || "Everywhere"}</p>
                  <p>{(paper.articles ?? []).length} stories</p>
                  <p className="font-mono">{paper.model}</p>
                </div>
              </div>
              {paper.headline && (
                <p className="border-b border-line py-2.5 text-center font-serif text-[18px] italic text-ink/85">{paper.headline}</p>
              )}
            </header>

            <div
              className="mt-4 grid"
              style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`, gridAutoRows: `${ROW_PX}px`, gap: `${GAP_PX}px` }}
            >
              {placed.map((t, i) => {
                const delay = { animationDelay: `${Math.min(i * 25, 400)}ms` };
                if (t.key === "brief") {
                  return (
                    <article key={t.key} style={{ ...at(t), ...delay }} className="animate-rise flex flex-col bg-ink p-6 text-bg">
                      <p className={`${LABEL} text-bg/60`}>Today in brief</p>
                      {paper.headline && <h2 className="mt-2.5 line-clamp-3 font-serif text-[28px] leading-[1.08] text-balance">{paper.headline}</h2>}
                      <p className="mt-3 line-clamp-[9] font-serif text-[15.5px] leading-relaxed text-bg/75">{paper.digest}</p>
                    </article>
                  );
                }
                if (t.key === "weather") {
                  return (
                    <div key={t.key} style={{ ...at(t), ...delay }} className="animate-rise border border-line bg-panel p-2.5">
                      <div className="flex size-full flex-col items-center justify-center border border-signal/60 p-3 text-center">
                        <p className={`${LABEL} text-signal`}>Weather · {paper.place}</p>
                        <p className="mt-2 font-serif text-[26px] leading-tight text-ink">{paper.weather}</p>
                      </div>
                    </div>
                  );
                }
                const article = articles[Number(t.key.slice(1))];
                return (
                  <article
                    key={t.key}
                    style={{ ...at(t), ...delay }}
                    className="animate-rise group relative overflow-hidden border border-line bg-panel transition-[border-color] duration-150 ease-smooth hover:border-ink/40 has-[:focus-visible]:border-signal"
                  >
                    <Story article={article} onOpen={() => setReading(article)} />
                  </article>
                );
              })}
            </div>
            <p className="mt-6 text-center text-[11.5px] text-ink-faint">
              Edited on this computer by {paper.model}. Summaries are the model's; open a story to read the original.
            </p>
          </>
        )}
      </div>
      {reading && <Reading article={reading} onClose={() => setReading(null)} />}
    </div>
  );
}
