"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { UMAMI_ID, track } from "@/lib/track";

/* Umami counts page views on its own; not loaded at all for browsers sending Global Privacy Control. */
export function Analytics() {
  useEffect(() => {
    if (!UMAMI_ID || (navigator as { globalPrivacyControl?: boolean }).globalPrivacyControl) return;
    if (document.querySelector("script[data-website-id]")) return;
    const script = document.createElement("script");
    script.src = "https://cloud.umami.is/script.js";
    script.defer = true;
    script.dataset.websiteId = UMAMI_ID;
    script.dataset.doNotTrack = "true";
    document.head.append(script);

    // Umami only measures time between events, so mark how long the page was actually on screen.
    let seconds = 0;
    const timer = setInterval(() => {
      if (document.visibilityState !== "visible") return;
      seconds += 1;
      if (seconds === 10) track("stayed_10s");
      if (seconds === 30) {
        track("stayed_30s");
        clearInterval(timer);
      }
    }, 1000);
    return () => clearInterval(timer);
  }, []);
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
