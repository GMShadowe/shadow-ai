import type { TriValue } from "@/features/settings/controls";
import type { ToolInfo } from "./AssistantWizard";

/* What an assistant may do, asked by topic during setup. Settings has the
   same thing tool by tool. */

export type Choice = "suggested" | "ask" | "off";
export type AreaId = "files" | "computer" | "web" | "accounts";

export interface Area {
  id: AreaId;
  label: string;
  groups: string[];
  /** Tools that only look still run by themselves under "Ask first". */
  looksFreely?: boolean;
  says: Partial<Record<Choice, string>>;
}

export const areas = (workspace: string): Area[] => [
  {
    id: "files",
    label: "Files",
    groups: ["Files"],
    looksFreely: true,
    says: {
      suggested: `Reads and writes in its own folder, ${workspace}. Asks before deleting.`,
      ask: `Reads in its own folder, ${workspace}. Asks before changing anything.`,
      off: "Its file tools are off. Commands can still reach files unless you turn those off too.",
    },
  },
  {
    id: "computer",
    label: "Commands and apps",
    groups: ["Computer"],
    says: {
      suggested: "Asks before a command that changes anything, and before opening or closing an app.",
      off: "Can't run commands, check code it wrote or open apps.",
    },
  },
  {
    id: "web",
    label: "The web",
    groups: ["Web"],
    says: {
      suggested: "Searches when a question needs it. The search words go to the search engine.",
      ask: "Asks every time before it goes online.",
      off: "Never searches or opens pages. Answers from what the model knows, which can be out of date.",
    },
  },
  {
    id: "accounts",
    label: "Mail and calendar",
    groups: ["Mail", "Calendar"],
    says: {
      suggested: "Reads them when you ask about them. Asks before sending or changing anything.",
      ask: "Asks every time, even to read.",
      off: "Can't see your mail or calendar.",
    },
  },
];

export type Access = Record<AreaId, Choice>;
export const SUGGESTED: Access = { files: "suggested", computer: "suggested", web: "suggested", accounts: "suggested" };

/** The brain adds these to what is saved, so a suggested tool is sent too: it may have been saved as off before going back. */
export function toolStates(access: Access, tools: ToolInfo[]): Record<string, TriValue> {
  const out: Record<string, TriValue> = {};
  for (const area of areas("")) {
    const choice = access[area.id];
    for (const tool of tools) {
      if (!tool.group || !area.groups.includes(tool.group)) continue;
      if (choice === "off") out[tool.name] = "off";
      else if (choice === "ask" && (!area.looksFreely || tool.danger !== "safe")) out[tool.name] = "ask";
      else if (tool.default) out[tool.name] = tool.default;
    }
  }
  return out;
}
