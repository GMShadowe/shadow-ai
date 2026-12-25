import { useMemo, useState, type ReactNode } from "react";
import type { Option } from "@/components/ui/Segmented";
import type { ModelInfo } from "@/types";

import { GroupTitle, Note, Row, Segmented, TriState, Toggle, type TriValue } from "@/features/settings/controls";

export interface ToolInfo {
  name: string;
  description?: string;
  group?: string;
  danger?: string;
  default?: TriValue;
  state?: TriValue;
  [key: string]: unknown;
}

export interface AssistantProfile {
  name: string;
  model: string;
  effort: string;
  tone: string;
  response_length: string;
  custom_instructions: string;
  auto_memory: boolean;
  location: string;
  tools: Record<string, TriValue>;
  [key: string]: unknown;
}

/* Making or editing an assistant. Shared by first-run setup and the
   dashboard, so the two can never drift apart.

   Quick start is the name and nothing else - every other field has a
   sensible default and can be changed in Settings afterwards. Customize is
   the same fields the Settings window has, because an assistant *is* its
   profile; it reuses the Settings controls rather than growing a second set
   that looks almost right. */

const EFFORTS: Option<string>[] = [
  { id: "low", label: "Low", hint: "Answers directly. Fastest." },
  { id: "medium", label: "Medium", hint: "Answers directly, and does longer jobs." },
  { id: "high", label: "High", hint: "Thinks before each step. Slower, more careful." },
];

const TONES: Option<string>[] = [
  { id: "friendly", label: "Friendly" },
  { id: "professional", label: "Professional" },
  { id: "casual", label: "Casual" },
  { id: "dry", label: "Dry", hint: "No flattery or filler. Code, steps and tables when they help." },
];

const LENGTHS: Option<string>[] = [
  { id: "short", label: "Short" },
  { id: "balanced", label: "Balanced" },
  { id: "detailed", label: "Detailed" },
];

/* What a tool is set to when this assistant has no opinion about it yet.

   The brain sends it as `default` (tools/state.py decides), so this can't
   drift from what the brain will actually do. The fallback is only for an
   older brain. Deliberately not read from the tool's reported `state`: that
   belongs to whichever assistant is active, not the one being edited here.
*/
function defaultState(tool: ToolInfo): TriValue {
  if (tool.default) return tool.default;
  if (tool.name === "run_command" || tool.name === "open_app") return "ask";
  return tool.danger === "dangerous" ? "ask" : "on";
}

export const BLANK: AssistantProfile = {
  name: "",
  model: "default",
  effort: "medium",
  tone: "friendly",
  response_length: "balanced",
  custom_instructions: "",
  auto_memory: false,
  location: "",
  tools: {},
};

function Field({ label, description, children }: { label: ReactNode; description?: ReactNode; children: ReactNode }) {
  return (
    <label className="block py-3.5">
      <div className="text-sm text-ink">{label}</div>
      {description && <div className="mt-0.5 text-xs leading-relaxed text-ink-muted">{description}</div>}
      <div className="mt-2">{children}</div>
    </label>
  );
}

const input =
  "w-full rounded-lg border border-line bg-panel-alt px-3 py-2 text-base sm:text-sm text-ink " +
  "placeholder:text-ink-muted focus:border-signal focus:outline-none " +
  "transition-colors duration-150";

export default function AssistantWizard({
  value,
  onChange,
  models = [],
  tools = [],
  recommended,
  showTools = true,
  nameError,
}: {
  value: AssistantProfile;
  onChange: (next: AssistantProfile) => void;
  models?: ModelInfo[];
  tools?: ToolInfo[];
  recommended?: string | null;
  showTools?: boolean;
  nameError?: string | null;
}) {
  const [section, setSection] = useState("basics");
  const set = (patch: Partial<AssistantProfile>) => onChange({ ...value, ...patch });

  const modelOptions = useMemo<Option<string>[]>(
    () =>
      models.map((m) => ({
        id: m.id,
        label: m.label,
        hint: m.available ? m.description : m.reason,
        disabled: !m.available,
      })),
    [models]
  );

  const groups = useMemo(() => {
    const out = new Map<string, ToolInfo[]>();
    for (const t of tools) {
      const key = t.group ?? "Other";
      if (!out.has(key)) out.set(key, []);
      out.get(key)!.push(t);
    }
    return [...out.entries()];
  }, [tools]);

  const picked = models.find((m) => m.id === value.model);

  const sections: Option<string>[] = [
    { id: "basics", label: "Basics" },
    { id: "personality", label: "Personality" },
    ...(showTools ? [{ id: "tools", label: "Tools" }] : []),
    { id: "memory", label: "Memory" },
  ];

  return (
    <div className="space-y-4">
      <Segmented options={sections} value={section} onChange={setSection} />

      {section === "basics" && (
        <div className="divide-y divide-line">
          <Field
            label="Name"
            description="What this assistant calls itself. It goes in every reply it writes, so pick something you'll want to read."
          >
            <input
              className={input}
              value={value.name}
              autoFocus
              maxLength={40}
              placeholder="Shadow"
              onChange={(e) => set({ name: e.target.value })}
            />
            {nameError && <div className="mt-1.5 text-xs text-danger">{nameError}</div>}
          </Field>

          <Field
            label="Model"
            description={
              picked && !picked.available
                ? picked.reason
                : "Bigger models answer better and run slower. Anything your computer can't run is greyed out."
            }
          >
            <Segmented options={modelOptions} value={value.model} onChange={(model) => set({ model })} />
            {recommended && (
              <div className="mt-2 text-xs text-ink-muted">
                Recommended for this computer: {models.find((m) => m.id === recommended)?.label ?? recommended}.
              </div>
            )}
          </Field>

          <Field label="Effort" description="How hard it works on an answer. High thinks first, so it is slower.">
            <Segmented options={EFFORTS} value={value.effort} onChange={(effort) => set({ effort })} />
          </Field>
        </div>
      )}

      {section === "personality" && (
        <div className="divide-y divide-line">
          <Field label="Tone" description="How it sounds.">
            <Segmented options={TONES} value={value.tone} onChange={(tone) => set({ tone })} />
          </Field>

          <Field label="Answer length" description="How much it says when it has a choice.">
            <Segmented
              options={LENGTHS}
              value={value.response_length}
              onChange={(response_length) => set({ response_length })}
            />
          </Field>

          <Field
            label="Instructions"
            description="Anything it should always know or always do. This goes into every prompt, so keep it short."
          >
            <textarea
              className={`${input} min-h-20 resize-y leading-relaxed`}
              value={value.custom_instructions}
              maxLength={1000}
              placeholder="e.g. I write Python. Prefer standard library over new dependencies."
              onChange={(e) => set({ custom_instructions: e.target.value })}
            />
          </Field>
        </div>
      )}

      {section === "tools" && (
        <div className="space-y-1">
          <Note>
            What this assistant may do on this computer. Ask pauses and waits for you, every
            time. The router picks a smaller set than this for each message, so these are the
            limits, not the list it gets.
          </Note>
          {groups.map(([group, items]) => (
            <div key={group}>
              <GroupTitle>{group}</GroupTitle>
              <div className="divide-y divide-line">
                {items.map((t) => (
                  <Row key={t.name} label={t.name} description={t.description}>
                    <TriState
                      value={value.tools?.[t.name] ?? defaultState(t)}
                      onChange={(state) => set({ tools: { ...(value.tools ?? {}), [t.name]: state } })}
                    />
                  </Row>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {section === "memory" && (
        <div className="divide-y divide-line">
          <Row
            label="Remember things on its own"
            description="Saves durable facts from a conversation without being asked. Off by default; you can always say 'remember that…' instead."
          >
            <Toggle label="Remember things on its own" checked={value.auto_memory} onChange={(auto_memory) => set({ auto_memory })} />
          </Row>
          <Field
            label="Location"
            description="Only used to look up the weather, and only when you ask for it. Leave it empty and nothing is ever sent."
          >
            <input
              className={input}
              value={value.location}
              maxLength={80}
              placeholder="e.g. Ahmedabad"
              onChange={(e) => set({ location: e.target.value })}
            />
          </Field>
        </div>
      )}
    </div>
  );
}
