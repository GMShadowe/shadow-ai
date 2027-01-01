import { expect, test } from "vitest";
import type { ToolInfo } from "./AssistantWizard";
import { SUGGESTED, toolStates } from "./access";

const tools: ToolInfo[] = [
  { name: "read_file", group: "Files", danger: "safe", default: "on" },
  { name: "delete_file", group: "Files", danger: "dangerous", default: "ask" },
  { name: "write_file", group: "Files", danger: "caution", default: "on" },
  { name: "run_command", group: "Computer", danger: "caution", default: "ask" },
  { name: "web_search", group: "Web", danger: "safe", default: "on" },
  { name: "about_me", group: "Self", danger: "safe", default: "on" },
];
const defaults = { read_file: "on", delete_file: "ask", write_file: "on", run_command: "ask", web_search: "on" };

test("the suggested choices are the brain's own defaults, said out loud", () => {
  expect(toolStates(SUGGESTED, tools)).toEqual(defaults);
});

test("asking first covers going online, but not looking at files", () => {
  expect(toolStates({ ...SUGGESTED, files: "ask", web: "ask" }, tools)).toEqual({ ...defaults, write_file: "ask", web_search: "ask" });
});

test("off turns off the whole topic and nothing else", () => {
  expect(toolStates({ ...SUGGESTED, files: "off" }, tools)).toEqual({ ...defaults, read_file: "off", delete_file: "off", write_file: "off" });
});
