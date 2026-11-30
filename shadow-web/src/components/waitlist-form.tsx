"use client";

import { useState, type FormEvent } from "react";
import { Mark } from "@/components/brand";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { COLLECT_URL, track } from "@/lib/track";

const COMPUTERS = [
  ["Mac with Apple silicon", "Mac"],
  ["Windows with an NVIDIA card", "Windows + NVIDIA"],
  ["Windows without one", "Windows"],
  ["Linux", "Linux"],
  ["Not sure", "Not sure"],
];

// Netlify Forms until the collector's address is set at build time.
const ENDPOINT = COLLECT_URL ? `${COLLECT_URL}/waitlist` : "/__forms.html";

type State = "idle" | "sending" | "done" | "error";

export function WaitlistForm() {
  const [state, setState] = useState<State>("idle");
  const [started, setStarted] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("sending");
    const data = new FormData(event.currentTarget);
    const body = new URLSearchParams();
    data.forEach((value, key) => body.append(key, String(value)));
    try {
      const res = await fetch(ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: body.toString(),
      });
      setState(res.ok ? "done" : "error");
      track(res.ok ? "waitlist_joined" : "waitlist_error", res.ok ? String(data.get("computer") ?? "") : String(res.status));
    } catch {
      setState("error");
      track("waitlist_error", "network");
    }
  }

  function start() {
    if (started) return;
    setStarted(true);
    track("form_start");
  }

  if (state === "done") {
    return (
      <div role="status" className="pop-in mt-7 flex max-w-md items-start gap-3 rounded-2xl border border-cream/15 bg-cream/[0.04] px-5 py-4">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
          strokeLinejoin="round" aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-bubble">
          <path className="tick-draw" pathLength={1} d="M20 6 9 17l-5-5" />
        </svg>
        <div>
          <p className="m-0 font-medium text-cream">You&apos;re on the list.</p>
          <p className="mt-1 mb-0 text-sm text-cream/60">We&apos;ll email you once, when Shadow is ready to download.</p>
        </div>
      </div>
    );
  }

  return (
    <form name="waitlist" onSubmit={submit} onFocus={start} className="mt-6 flex max-w-lg flex-col gap-4">
      <input type="hidden" name="form-name" value="waitlist" />
      <p hidden>
        <label>
          Leave this empty <input name="bot-field" tabIndex={-1} autoComplete="off" />
        </label>
      </p>

      <div className="relative flex flex-wrap gap-2" aria-busy={state === "sending"}>
        <label htmlFor="email" className="sr-only">Email</label>
        <input
          id="email"
          name="email"
          type="email"
          required
          autoComplete="email"
          placeholder="Your email"
          readOnly={state === "sending"}
          className="h-12 min-w-0 flex-[1_1_10rem] rounded-2xl border border-cream/20 bg-cream/[0.05] px-4 text-base text-cream transition-colors duration-150 placeholder:text-cream/40 focus:border-bubble focus:outline-none"
        />
        <button
          type="submit"
          disabled={state === "sending"}
          className={cn(buttonVariants(), "group h-12 disabled:opacity-100 flex-[0_0_auto] gap-2 rounded-2xl px-4 text-base sm:px-5")}
        >
          {state === "sending" ? (
            <>
              <Mark className="spin size-4" />
              Sending
            </>
          ) : (
            <>
              Join the waitlist
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
                strokeLinejoin="round" aria-hidden="true"
                className="size-4 transition-transform duration-150 ease-[var(--ease-smooth)] pointer-fine:group-hover:translate-x-0.5">
                <path d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            </>
          )}
        </button>
        {state === "sending" && <span aria-hidden="true" className="sending-line absolute inset-x-3 -bottom-2 h-0.5 rounded-full" />}
      </div>

      <fieldset className="m-0 border-0 p-0">
        <legend className="mb-2 p-0 text-sm text-cream/70">
          What would you run it on? <span className="text-cream/45">Optional</span>
        </legend>
        <div className="flex flex-wrap gap-1.5">
          {COMPUTERS.map(([value, label]) => (
            <label
              key={value}
              className="cursor-pointer rounded-full border border-cream/15 px-3 py-1.5 text-[13px] sm:text-sm text-cream/75 transition-colors duration-150 select-none has-checked:border-bubble has-checked:bg-bubble has-checked:text-bubble-ink has-focus-visible:ring-2 has-focus-visible:ring-bubble/60 pointer-fine:hover:border-cream/40 pointer-fine:hover:text-cream"
            >
              <input type="radio" name="computer" value={value} className="sr-only" />
              {label}
            </label>
          ))}
        </div>
      </fieldset>

      {state === "error" && (
        <p role="alert" className="m-0 text-sm text-[#f0705f]">That didn&apos;t go through. Check your connection and try again.</p>
      )}
      <p className="m-0 text-sm text-cream/45">We only use your email to tell you when Shadow is ready.</p>
    </form>
  );
}
