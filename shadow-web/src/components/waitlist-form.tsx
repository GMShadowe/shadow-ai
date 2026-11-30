"use client";

import { useState, type FormEvent } from "react";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const COMPUTERS = ["Mac with Apple silicon", "Windows with an NVIDIA card", "Windows without one", "Linux", "Not sure"];

type State = "idle" | "sending" | "done" | "error";

export function WaitlistForm() {
  const [state, setState] = useState<State>("idle");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState("sending");
    const body = new URLSearchParams();
    new FormData(event.currentTarget).forEach((value, key) => body.append(key, String(value)));
    try {
      const res = await fetch("/__forms.html", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: body.toString(),
      });
      setState(res.ok ? "done" : "error");
    } catch {
      setState("error");
    }
  }

  if (state === "done") {
    return (
      <div role="status" className="mt-8 max-w-md rounded-xl border border-line bg-panel px-5 py-4">
        <p className="font-medium text-ink">You&apos;re on the list.</p>
        <p className="mt-1 text-sm text-ink-muted">We&apos;ll email you when Shadow is ready to download.</p>
      </div>
    );
  }

  return (
    <form name="waitlist" onSubmit={submit} className="mt-8 flex max-w-md flex-col gap-3">
      <input type="hidden" name="form-name" value="waitlist" />
      <p hidden>
        <label>
          Leave this empty <input name="bot-field" tabIndex={-1} autoComplete="off" />
        </label>
      </p>

      <label htmlFor="email" className="text-sm font-medium text-ink">Email</label>
      <div className="flex flex-wrap gap-2">
        <input
          id="email"
          name="email"
          type="email"
          required
          autoComplete="email"
          placeholder="you@example.com"
          className="h-12 min-w-0 flex-[1_1_14rem] rounded-lg border border-line-strong/40 bg-panel px-4 text-base text-ink placeholder:text-ink-faint focus:border-signal focus:outline-none"
        />
        <button
          type="submit"
          disabled={state === "sending"}
          className={cn(buttonVariants(), "h-12 flex-[0_0_auto] px-5 text-base")}
        >
          {state === "sending" ? "Joining…" : "Join the waitlist"}
        </button>
      </div>

      <label htmlFor="computer" className="mt-2 text-sm font-medium text-ink">
        What would you run it on? <span className="font-normal text-ink-faint">Optional</span>
      </label>
      <select
        id="computer"
        name="computer"
        defaultValue=""
        className="h-12 rounded-lg border border-line-strong/40 bg-panel px-3 text-base text-ink focus:border-signal focus:outline-none"
      >
        <option value="">Choose one</option>
        {COMPUTERS.map((c) => (
          <option key={c}>{c}</option>
        ))}
      </select>

      {state === "error" && (
        <p role="alert" className="text-sm text-destructive">That didn&apos;t go through. Check your connection and try again.</p>
      )}
      <p className="text-sm text-ink-faint">We only use your email to tell you when Shadow is ready.</p>
    </form>
  );
}
