import { useState, type CSSProperties, type ReactNode } from "react";
import { Segmented, Toggle } from "@/features/settings/controls";
import { LENGTHS, TONES, type AssistantProfile } from "./AssistantWizard";
import { areas, type Access, type Choice } from "./access";
import { formatBytes, machineLine, memoryOnTheBox, type Hardware, type Tier } from "./machine";

/* The questions of the thorough setup. Each asks about one thing, in the
   words of someone who hasn't used Shadow yet. */

const CHOICES: { id: Choice; label: string }[] = [
  { id: "suggested", label: "Suggested" },
  { id: "ask", label: "Ask first" },
  { id: "off", label: "Off" },
];

/* Written by hand to show the difference, and said to be examples. */
const SAMPLES: Record<string, Record<string, string>> = {
  friendly: {
    short: "Get some sleep! You'll remember more tomorrow.",
    balanced: "Do a quick skim tonight, then get some sleep. You'll remember more rested than after three more tired hours.",
    detailed:
      "Do a quick skim tonight, then get some sleep. Sleep is when your brain files away what you studied, so three more tired hours can cost you more than they add. Set an alarm half an hour early and go over the hard parts with fresh eyes. You've got this.",
  },
  professional: {
    short: "Sleep is the better choice. Recall depends on it.",
    balanced: "Sleep is the better choice. Review the main points for 30 minutes, then rest, because recall depends on it.",
    detailed:
      "Sleep is the better choice. Review the main points for 30 minutes, then rest, because memory is consolidated during sleep. In the morning, spend 20 minutes on the topics you found most difficult. Avoid starting new material at this stage.",
  },
  casual: {
    short: "sleep. you'll thank yourself tomorrow",
    balanced: "honestly, sleep. skim your notes once, then bed. 2am you won't remember any of it anyway",
    detailed:
      "honestly, sleep. skim your notes once, then bed. 2am you won't remember any of it anyway, and tired you makes silly mistakes on stuff you already know. get up a bit early, go over the two or three things that scare you, eat something, go",
  },
  dry: {
    short: "Sleep.",
    balanced: "Sleep. Skim the main points for 30 minutes first.",
    detailed: "Sleep. Skim the main points for 30 minutes first. In the morning, redo the hardest topic. Don't start anything new.",
  },
};

interface StepProps {
  profile: AssistantProfile;
  set: (patch: Partial<AssistantProfile>) => void;
}

/* Choices as large words. Pointing at one shows what it means before it is
   picked, through onPeek. */
function Words({ label, options, value, onChange, onPeek }: {
  label: string;
  options: readonly { id: string; label: string; disabled?: boolean }[];
  value: string;
  onChange: (id: string) => void;
  onPeek: (id: string | null) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap items-baseline justify-center gap-x-9 gap-y-2" onPointerLeave={() => onPeek(null)}>
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          role="radio"
          aria-checked={o.id === value}
          aria-disabled={o.disabled}
          onClick={() => !o.disabled && onChange(o.id)}
          onPointerEnter={() => onPeek(o.id)}
          onFocus={() => onPeek(o.id)}
          onBlur={() => onPeek(null)}
          className={`press border-b-2 pb-1 font-serif text-[clamp(1.9rem,3.6vw,3rem)] leading-[1.15] tracking-[-0.02em] ${
            o.id === value ? "border-signal text-ink" : `border-transparent text-ink-faint ${o.disabled ? "cursor-not-allowed opacity-50" : "hover:text-ink"}`
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Item({ label, says, control }: { label: string; says: ReactNode; control: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3 py-4">
      <div className="min-w-0 flex-1 basis-72">
        <div className="font-serif text-[1.75rem] leading-tight tracking-[-0.02em] text-ink">{label}</div>
        <p className="mt-1 text-[14px] leading-relaxed text-ink-muted">{says}</p>
      </div>
      {control}
    </div>
  );
}

const list = "mx-auto w-full max-w-2xl divide-y divide-line text-left";

export function Limits({ hw }: { hw: Hardware }) {
  const ram = memoryOnTheBox(hw.ram_total_gb ?? 0);
  return (
    <>
      {hw.runs_on_cpu && (
        <p className="mt-2">
          This computer has no graphics chip Shadow can use, so the model runs on the processor. The first answer in a
          chat can take a minute or more; replies after that come quicker.
        </p>
      )}
      {ram > 0 && ram <= 8 && (
        <p className="mt-2">
          This computer has {ram} GB of memory and Shadow uses about 4 GB while it answers. Close heavy apps and browser
          tabs for the best speed.
        </p>
      )}
    </>
  );
}

export function ModelStep({ tiers, tier, recommended, hw, cool, onPick, onCool }: {
  tiers: Tier[];
  tier: Tier;
  recommended: string;
  hw: Hardware;
  cool: boolean;
  onPick: (id: string) => void;
  onCool: (on: boolean) => void;
}) {
  const [peek, setPeek] = useState<string | null>(null);
  const shown = tiers.find((t) => t.id === peek) ?? tier;
  return (
    <div>
      <p className="mb-8 font-mono text-[12px] text-ink-faint">{machineLine(hw)}</p>
      <Words label="Model" options={tiers.map((t) => ({ id: t.id, label: t.label, disabled: !t.fits }))} value={tier.id} onChange={onPick} onPeek={setPeek} />
      <div key={shown.id} className="mx-auto mt-5 min-h-20 max-w-lg animate-fade text-[15px] leading-relaxed text-ink-muted">
        {shown.fits ? shown.blurb : `Doesn't fit this computer. It needs ${shown.needs}.`}
        <div className="mt-1 font-mono text-[12px] text-ink-faint">
          {shown.base} · {formatBytes(shown.bytes, shown.approx)}
          {shown.id === recommended && " · suggested for this computer"}
        </div>
      </div>
      <div className={`${list} mt-6 border-t border-line`}>
        <Item
          label="Cool mode"
          says={
            <>
              The fans may spin up while it answers. That's the model working here, and it settles after. Cool mode does
              less at once, so it's quieter and a little slower.
              <Limits hw={hw} />
            </>
          }
          control={<Toggle label="Cool mode" checked={cool} onChange={onCool} />}
        />
      </div>
    </div>
  );
}

export function Manner({ profile, set }: StepProps) {
  const [peek, setPeek] = useState<string | null>(null);
  const tone = peek ?? profile.tone;
  const sample = SAMPLES[tone][profile.response_length];
  return (
    <div>
      <Words label="Tone" options={TONES} value={profile.tone} onChange={(id) => set({ tone: id })} onPeek={setPeek} />
      <div className="mx-auto mt-9 flex min-h-60 max-w-xl flex-col gap-3 text-left text-[15px] leading-relaxed">
        <p className="self-end rounded-2xl bg-bubble px-4 py-2 text-bubble-ink">Should I study more or sleep before my exam?</p>
        <p key={sample} aria-live="polite" className="text-[17px] text-ink">
          {sample.split(" ").map((word, i) => (
            <span key={i} className="word" style={{ "--i": i } as CSSProperties}>
              {word}{" "}
            </span>
          ))}
        </p>
        <p className="text-[12px] text-ink-faint">An example, written in advance.</p>
      </div>
      <Segmented options={LENGTHS} value={profile.response_length} onChange={(response_length) => set({ response_length })} />
    </div>
  );
}

export function AccessStep({ access, workspace, onChange }: { access: Access; workspace: string; onChange: (a: Access) => void }) {
  return (
    <div className={list}>
      {areas(workspace).map((area) => (
        <Item
          key={area.id}
          label={area.label}
          says={area.says[access[area.id]]}
          control={
            <Segmented
              options={CHOICES.filter((c) => area.says[c.id])}
              value={access[area.id]}
              onChange={(choice) => onChange({ ...access, [area.id]: choice })}
            />
          }
        />
      ))}
    </div>
  );
}

export function MemoryStep({ profile, set }: StepProps) {
  return (
    <div className={list}>
      <Item
        label="What it notices"
        says={
          profile.auto_memory
            ? "Saves lasting facts from your chats on its own, like your college or your sister's name."
            : "Saves a fact only when you start a message with “remember”."
        }
        control={<Toggle label="What it notices" checked={profile.auto_memory} onChange={(auto_memory) => set({ auto_memory })} />}
      />
      <Item
        label="Earlier chats"
        says={
          profile.recent_chats !== false
            ? "Uses what you said in other chats when it fits the question."
            : "Every chat starts fresh, knowing nothing about the others."
        }
        control={<Toggle label="Earlier chats" checked={profile.recent_chats !== false} onChange={(recent_chats) => set({ recent_chats })} />}
      />
    </div>
  );
}
