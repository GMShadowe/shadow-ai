"use client";

import { useEffect, useRef, type ReactNode } from "react";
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

export function WaitlistPill() {
  return (
    <a
      href="#email"
      onClick={(e) => {
        const input = document.getElementById("email");
        if (!input) return;
        e.preventDefault();
        input.focus();
      }}
      className="group flex items-center gap-2.5 rounded-full border border-cream/15 bg-cream/[0.04] py-1.5 pr-3.5 pl-3 text-sm text-cream/80 transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-bubble/60 focus-visible:outline-none pointer-fine:hover:border-cream/30 pointer-fine:hover:text-cream"
    >
      <span className="beacon relative size-2 rounded-full bg-bubble" aria-hidden="true" />
      Waitlist open
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
        strokeLinejoin="round" aria-hidden="true"
        className="-ml-1 size-3.5 text-cream/50 transition-[translate,color] duration-150 ease-[var(--ease-smooth)] pointer-fine:group-hover:translate-x-0.5 pointer-fine:group-hover:text-cream">
        <path d="M5 12h14M13 6l6 6-6 6" />
      </svg>
    </a>
  );
}
