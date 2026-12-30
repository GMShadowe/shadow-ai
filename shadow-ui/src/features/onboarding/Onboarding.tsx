import { useCallback, useEffect, useMemo, useState, type CSSProperties, type ReactNode } from "react";
import type { ModelInfo } from "@/types";
import { move } from "@/lib/move";

import { getNeededModels, getSettings, testCustomModel, updateSettings } from "@/lib/api";
import type { Json } from "@/lib/api/client";
import EndpointForm from "@/features/settings/EndpointForm";
import { ArrowRightIcon, LogoMark } from "@/components/icons";
import { BLANK, type AssistantProfile, type ToolInfo } from "./AssistantWizard";
import { AccessStep, Limits, Manner, MemoryStep, ModelStep } from "./SetupSteps";
import { SUGGESTED, toolStates, type Access } from "./access";
import Extras from "./Extras";
import PullProgress from "./PullProgress";
import { EMBEDDER, VIDEO_MODEL, builtInTiers, memoryOnTheBox, type Hardware } from "./machine";
import "./onboarding.css";

interface SetupReport {
  models?: ModelInfo[];
  settings?: { workspace?: string };
  tools?: ToolInfo[];
  recommended_model?: string;
  hardware?: Hardware;
  cool?: { on: boolean; default: boolean };
}

/* First run, one thing at a time in the middle of the window. It asks first:
   a quick start is a name and the download; the thorough one is five
   questions, then cards for everything else, which can be skipped.

   It sets up the assistant that already exists rather than creating one: the
   brain makes a 'default' assistant the first time anything asks for one, so
   creating here would leave an unused "Shadow" beside the one the user named.
   PUT /settings writes to whichever assistant is active, which on first run
   is that one. */

type Stage = "welcome" | "name" | "model" | "manner" | "access" | "memory" | "extras" | "download" | "done";
type Way = "quick" | "thorough";

const PATHS: Record<Way, Stage[]> = {
  quick: ["welcome", "name", "download", "done"],
  thorough: ["welcome", "name", "model", "manner", "access", "memory", "extras", "download", "done"],
};
// Where nothing fits, even a quick start has to ask for a model to use.
const QUICK_WITHOUT_A_MODEL: Stage[] = ["welcome", "model", "name", "download", "done"];
const QUESTIONS: Stage[] = ["name", "model", "manner", "access", "memory"];

function Button({ children, onClick, disabled, quiet, arrow }: { children: ReactNode; onClick: () => void; disabled?: boolean; quiet?: boolean; arrow?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`press inline-flex items-center gap-2 rounded-control px-4 py-2.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-40 ${
        quiet
          ? "border border-line text-ink-muted enabled:hover:border-ink-faint enabled:hover:text-ink"
          : "bg-ink text-bg enabled:hover:opacity-90"
      }`}
    >
      {children}
      {arrow && <ArrowRightIcon className="arrow size-4" />}
    </button>
  );
}

function Title({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="mb-9">
      <h1 className="font-serif text-[clamp(2.25rem,5vw,4rem)] font-normal leading-[1.05] tracking-[-0.02em] text-balance text-ink">{children}</h1>
      {sub && <p className="mx-auto mt-4 max-w-lg text-[16px] leading-relaxed text-ink-muted">{sub}</p>}
    </div>
  );
}

export default function Onboarding({ onFinished }: { onFinished: () => void }) {
  const [report, setReport] = useState<SetupReport | null>(null);
  const [stage, setStage] = useState<Stage>("welcome");
  const [way, setWay] = useState<Way | null>(null);
  const [access, setAccess] = useState<Access>(SUGGESTED);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [attempt, setAttempt] = useState(0);
  const [openedACard, setOpenedACard] = useState(false);
  const [profile, setProfile] = useState<AssistantProfile>(BLANK);
  const [tierId, setTierId] = useState("default");
  const [cool, setCool] = useState(false);
  const [apiModel, setApiModel] = useState<{ id: string; label: string; host: string } | null>(null);
  const [missing, setMissing] = useState<string[]>([]);
  const [pull, setPull] = useState<{ index: number; fraction: number | null }>({ index: 0, fraction: null });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getSettings()
      .then((s: SetupReport) => {
        setReport(s);
        setTierId(s.recommended_model ?? "default");
        setCool(!!s.cool?.on);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const hw: Hardware = useMemo(() => report?.hardware ?? {}, [report]);
  const tiers = useMemo(() => builtInTiers(report?.models ?? []), [report]);
  const recommended = report?.recommended_model ?? "default";
  const tier = tiers.find((t) => t.id === tierId) ?? tiers[0];
  const fitsNothing = tiers.length > 0 && tiers.every((t) => !t.fits);
  const display = profile.name.trim() || "Shadow";
  const path = way === "thorough" ? PATHS.thorough : fitsNothing ? QUICK_WITHOUT_A_MODEL : PATHS.quick;
  const index = path.indexOf(stage);
  const model = apiModel?.id ?? tier?.id ?? "default";
  const set = (patch: Partial<AssistantProfile>) => setProfile((p) => ({ ...p, ...patch }));

  // The whole download as one number, each part counted by its size.
  const sizes = missing.map((base) => [EMBEDDER, VIDEO_MODEL].find((m) => m.base === base)?.bytes ?? tier?.bytes ?? 0);
  const total = sizes.reduce((a, b) => a + b, 0);
  const got = sizes.slice(0, pull.index).reduce((a, b) => a + b, 0) + (sizes[pull.index] ?? 0) * (pull.fraction ?? 0);
  const percent = total ? Math.floor((got / total) * 100) : 0;

  const go = useCallback((next: Stage, way: "next" | "back" = "next") => {
    move(way, () => {
      setStage(next);
      setError(null);
    });
  }, []);

  /** Runs something that saves, showing why if it couldn't. */
  async function whileSaving(work: () => Promise<void>) {
    if (saving) return false;
    setSaving(true);
    setError(null);
    try {
      await work();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setSaving(false);
    }
  }

  const saveProfile = async () => {
    await updateSettings({ ...profile, tools: toolStates(access, report?.tools ?? []), name: display, model, cool_mode: cool });
  };

  /* A computer that already has the models skips the download step instead of
     showing bars that finish at once. */
  async function findMissing() {
    const needed = await getNeededModels(model);
    if (!needed.ollama_up) throw new Error("Ollama isn't answering, so nothing can be downloaded yet. Start Ollama and try again.");
    setMissing(needed.missing);
    setPull({ index: 0, fraction: null });
    go(needed.missing.length ? "download" : "done");
  }

  /* Under 8 GB nothing of Shadow's own fits, so setup goes on with the
     model the key reaches, once it has answered. */
  async function apiModelAdded(r: Json) {
    const m = r.model;
    const test = await testCustomModel(m.id).catch((e: Error) => ({ ok: false, detail: e.message }));
    if (!test.ok) {
      setError(test.detail);
      return;
    }
    setApiModel({ id: m.id, label: m.label, host: m.host });
    go(path[index + 1]);
  }

  async function finish() {
    setSaving(true);
    try {
      await updateSettings({ onboarded: true });
      onFinished();
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  function retry() {
    setSkipped([]);
    setAttempt((n) => n + 1);
    go("download");
  }

  const onPullDone = useCallback(() => go("done"), [go]);
  const onPullProgress = useCallback((i: number, fraction: number | null) => setPull({ index: i, fraction }), []);

  function start(chosen: Way) {
    setWay(chosen);
    go(chosen === "quick" && fitsNothing ? "model" : "name");
  }

  /** Moves on, saving after the last question and before the download. */
  function next() {
    const following = path[index + 1];
    if (following === "extras") {
      whileSaving(async () => {
        await saveProfile();
        go("extras");
      });
    } else if (following === "download") {
      whileSaving(async () => {
        if (stage !== "extras") await saveProfile();
        await findMissing();
      });
    } else go(following);
  }

  const moves = (label = "Continue") => (
    <div className="mt-9 flex items-center justify-center gap-2">
      <Button quiet onClick={() => go(path[index - 1], "back")} disabled={saving}>
        Back
      </Button>
      <Button onClick={next} disabled={saving} arrow>
        {saving ? "Saving…" : label}
      </Button>
    </div>
  );

  const banner = error && (
    <div role="alert" className="mx-auto mt-5 max-w-lg rounded-lg border border-danger/40 bg-danger/5 px-3 py-2.5 text-[13px] leading-relaxed text-ink">{error}</div>
  );

  const question = way === "thorough" ? QUESTIONS.indexOf(stage) + 1 : 0;

  return (
    <div className="onb h-full bg-bg" style={{ "--p": index / (path.length - 1) } as CSSProperties}>
      <div className="onb-light" />
      <main key={stage} className="onb-step flex h-full flex-col overflow-y-auto overscroll-contain px-6 py-10">
        <div className="stagger m-auto w-full max-w-5xl text-center">
          {question > 0 && <p className="mb-5 font-mono text-[12px] text-ink-faint">{question} of {QUESTIONS.length}</p>}

          {stage === "welcome" && (
            <>
              <LogoMark className="onb-mark mx-auto mb-9 size-16 text-ink" />
              <h1 className="font-serif text-[clamp(2.75rem,7vw,5.75rem)] font-normal leading-[1.04] tracking-[-0.02em] text-ink">
                Your computer.
                <br />
                Your assistant.
              </h1>
              <p className="mt-6 text-[17px] text-ink-muted">No account. Nothing goes online unless you ask for it.</p>
              <div className="mt-9 flex flex-wrap justify-center gap-2">
                <Button onClick={() => start("quick")} disabled={!report} arrow>
                  Quick start
                </Button>
                <Button quiet onClick={() => start("thorough")} disabled={!report}>
                  Take me through it
                </Button>
              </div>
              {banner}
            </>
          )}

          {stage === "name" && (
            <>
              <p className="text-[17px] text-ink-muted">What should it be called?</p>
              <input
                autoFocus
                value={profile.name}
                maxLength={40}
                placeholder="Shadow"
                aria-label="Name"
                onChange={(e) => set({ name: e.target.value })}
                onKeyDown={(e) => e.key === "Enter" && next()}
                className="my-4 w-full bg-transparent text-center font-serif text-[clamp(2.75rem,7vw,5.75rem)] leading-[1.15] tracking-[-0.02em] text-ink caret-signal placeholder:text-ink-faint/50 focus:outline-none"
              />
              {way === "quick" && !fitsNothing && tier && (
                <div className="mx-auto max-w-lg text-[14px] leading-relaxed text-ink-muted">
                  Shadow picked the {tier.label} model for this computer. It asks before deleting, sending, or running a
                  command that changes anything. The fans may spin up while it answers.
                  <Limits hw={hw} />
                  <button type="button" onClick={() => setWay("thorough")} className="mt-2 text-signal underline-offset-2 hover:underline">
                    Choose these myself
                  </button>
                </div>
              )}
              {banner}
              {moves()}
            </>
          )}

          {stage === "model" && fitsNothing && (
            <>
              <Title
                sub={`Shadow's own models need 8 GB of memory and this computer has ${memoryOnTheBox(hw.ram_total_gb ?? 0)} GB. It can still work here through a model you reach with an API key.`}
              >
                Shadow's models don't fit here.
              </Title>
              <div className="mx-auto max-w-lg text-left">
                <EndpointForm onAdded={apiModelAdded} />
              </div>
              {banner}
              <div className="mt-6">
                <Button quiet onClick={() => go(path[index - 1], "back")}>
                  Back
                </Button>
              </div>
            </>
          )}

          {stage === "model" && tier && !fitsNothing && (
            <>
              <Title>Which model should it run?</Title>
              <ModelStep tiers={tiers} tier={tier} recommended={recommended} hw={hw} cool={cool} onPick={setTierId} onCool={setCool} />
              {moves()}
            </>
          )}

          {stage === "manner" && (
            <>
              <Title>How should {display} talk?</Title>
              <Manner profile={profile} set={set} />
              {moves()}
            </>
          )}

          {stage === "access" && (
            <>
              <Title sub="When it asks, you see exactly what it wants to do.">What may {display} do?</Title>
              <AccessStep access={access} workspace={report?.settings?.workspace ?? "~/shadow_workspace"} onChange={setAccess} />
              {moves()}
            </>
          )}

          {stage === "memory" && (
            <>
              <Title sub="It's all kept in files on this computer. You can read, change and delete it in Settings.">What should it remember?</Title>
              <MemoryStep profile={profile} set={set} />
              {banner}
              {moves()}
            </>
          )}

          {stage === "extras" && (
            <>
              <Title sub="Press a card to set it up, or skip them all. They're in Settings too.">What {display} can do</Title>
              <Extras
                profile={profile}
                onOpen={() => setOpenedACard(true)}
                mac={!!hw.os?.startsWith("macOS")}
                save={(patch) =>
                  whileSaving(async () => {
                    await updateSettings(patch);
                    set(patch);
                  })
                }
              />
              {banner}
              {moves(openedACard ? "Continue" : "Skip")}
            </>
          )}

          {stage === "download" && (
            <>
              <h1 aria-label={`Downloading, ${percent}%`} className="font-serif text-[clamp(4rem,12vw,9rem)] leading-none tracking-[-0.03em] tabular-nums text-ink">
                {percent}%
              </h1>
              <p className="mx-auto mb-10 mt-5 max-w-lg text-[16px] leading-relaxed text-ink-muted">
                Downloading the parts that answer, remember and watch videos. They come from Ollama once and then stay on this computer.
              </p>
              <div className="mx-auto max-w-lg text-left">
                <PullProgress key={attempt} models={missing} onDone={onPullDone} onError={setError} onProgress={onPullProgress} />
              </div>
              {error && (
                <div className="mt-8 flex items-center justify-center gap-2">
                  <Button
                    quiet
                    onClick={() => {
                      setSkipped(missing.slice(pull.index));
                      go("done");
                    }}
                  >
                    Skip for now
                  </Button>
                  <Button onClick={retry} arrow>
                    Try again
                  </Button>
                </div>
              )}
            </>
          )}

          {stage === "done" && skipped.length > 0 && (
            <>
              <Title
                sub={
                  tier && skipped.includes(tier.base)
                    ? `${tier.label}, the model that answers, isn't downloaded, so ${display} can't reply yet.`
                    : `${display} can answer, but ${skipped.includes(EMBEDDER.base) ? "it can't remember things" : "it can't watch videos"} until the rest is downloaded.`
                }
              >
                One thing is missing.
              </Title>
              {banner}
              <div className="flex items-center justify-center gap-2">
                <Button quiet onClick={finish} disabled={saving}>
                  Open Shadow anyway
                </Button>
                <Button onClick={retry} arrow>
                  Try the download again
                </Button>
              </div>
            </>
          )}

          {stage === "done" && !skipped.length && (
            <>
              <LogoMark className="onb-mark mx-auto mb-9 size-16 text-ink" />
              <h1 className="font-serif text-[clamp(2.75rem,7vw,5.75rem)] font-normal leading-[1.04] tracking-[-0.02em] text-balance text-ink">{display} is yours.</h1>
              <p className="mb-9 mt-6 text-[17px] text-ink-muted">Its chats and memory live in a folder on this computer.</p>
              {banner}
              <Button onClick={finish} disabled={saving} arrow>
                Start chatting
              </Button>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
