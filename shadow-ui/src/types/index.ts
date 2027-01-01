/* Shapes shared across the app. These describe what the brain sends back,
   so they are deliberately loose where the brain is (extra fields pass
   through untouched). */

export type Role = "user" | "assistant" | "error";
export type Rating = "up" | "down" | null;
export type Decision = "allow" | "deny" | "always" | "always_command" | "timeout";

export interface RouterDecision {
  method?: string;
  ms?: number;
  probabilities?: Record<string, number>;
  [key: string]: unknown;
}

export interface ToolRun {
  kind?: undefined;
  name: string;
  args?: Record<string, unknown>;
  result: string | null;
  /** Client-side timing, for the duration shown on a live turn (ms since epoch). */
  startedAt?: number;
  endedAt?: number;
}

export interface PermissionRequest {
  kind: "permission";
  id: string;
  name: string;
  args?: Record<string, unknown>;
  preview?: string | null;
  /** For a command, the rule "Always allow" would save, like "npm test". */
  rule?: string | null;
  /** It deletes something, so it asks every time and "Always allow" isn't offered. */
  once?: boolean;
  decision: Decision | null;
}

export type ToolEntry = ToolRun | PermissionRequest;

export interface Failure {
  kind?: string;
  action?: "pull" | "retry" | "models" | "privacy" | string;
  model?: string;
}

export interface Message {
  id: string;
  /** The React key it was first drawn under, kept when the brain's id replaces the client's. */
  key?: string;
  role: Role;
  content: string;
  images?: string[];
  /** Uploaded videos; the brain also records each as a line in the saved text. */
  videos?: VideoAttachment[];
  /** Attached files and folders, until the brain's text carries them. */
  files?: string[];
  tools?: ToolEntry[];
  route?: string | null;
  router?: RouterDecision | null;
  model?: string;
  effort?: string;
  skill?: string | null;
  stopped?: boolean;
  streaming?: boolean;
  /** When this reply started streaming, client-side; drives the elapsed timer. */
  startedAt?: number;
  /** A placeholder for a reply the brain was already running when the chat loaded. */
  resumed?: boolean;
  error?: Failure | null;
  rating?: Rating;
  /** Options picked on this reply's quiz cards, by tool index. */
  quiz?: Record<string, (number | null)[]>;
  /** Set by the brain on a reply whose tools changed files. */
  workspace?: string;
  /** The files put back when the reply's changes were undone. */
  undone?: string[];
  /** Written in plan mode: a plan waiting for "go ahead". */
  plan_mode?: boolean;
  handoff?: Handoff | null;
  /** What a "remember…" message saved; empty when nothing could be kept. */
  remembered?: string[] | null;
  rating_reason?: string | null;
  rating_reason_code?: string | null;
  /** What the turn is waiting on right now, from a status event. */
  status?: string | null;
  /** The step budget this turn ran with: Cool mode can cap it below the effort's. */
  steps?: number;
  cool?: boolean;
  timing?: Timing | null;
}

/** The job was more than the model in use does well, and what could take it over. */
export interface Handoff {
  /** "big": a whole app was asked for. "stuck": the code it wrote still fails. */
  reason: "big" | "stuck";
  /** null when no stronger model fits this computer and none was added. */
  to: { tier: string; label: string; model: string; installed: boolean; download_gb: number | null; host: string | null } | null;
}

export interface Timing {
  first_token_ms: number | null;
  total_ms: number | null;
  steps: number;
}

export interface Conversation {
  id: string;
  title: string;
  /** null until a saved chat is opened and its messages are fetched */
  messages: Message[] | null;
  saved: boolean;
  updatedAt: string | null;
  voice?: boolean;
  /** Never saved, never in the chat list, and memory is left alone. */
  anonymous?: boolean;
}

export interface ModelInfo {
  id: string;
  label: string;
  model?: string;
  description?: string;
  reason?: string;
  available: boolean;
  vision?: boolean;
  sends_data?: boolean;
  host?: string;
  custom?: boolean;
  /** Whether this computer can run it, downloaded or not. */
  fits?: boolean;
  needs?: string | null;
  /** One or two words on how fast it runs on this computer. */
  expect?: string | null;
  strong?: boolean;
  download_gb?: number | null;
  download_approx?: boolean;
}

export interface FeedbackReason {
  code: string;
  label: string;
}

export interface Status {
  models: ModelInfo[];
  default_model: string;
  efforts: string[];
  default_effort: string;
  router: string;
  workspace: string;
  assistant: { id: string; name: string };
  onboarded: boolean;
  usage: { today: number } | null;
  adapters: string[];
  tools: unknown;
  feedback_reasons: FeedbackReason[];
}

export interface Spend {
  turn: number | null;
  today: number;
  host: string | null;
}

export interface Skill {
  name: string;
  description?: string;
  broken?: boolean;
  /** False for an added skill nobody has reviewed yet, or one whose file changed since. */
  trusted?: boolean;
  [key: string]: unknown;
}

export interface SkillDetail {
  name: string;
  title: string;
  description: string;
  tools: string[];
  content: string;
  added: boolean;
  source: string | null;
  sha256: string;
  trusted: boolean;
  /** Files that came with it, beside its SKILL.md. */
  files: string[];
}

export interface VideoAttachment {
  /** The name the brain stored it under, from POST /videos. */
  file: string;
  name: string;
}

export interface ImageAttachment {
  id: string;
  dataUrl: string;
  base64: string;
}

export interface SearchHit {
  id: string;
  title: string;
  hits: number;
  snippet?: string;
  role?: Role;
}

/** Every event a turn can stream back over SSE. */
export type StreamEvent =
  | {
      type: "route";
      route: string;
      router: RouterDecision;
      model?: string;
      effort?: string;
      skill?: string | null;
      steps?: number;
      cool?: boolean;
    }
  | { type: "status"; text: string }
  | { type: "permission"; id: string; name: string; args?: Record<string, unknown>; preview?: string | null; rule?: string | null; once?: boolean }
  | { type: "permission_result"; id: string; decision: Decision }
  | { type: "tool_start"; name: string; args?: Record<string, unknown> }
  | { type: "tool_end"; name: string; result: string }
  | { type: "token"; text: string }
  | { type: "done"; reply: string; timing?: Timing | null; plan_mode?: boolean; handoff?: Handoff | null; remembered?: string[] | null }
  | { type: "usage"; turn: number; today: number; host: string }
  | { type: "error"; message: string; kind?: string; action?: string; model?: string };

/** The pull endpoint streams its own, looser progress events. */
export type ProgressEvent = { type?: string; [key: string]: unknown };

export type ExportFormat = "md" | "json";
