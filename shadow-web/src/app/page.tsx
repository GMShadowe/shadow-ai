import { Mark } from "@/components/brand";
import { WaitlistForm } from "@/components/waitlist-form";

const FACTS = [
  ["Runs on your computer", "The AI model runs on your own machine. There is no Shadow server for your chats to go to."],
  ["Works offline", "Turn the Wi-Fi off and it still answers, remembers you and works with your files."],
  ["8 GB of memory is enough", "The standard model runs on an 8 GB Mac or PC. With 16 GB you can pick a larger one."],
];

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
    <figure className="m-0 w-full">
      <div className="rounded-[22px] bg-[#171513] p-3 shadow-[0_1px_0_rgba(41,37,33,0.08)]">
        <div className="overflow-hidden rounded-[14px] bg-charcoal text-cream">
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-3 text-sm">
            <span className="flex items-center gap-2 font-medium">
              <Mark className="size-4 text-cream" />
              Shadow
            </span>
            <span className="flex items-center gap-1.5 text-[#f0705f]">
              <WifiOff />
              Wi-Fi off
            </span>
          </div>
          <div className="flex min-h-72 flex-col justify-end gap-4 p-5 sm:p-6">
            <p className="m-0 max-w-[85%] self-end rounded-[18px_18px_6px_18px] bg-bubble px-4 py-3 text-bubble-ink">
              What did we decide for the Goa trip?
            </p>
            <p className="m-0 max-w-[90%] leading-relaxed">
              12 to 15 December, under ₹40,000. You picked the beach stay over the one in town.
            </p>
            <p className="m-0 text-xs text-[#a49a8d]">Answered on this computer, no internet</p>
          </div>
        </div>
      </div>
      <figcaption className="mt-3 text-sm text-ink-faint">An example chat. Shadow remembers what you decide, on your machine.</figcaption>
    </figure>
  );
}

export default function Page() {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-6xl flex-col px-[max(5vw,16px)] py-6 sm:py-8">
      <header className="flex items-center gap-2.5">
        <Mark className="size-7 text-ink" />
        <span className="text-2xl font-semibold tracking-[-0.04em]">shadow</span>
      </header>

      <section className="grid flex-1 items-center gap-12 py-12 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:gap-16">
        <div className="min-w-0">
          <h1 className="m-0 font-serif text-[clamp(56px,9vw,112px)] leading-[0.95] font-normal tracking-[-0.03em]">
            Own your data.
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-ink-muted sm:text-xl">
            Shadow is an AI assistant that runs on your computer. Your chats, files and memories stay on it, and it
            still works with the Wi-Fi off.
          </p>
          <WaitlistForm />
        </div>
        <Preview />
      </section>

      <ul className="m-0 grid list-none gap-6 border-t border-ink p-0 pt-6 sm:grid-cols-3">
        {FACTS.map(([title, text]) => (
          <li key={title}>
            <p className="m-0 font-medium text-ink">{title}</p>
            <p className="mt-1 text-sm leading-relaxed text-ink-muted">{text}</p>
          </li>
        ))}
      </ul>
    </main>
  );
}
