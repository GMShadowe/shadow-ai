import type { ReactNode } from "react";
import { Segmented, Toggle } from "@/features/settings/controls";
import { LENGTHS, TONES, type AssistantProfile } from "./AssistantWizard";
import { areas, type Access, type Choice } from "./access";

/* The steps only the thorough setup has. Each asks about one thing, in the
   words of someone who hasn't used Shadow yet. */

const CHOICES: { id: Choice; label: string }[] = [
  { id: "suggested", label: "Suggested" },
  { id: "ask", label: "Ask first" },
  { id: "off", label: "Off" },
];

/* Written by hand to show the difference, and said to be examples. */
const SAMPLES: Record<string, string> = {
  friendly: "Do a quick skim tonight and get some sleep. You'll remember more rested than after three more tired hours.",
  professional: "Sleep is the better choice. Review the main points for 30 minutes, then rest: recall depends on it.",
  casual: "honestly, sleep. skim your notes once, then bed. 2am you won't remember any of it anyway",
  dry: "Sleep. Skim the main points for 30 minutes first.",
};

const field =
  "w-full rounded-lg border border-line bg-panel-alt px-3 py-2 text-base text-ink transition-colors duration-150 " +
  "placeholder:text-ink-faint focus:border-signal focus:outline-none sm:text-sm";

interface StepProps {
  profile: AssistantProfile;
  set: (patch: Partial<AssistantProfile>) => void;
}

function Item({ label, says, control }: { label: string; says: ReactNode; control: ReactNode }) {
  return (
    <div className="px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-2">
        <span className="text-sm text-ink">{label}</span>
        {control}
      </div>
      <p className="mt-1 text-[13px] leading-relaxed text-ink-muted">{says}</p>
    </div>
  );
}

const list = "mb-7 divide-y divide-line rounded-xl border border-line";

export function Manner({ profile, set }: StepProps) {
  return (
    <div className="mb-7 space-y-6">
      <div>
        <Segmented options={TONES} value={profile.tone} onChange={(tone) => set({ tone })} />
        <div className="mt-3 min-h-28 rounded-xl border border-line px-4 py-3.5">
          <p className="text-[12px] text-ink-faint">For example: should I study more or sleep before my exam?</p>
          <p key={profile.tone} className="mt-1.5 animate-fade text-[14px] leading-relaxed text-ink">
            {SAMPLES[profile.tone]}
          </p>
        </div>
      </div>
      <div>
        <div className="mb-2 text-sm text-ink">How long should answers be?</div>
        <Segmented options={LENGTHS} value={profile.response_length} onChange={(response_length) => set({ response_length })} />
      </div>
      <label className="block">
        <span className="text-sm text-ink">Anything it should always know?</span>
        <textarea
          className={`${field} mt-2 min-h-20 resize-y leading-relaxed`}
          value={profile.custom_instructions}
          maxLength={1000}
          placeholder="I'm in my second year of college. Explain maths with examples."
          onChange={(e) => set({ custom_instructions: e.target.value })}
        />
      </label>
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
        label="Notice things on its own"
        says="Saves lasting facts from your chats without being asked. Either way, starting a message with “remember” always saves it."
        control={<Toggle label="Notice things on its own" checked={profile.auto_memory} onChange={(auto_memory) => set({ auto_memory })} />}
      />
      <Item
        label="Look back at earlier chats"
        says="Uses what you said in other chats when it fits the question."
        control={
          <Toggle label="Look back at earlier chats" checked={profile.recent_chats !== false} onChange={(recent_chats) => set({ recent_chats })} />
        }
      />
      <label className="block px-4 py-3.5">
        <span className="text-sm text-ink">Your city, for the weather and local news</span>
        <input
          className={`${field} mt-2`}
          value={profile.location}
          maxLength={80}
          placeholder="Optional"
          onChange={(e) => set({ location: e.target.value })}
        />
      </label>
    </div>
  );
}
