import type { Selection } from "@/lib/api";
import { ASKS } from "@/lib/selection";
import IconButton from "@/components/ui/IconButton";
import { CloseIcon } from "@/components/icons";

interface SelectionCardProps {
  selection: Selection | null;
  error: string | null;
  disabled: boolean;
  onAsk: (question: string) => void;
  onStart: (question: string) => void;
  onDismiss: () => void;
}

/* What was selected in another app, under the prompt bar where the starters
   sit: pick what to do with it, or type a question about it above. */
export default function SelectionCard({ selection, error, disabled, onAsk, onStart, onDismiss }: SelectionCardProps) {
  return (
    <section aria-label="Selected text" className="animate-rise mx-auto mt-5 max-w-[48rem] rounded-2xl border border-line bg-panel p-3.5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-[13px] font-medium text-ink">Text you selected</h2>
        <IconButton label="Remove the selected text" onClick={onDismiss}>
          <CloseIcon width={14} height={14} />
        </IconButton>
      </div>
      {error && <p role="alert" className="mt-1 text-[13px] text-danger">{error}</p>}
      {selection && (
        <>
          <p tabIndex={0} className="mt-1.5 max-h-28 overflow-y-auto whitespace-pre-wrap break-words text-[13px] leading-normal text-ink-muted">
            {selection.text}
          </p>
          {selection.cut && <p className="mt-1.5 text-xs text-ink-faint">It was too long, so Shadow has only the start of it.</p>}
          <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">
            {ASKS.map((a) => (
              <button
                key={a.label}
                type="button"
                disabled={disabled}
                onClick={() => (a.finish ? onStart : onAsk)(a.ask)}
                className="rounded-lg border border-line px-3 py-2 text-left transition-[background-color,border-color,scale] duration-150 ease-smooth enabled:hover:border-ink/25 enabled:hover:bg-ink/[0.03] enabled:active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40"
              >
                <span className="block text-[13px] font-medium text-ink">{a.label}</span>
                <span className="block text-xs text-ink-muted">{a.hint}</span>
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
