import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronIcon } from "@/components/icons";
import { Segmented, SmallButton } from "@/features/settings/controls";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { getFeedbackDetails, sendFeedback, type Feedback, type FeedbackDetails } from "@/lib/api";
import { loadPref, PREF, savePref } from "@/lib/prefs";

const KINDS = [
  { id: "problem", label: "Problem" },
  { id: "idea", label: "Idea" },
  { id: "other", label: "Other" },
];

interface FeedbackDialogProps {
  /** What went wrong, when it is opened from something that broke. */
  about?: string;
  onClose: () => void;
}

/* The one form in Shadow whose whole purpose is to send something out, so it says where to, sends nothing by itself,
   and shows the whole request. What is shown and what is sent are the same object. */
export default function FeedbackDialog({ about = "", onClose }: FeedbackDialogProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [kind, setKind] = useState<Feedback["kind"]>("problem");
  const [message, setMessage] = useState(() => about || (loadPref(PREF.feedback) ?? ""));
  const [details, setDetails] = useState<FeedbackDetails | null>(null);
  const [withComputer, setWithComputer] = useState(false);
  const [withLog, setWithLog] = useState(false);
  const [showing, setShowing] = useState(false);
  const [state, setState] = useState<"writing" | "sending" | "sent">("writing");
  const [error, setError] = useState<string | null>(null);
  useFocusTrap(ref, true);

  useEffect(() => {
    getFeedbackDetails()
      .then(setDetails)
      .catch((e) => setError((e as Error).message));
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const feedback: Feedback = {
    kind,
    message: message.trim(),
    ...(withComputer && details && { computer: details.computer }),
    ...(withLog && details?.log && { log: details.log }),
  };

  function write(text: string) {
    setMessage(text);
    savePref(PREF.feedback, text); // a failed send or a closed window doesn't lose what was written
  }

  async function submit() {
    setState("sending");
    setError(null);
    try {
      await sendFeedback(feedback);
      savePref(PREF.feedback, "");
      setState("sent");
    } catch (e) {
      setError((e as Error).message);
      setState("writing");
    }
  }

  const host = details?.host ?? "forms.shdw.co.in";
  return createPortal(
    <div
      ref={ref}
      tabIndex={-1}
      role="dialog"
      aria-modal="true"
      aria-labelledby="feedback-title"
      className="animate-fade fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 text-ink backdrop-blur-sm"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="glass-menu animate-pop flex max-h-[min(680px,92vh)] w-full max-w-lg flex-col gap-4 overflow-y-auto rounded-2xl p-5">
        {state === "sent" ? (
          <>
            <div role="status" className="space-y-1">
              <h2 id="feedback-title" className="text-[15px] font-medium">Sent. Thank you.</h2>
              <p className="text-xs leading-relaxed text-ink-muted">It went to {host}. Nothing else was sent with it.</p>
            </div>
            <div className="flex justify-end">
              <SmallButton onClick={onClose}>Close</SmallButton>
            </div>
          </>
        ) : (
          <>
            <div className="space-y-1">
              <h2 id="feedback-title" className="text-[15px] font-medium">Send feedback</h2>
              <p className="text-xs leading-relaxed text-ink-muted">
                <strong className="font-medium text-ink">This leaves your computer.</strong> When you press Send, Shadow sends what
                you write here over the internet to {host}, to the people who make it. Your chats aren't added.
              </p>
            </div>

            <Segmented value={kind} options={KINDS} onChange={(id: string) => setKind(id as Feedback["kind"])} />

            <textarea
              data-autofocus
              aria-label="Your feedback"
              value={message}
              maxLength={5000}
              rows={5}
              placeholder="What happened, or what would you like?"
              onChange={(e) => write(e.target.value)}
              className="w-full shrink-0 resize-none rounded-md border border-line bg-panel-alt px-3 py-2 text-sm leading-relaxed text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none"
            />

            <div className="space-y-3">
              <Choice
                label="Add this computer's details"
                note={details ? `${details.computer.system}, ${details.computer.chip}, ${details.computer.memory_gb} GB, Shadow ${details.computer.shadow}` : "Looking…"}
                checked={withComputer}
                disabled={!details}
                onChange={setWithComputer}
              />
              <Choice
                label="Send log data too"
                note={
                  details && !details.log
                    ? "There's no log here. Only the desktop app keeps one."
                    : "Helps with a crash. It can hold file names and things Shadow remembered about you, so read it below first."
                }
                checked={withLog}
                disabled={!details?.log}
                onChange={setWithLog}
              />
            </div>

            <div className="text-xs">
              <button
                type="button"
                aria-expanded={showing}
                aria-controls="feedback-request"
                onClick={() => setShowing(!showing)}
                className="flex items-center gap-1.5 text-ink-muted transition-colors duration-150 hover:text-ink"
              >
                <ChevronIcon width={14} height={14} className={`transition-transform duration-200 ease-smooth ${showing ? "rotate-180" : ""}`} />
                See exactly what is sent
              </button>
              {showing && (
                <pre
                  id="feedback-request"
                  tabIndex={0}
                  aria-label="Exactly what is sent"
                  className="mt-2 max-h-36 overflow-y-auto overscroll-contain whitespace-pre-wrap break-words rounded-xl border border-line bg-panel-alt px-3 py-2.5 font-mono text-[11px] leading-relaxed text-ink-muted"
                >
                  {details && `${head(details.request)}\n\n`}
                  {JSON.stringify(feedback, null, 2)}
                </pre>
              )}
            </div>

            {(error || details?.offline) && (
              <p role="alert" className="text-xs leading-relaxed text-danger">
                {error ?? "Offline mode is on, so nothing can be sent. Turn it off in Settings - Privacy."}
              </p>
            )}

            <div className="flex items-center justify-end gap-2">
              <SmallButton onClick={onClose}>Cancel</SmallButton>
              <button
                type="button"
                disabled={!feedback.message || state === "sending" || details?.offline}
                onClick={submit}
                className="rounded-pill bg-ink px-4 py-1.5 text-xs font-medium text-bg transition-[opacity,scale] duration-150 ease-smooth enabled:active:scale-[0.96] disabled:opacity-40"
              >
                {state === "sending" ? "Sending…" : error ? "Try again" : "Send"}
              </button>
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}

function head({ method, url, headers }: FeedbackDetails["request"]) {
  return [`${method} ${url}`, ...Object.entries(headers).map(([name, value]) => `${name}: ${value}`)].join("\n");
}

interface ChoiceProps {
  label: string;
  note: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (on: boolean) => void;
}

function Choice({ label, note, checked, disabled = false, onChange }: ChoiceProps) {
  const id = useId();
  return (
    <label className={`flex items-start gap-2.5 ${disabled ? "" : "cursor-pointer"}`}>
      <input
        type="checkbox"
        aria-labelledby={id}
        aria-describedby={`${id}-note`}
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-[3px] size-3.5 shrink-0 accent-signal"
      />
      <span className="min-w-0">
        <span id={id} className={`block text-[13px] ${disabled ? "text-ink-muted" : "text-ink"}`}>{label}</span>
        <span id={`${id}-note`} className="mt-0.5 block text-xs leading-relaxed text-ink-muted">{note}</span>
      </span>
    </label>
  );
}
