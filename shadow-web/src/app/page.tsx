import { Mark } from "@/components/brand";
import { WaitlistForm } from "@/components/waitlist-form";

const FACTS = [
  ["Runs on your computer", "The AI model runs on your own machine. There is no Shadow server for your chats to go to."],
  ["Works offline", "Turn the Wi-Fi off and it still answers, remembers you and works with your files."],
  ["8 GB of memory is enough", "The standard model runs on an 8 GB Mac or PC. With 16 GB you can pick a larger one."],
];

const SPOKES = [0, 72, 144, 216, 288];

function Construction() {
  const end = (a: number, r: number) => [240 + r * Math.sin((a * Math.PI) / 180), 240 - r * Math.cos((a * Math.PI) / 180)];
  return (
    <svg viewBox="0 0 480 480" aria-hidden="true" className="absolute inset-0 size-full overflow-visible text-cream/10">
      <g fill="none" stroke="currentColor" strokeWidth="1">
        <circle cx="240" cy="240" r="50" />
        <circle cx="240" cy="240" r="116" />
        <circle cx="240" cy="240" r="236" />
        {SPOKES.map((a) => {
          const [x, y] = end(a, 250);
          return <line key={a} x1="240" y1="240" x2={x} y2={y} />;
        })}
      </g>
      <g className="fill-cream/40 font-mono text-[11px]">
        {SPOKES.map((a) => {
          const [x, y] = end(a, 262);
          return (
            <text key={a} x={x} y={y} textAnchor="middle" dominantBaseline="middle">
              {a}°
            </text>
          );
        })}
      </g>
    </svg>
  );
}

function WifiOff() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true" className="size-4">
      <path d="M2 8.8a15 15 0 0 1 20 0M5.5 12.5a10 10 0 0 1 13 0M9 16.2a5 5 0 0 1 6 0M12 19.5h.01M3 3l18 18" />
    </svg>
  );
}

function Preview() {
  return (
    <figure className="m-0 min-w-0">
      <div className="rounded-[22px] border border-cream/10 bg-[#1f1c19] p-3">
        <div className="overflow-hidden rounded-[14px] bg-[#322d28]">
          <div className="flex items-center justify-between border-b border-cream/10 px-4 py-3 text-sm">
            <span className="flex items-center gap-2 font-medium">
              <Mark className="size-4 text-bubble" />
              Shadow
            </span>
            <span className="flex items-center gap-1.5 text-[#f0705f]">
              <WifiOff />
              Wi-Fi off
            </span>
          </div>
          <div className="flex min-h-64 flex-col justify-end gap-4 p-5 sm:p-6">
            <p className="m-0 max-w-[85%] self-end rounded-[18px_18px_6px_18px] bg-bubble px-4 py-3 text-bubble-ink">
              What did we decide for the Goa trip?
            </p>
            <p className="m-0 max-w-[90%] leading-relaxed">
              12 to 15 December, under ₹40,000. You picked the beach stay over the one in town.
            </p>
            <p className="m-0 text-xs text-cream/50">Answered on this computer, no internet</p>
          </div>
        </div>
      </div>
      <figcaption className="mt-3 text-sm text-cream/50">An example chat. Shadow remembers what you decide, on your machine.</figcaption>
    </figure>
  );
}

export default function Page() {
  return (
    <div className="min-h-dvh overflow-x-clip bg-charcoal text-cream">
      <main className="mx-auto w-full max-w-6xl px-[max(5vw,16px)]">
        <header className="flex items-center justify-between py-6 sm:py-8">
          <span className="flex items-center gap-2.5">
            <Mark className="size-7 text-cream" />
            <span className="text-2xl font-semibold tracking-[-0.04em]">shadow</span>
          </span>
          <a href="#join" className="text-sm font-medium text-cream/70 transition-colors hover:text-cream">
            Join the waitlist
          </a>
        </header>

        <section className="grid items-center gap-10 pt-6 pb-16 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-12 lg:pt-10 lg:pb-24">
          <div className="relative order-first mx-auto aspect-square w-full max-w-[min(560px,78vw)] lg:order-last">
            <Construction />
            <Mark className="absolute inset-0 size-full text-bubble" />
          </div>
          <div id="join" className="min-w-0 scroll-mt-8">
            <h1 className="m-0 font-serif text-[clamp(60px,9vw,104px)] leading-[0.92] font-normal tracking-[-0.035em]">
              Own your
              <br />
              data.
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-cream/70 sm:text-xl">
              Shadow is an AI assistant that runs on your computer. Your chats, files and memories stay on it, and it
              still works with the Wi-Fi off.
            </p>
            <WaitlistForm />
          </div>
        </section>

        <section className="grid gap-10 border-t border-cream/15 py-16 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-16">
          <Preview />
          <ul className="m-0 flex list-none flex-col justify-center p-0">
            {FACTS.map(([title, text]) => (
              <li key={title} className="border-b border-cream/10 py-5 first:pt-0 last:border-b-0">
                <p className="m-0 text-lg font-medium">{title}</p>
                <p className="mt-1 leading-relaxed text-cream/60">{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-cream/15 py-8 text-sm text-cream/50">
          <span className="flex items-center gap-2">
            <Mark className="size-4 text-cream/60" />
            Own your data.
          </span>
          <span>ai.shdw.co.in</span>
        </footer>
      </main>
    </div>
  );
}
