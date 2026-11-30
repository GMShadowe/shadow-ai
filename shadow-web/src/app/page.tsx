import { Fragment } from "react";
import { Mark } from "@/components/brand";
import { PageView, Parallax, WaitlistPill } from "@/components/landing";
import { WaitlistForm } from "@/components/waitlist-form";
import { COLLECT_URL } from "@/lib/track";

const FACTS = [
  ["Runs on your computer", "No server for your chats"],
  ["Works offline", "Answers with the Wi-Fi off"],
  ["8 GB is enough", "The standard model runs on 8 GB"],
];

const SPOKES = [0, 72, 144, 216, 288];

function Construction() {
  const end = (a: number, r: number) => [240 + r * Math.sin((a * Math.PI) / 180), 240 - r * Math.cos((a * Math.PI) / 180)];
  return (
    <svg viewBox="0 0 480 480" aria-hidden="true" className="absolute inset-0 size-full overflow-visible text-cream/10">
      <g fill="none" stroke="currentColor" strokeWidth="1">
        {[50, 116, 236].map((r, n) => (
          <circle key={r} className="draw" pathLength={1} style={{ "--d": `${200 + n * 150}ms` } as React.CSSProperties}
            cx="240" cy="240" r={r} transform="rotate(-90 240 240)" />
        ))}
        {SPOKES.map((a, n) => {
          const [x, y] = end(a, 250);
          return <line key={a} className="draw" pathLength={1} style={{ "--d": `${500 + n * 80}ms` } as React.CSSProperties}
            x1="240" y1="240" x2={x} y2={y} />;
        })}
      </g>
      <g className="fill-cream/40 font-mono text-[11px]">
        {SPOKES.map((a, n) => {
          const [x, y] = end(a, 262);
          return (
            <text key={a} className="rise" style={{ "--d": `${1100 + n * 60}ms` } as React.CSSProperties}
              x={x} y={y} textAnchor="middle" dominantBaseline="middle">
              {a}°
            </text>
          );
        })}
      </g>
    </svg>
  );
}

function Headline() {
  const lines = [["Own", "your"], ["data."]];
  let n = 0;
  return (
    <h1 className="m-0 font-serif text-[clamp(52px,min(8.5vw,11dvh),104px)] leading-[0.95] font-normal tracking-[-0.035em]">
      {lines.map((words, l) => (
        <span key={l} className="block">
          {words.map((w, i) => (
            <Fragment key={w}>
              {i > 0 && " "}
              <span className="word">
                <span style={{ "--d": `${120 + n++ * 90}ms` } as React.CSSProperties}>{w}</span>
              </span>
            </Fragment>
          ))}
        </span>
      ))}
    </h1>
  );
}

export default function Page() {
  return (
    <div className="relative flex min-h-dvh flex-col overflow-clip bg-charcoal text-cream">
      <PageView />
      <div aria-hidden="true" className="glow pointer-events-none absolute top-1/2 right-[-10%] size-[min(900px,110vw)] -translate-y-1/2 rounded-full" />

      <div className="relative mx-auto flex w-full max-w-6xl flex-1 flex-col px-[max(5vw,16px)]">
        <header className="rise flex items-center justify-between py-5">
          <span className="flex items-center gap-2.5">
            <Mark className="size-7 text-cream" />
            <span className="text-2xl font-semibold tracking-[-0.04em]">shadow</span>
          </span>
          <WaitlistPill />
        </header>

        <main className="grid flex-1 items-center gap-4 py-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-12">
          <div className="min-w-0">
            <Headline />
            <p className="rise mt-5 mb-0 max-w-xl text-lg leading-relaxed text-cream/70 [@media(min-height:760px)]:sm:text-xl" style={{ "--d": "380ms" } as React.CSSProperties}>
              Shadow is an AI assistant that runs on your computer. Your chats, files and memories stay on it, and it
              still works with the Wi-Fi off.
            </p>
            <div className="rise" style={{ "--d": "480ms" } as React.CSSProperties}>
              <WaitlistForm />
            </div>
          </div>

          <Parallax className="relative order-first mx-auto w-[min(28vw,19dvh)] lg:order-last lg:w-[min(100%,62dvh,540px)]">
            <div className="aspect-square">
              <Construction />
              <div className="settle absolute inset-0">
                <Mark className="pinwheel size-full text-bubble" />
              </div>
            </div>
          </Parallax>
        </main>

        <ul className="m-0 grid list-none grid-cols-3 gap-4 border-t border-cream/10 p-0 py-3.5 lg:gap-8">
          {FACTS.map(([title, text], n) => (
            <li key={title} className="rise min-w-0 text-[13px] leading-snug" style={{ "--d": `${700 + n * 80}ms` } as React.CSSProperties}>
              <span className="font-medium text-cream/85">{title}</span>
              <span className="hidden text-cream/45 md:inline"> · {text}</span>
            </li>
          ))}
        </ul>

        <footer className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-cream/10 py-4 text-xs text-cream/45">
          <span className="hidden sm:inline">Own your data. · ai.shdw.co.in</span>
          {COLLECT_URL && <span>Visits are counted without cookies, on our own server.</span>}
        </footer>
      </div>
    </div>
  );
}
