import { Fragment } from "react";
import { Mark } from "@/components/brand";
import { ChatCycle, PageView, Parallax } from "@/components/landing";
import { WaitlistForm } from "@/components/waitlist-form";
import { COLLECT_URL } from "@/lib/track";

const FACTS = [
  ["Runs on your computer", "The AI model runs on your machine. There is no Shadow server for your chats to go to."],
  ["Works offline", "Turn the Wi-Fi off and it still answers, remembers you and works with your files."],
  ["8 GB of memory is enough", "The standard model runs on an 8 GB Mac or PC. With 16 GB you can pick a larger one."],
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
          <span className="flex items-center gap-2 rounded-full border border-cream/15 px-3 py-1 text-sm text-cream/70">
            <span className="relative flex size-2">
              <span className="absolute inset-0 rounded-full bg-bubble motion-safe:animate-ping" />
              <span className="relative size-2 rounded-full bg-bubble" />
            </span>
            Waitlist open
          </span>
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
            <div className="chat-card rise absolute bottom-[-6%] left-[-6%] hidden w-[min(330px,70%)] lg:block" style={{ "--d": "1300ms" } as React.CSSProperties}>
              <ChatCycle />
            </div>
          </Parallax>
        </main>

        <ul className="m-0 grid list-none grid-cols-3 gap-4 border-t border-cream/15 p-0 py-4 lg:gap-10">
          {FACTS.map(([title, text], n) => (
            <li key={title} className="rise min-w-0" style={{ "--d": `${700 + n * 80}ms` } as React.CSSProperties}>
              <p className="m-0 text-sm font-medium sm:text-base">{title}</p>
              <p className="mt-1 mb-0 hidden text-sm leading-relaxed text-cream/55 md:[@media(min-height:760px)]:block">{text}</p>
            </li>
          ))}
        </ul>

        <footer className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-cream/10 py-4 text-xs text-cream/45">
          <span>Own your data. · ai.shdw.co.in</span>
          {COLLECT_URL && <span>Visits are counted without cookies, on our own server.</span>}
        </footer>
      </div>
    </div>
  );
}
