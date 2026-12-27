import { useState } from "react";
import PullProgress from "@/features/onboarding/PullProgress";
import type { Handoff } from "@/types";

interface HandoffCardProps {
  handoff: Handoff;
  busy?: boolean;
  onHandoff: (tier: string) => void;
  onSettings?: (section?: string) => void;
}

/* Under a reply that was out of its model's depth: the stronger model that can
   take the same question, or where to add one. */
export default function HandoffCard({ handoff, busy, onHandoff, onSettings }: HandoffCardProps) {
  const { reason, to } = handoff;
  const [pulling, setPulling] = useState(false);
  const [ready, setReady] = useState(!!to?.installed);

  const why = reason === "big" ? "This is a big build for a small model." : "The code still isn't working.";
  const next = !to
    ? "No stronger model fits this computer. One with an API key can do it, but the chat is sent to that provider."
    : to.host
      ? `${to.label} is stronger, but it runs online: this chat would be sent to ${to.host}.`
      : `${to.label} is stronger and also runs on this computer.`;
  const label = !to
    ? "Add an online model"
    : ready
      ? to.host
        ? `Send it to ${to.label}`
        : `Try with ${to.label}`
      : `Download ${to.label}${to.download_gb ? ` (${to.download_gb} GB)` : ""}`;

  function act() {
    if (!to) onSettings?.("models");
    else if (ready) onHandoff(to.tier);
    else setPulling(true);
  }

  return (
    <section aria-label="A stronger model" className="animate-rise rounded-2xl border border-line bg-panel px-4 py-3">
      {pulling && to ? (
        <PullProgress
          models={[to.model]}
          onDone={() => {
            setPulling(false);
            setReady(true);
          }}
          onError={() => setPulling(false)}
        />
      ) : (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5">
          <p className="min-w-52 flex-1 text-[13px] leading-normal text-ink-muted">
            <span className="text-ink">{why}</span> {next}
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={act}
            className="rounded-lg border border-line px-3 py-1.5 text-[13px] text-ink transition-[background-color,border-color,scale] duration-150 ease-smooth enabled:hover:border-ink/25 enabled:hover:bg-ink/[0.04] enabled:active:scale-[0.97] disabled:opacity-50"
          >
            {label}
          </button>
        </div>
      )}
    </section>
  );
}
