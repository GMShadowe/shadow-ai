"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Mark } from "@/components/brand";
import { track } from "@/lib/track";

export function PageView() {
  useEffect(() => track("pageview"), []);
  return null;
}

/* Follows the pointer by a few pixels; writes CSS variables instead of re-rendering. */
export function Parallax({ children, className }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const fine = matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)");
    if (!fine.matches) return;
    let frame = 0;
    const move = (e: PointerEvent) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        ref.current?.style.setProperty("--px", String(e.clientX / innerWidth - 0.5));
        ref.current?.style.setProperty("--py", String(e.clientY / innerHeight - 0.5));
      });
    };
    addEventListener("pointermove", move, { passive: true });
    return () => {
      removeEventListener("pointermove", move);
      cancelAnimationFrame(frame);
    };
  }, []);
  return (
    <div ref={ref} className={`parallax ${className ?? ""}`}>
      {children}
    </div>
  );
}

function WifiOff() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true" className="size-3.5">
      <path d="M2 8.8a15 15 0 0 1 20 0M5.5 12.5a10 10 0 0 1 13 0M9 16.2a5 5 0 0 1 6 0M12 19.5h.01M3 3l18 18" />
    </svg>
  );
}

const CHATS = [
  {
    tag: "Wi-Fi off",
    ask: "What did we decide for the Goa trip?",
    answer: "12 to 15 December, under ₹40,000. You picked the beach stay over the one in town.",
    note: "Answered on this computer, no internet",
  },
  {
    tag: "Your files",
    ask: "Add up the amount column in expenses.csv",
    answer: "₹18,420 across 37 rows. Groceries are the biggest share at ₹6,900.",
    note: "Read expenses.csv on this computer",
  },
  {
    tag: "Memory",
    ask: "Remember that I'm vegetarian.",
    answer: "Saved. It stays in my memory on this computer, and you can delete it in Settings.",
    note: "Kept on this computer, never uploaded",
  },
];

const CYCLE_MS = 7000;

export function ChatCycle() {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const t = setInterval(() => setI((n) => (n + 1) % CHATS.length), CYCLE_MS);
    return () => clearInterval(t);
  }, []);
  const chat = CHATS[i];

  return (
    <figure className="m-0 w-full rounded-[22px] border border-cream/10 bg-[#211e1b]/90 p-2.5 backdrop-blur-md">
      <div className="overflow-hidden rounded-[14px] bg-[#322d28]">
        <div className="flex items-center justify-between border-b border-cream/10 px-4 py-2.5 text-sm">
          <span className="flex items-center gap-2 font-medium">
            <Mark className="size-4 text-bubble" />
            Shadow
          </span>
          <span key={chat.tag} className="chat-tag flex items-center gap-1.5 text-xs text-cream/60">
            {i === 0 && <WifiOff />}
            {chat.tag}
          </span>
        </div>
        <div key={i} className="chat flex h-52 flex-col justify-end gap-3 p-4" style={{ "--cycle": `${CYCLE_MS}ms` } as React.CSSProperties}>
          <p className="chat-ask m-0 max-w-[85%] self-end rounded-[18px_18px_6px_18px] bg-bubble px-3.5 py-2.5 text-sm text-bubble-ink">
            {chat.ask}
          </p>
          <div className="grid">
            <span className="chat-dots col-start-1 row-start-1 flex gap-1 self-start py-2" aria-hidden="true">
              <i /><i /><i />
            </span>
            <p className="chat-answer col-start-1 row-start-1 m-0 text-sm leading-relaxed">{chat.answer}</p>
          </div>
          <p className="chat-note m-0 text-xs text-cream/45">{chat.note}</p>
        </div>
      </div>
      <figcaption className="sr-only">Example chats with Shadow</figcaption>
    </figure>
  );
}
