import type { Status } from "@/types";
import { ApiError, enc, reach, request, send, url } from "./client";

export const getStatus = () => request<Status>("/status", "Brain is not responding");

/* Answers without a token, so "the brain isn't running" can be told apart
   from "the brain is running and rejected us". */
export async function getHealth() {
  const res = await reach(url("/health"));
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(data.detail || `Health check failed (${res.status})`, res.status);
  return data;
}

export const getSettings = () => request("/settings", "Couldn't load settings");
export const updateSettings = (patch: Record<string, unknown>) =>
  send("PUT", "/settings", patch, "Couldn't save settings");

/* The one thing here that leaves the computer: the brain passes it on to the people who make Shadow. */
export interface Feedback {
  kind: "problem" | "idea" | "other";
  message: string;
  computer?: FeedbackDetails["computer"];
  log?: string;
}
export interface FeedbackDetails {
  host: string;
  offline: boolean;
  computer: { shadow: string; system: string; chip: string; memory_gb: number | null; model: string };
  log: string | null;
  request: { method: string; url: string; headers: Record<string, string> };
}
export const getFeedbackDetails = () => request<FeedbackDetails>("/feedback/details", "Couldn't get this computer's details");
export const sendFeedback = (feedback: Feedback) => send("POST", "/feedback/send", feedback, "This wasn't sent. Try again.");
export const logWindowError = (message: string, where: string) =>
  send("POST", "/window-error", { message, where }, "Couldn't log that error");

export const getPrivacy = () => request("/privacy", "Couldn't load the privacy report");
export const clearChats = () => request("/data/chats", "Couldn't delete the chats", { method: "DELETE" });
export const clearLog = () => request("/data/log", "Couldn't clear the log", { method: "DELETE" });

export const listMemory = () => request("/memory", "Couldn't load memory");
export const deleteMemory = (id: string) =>
  request(`/memory/${enc(id)}`, "Couldn't delete that memory", { method: "DELETE" });
export const getRecentChats = () => request("/memory/recent", "Couldn't load the last chats' summaries");
export const editMemory = (id: string, patch: { text?: string; core?: boolean }) =>
  send("PATCH", `/memory/${enc(id)}`, patch, "Couldn't change that memory");
export const clearMemory = () => request("/memory", "Couldn't clear memory", { method: "DELETE" });

export const getGreetings = () => request<{ greetings?: string[] }>("/greetings", "Couldn't load greetings");

/* Link previews. The brain fetches the page and passes the image through,
   so no linked site ever sees the user's address. */
export const getPreviews = (urls: string[]) => send("POST", "/preview", { urls }, "Couldn't load link previews");
export const previewImage = (target: string) => url(`/preview/image?u=${enc(target)}`);

export const openWorkspaceFile = (path: string, reveal = false) => send("POST", "/open-file", { path, reveal }, "Couldn't open that file");

export interface FileInfo {
  path: string;
  name: string;
  kind: string;
  folder: boolean;
  /** How many files a folder holds; 1 for a file. */
  files: number;
  bytes: number;
}

export const getFileInfo = (path: string) => request<FileInfo>(`/files/info?path=${enc(path)}`, "Couldn't look at that file");
/** The file itself, or a folder as a zip. */
export const fileDownloadUrl = (path: string) => url(`/files/download?path=${enc(path)}`);

/* Voice mode: audio in, text out, all on this computer. */
export async function transcribe(wav: BodyInit) {
  const res = await reach(url("/stt"), { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(data.detail || "Couldn't transcribe that audio", res.status);
  return data;
}

export const getSttStatus = () => request("/stt/status", "Couldn't check the speech model");

/* Voice mode: text in, audio out, spoken by a local piper voice. */
export async function speak(text: string, signal?: AbortSignal) {
  const res = await reach(url("/tts"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
    signal,
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(data.detail || "Couldn't speak that reply", res.status);
  }
  return res.blob();
}

export const getTtsStatus = () => request("/tts/status", "Couldn't check the voice");

/* The mail account. The password only ever goes *to* the brain; it comes back
   as a hint like "…abcd". Saving signs in first, so a wrong password stores
   nothing. */
export const getConnectors = () => request("/connectors", "Couldn't load connectors");
export const saveMailAccount = (body: unknown) => send("PUT", "/connectors/mail", body, "Couldn't add that mail account");
export const testMailAccount = () =>
  request("/connectors/mail/test", "Couldn't reach your mail server", { method: "POST" });
export const removeMailAccount = () =>
  request("/connectors/mail", "Couldn't remove the mail account", { method: "DELETE" });

/* Calendars, read through their private iCal addresses. The address goes to
   the brain once and only its host comes back. */
export const addCalendar = (body: { name: string; url: string }) =>
  send("POST", "/connectors/calendars", body, "Couldn't add that calendar");
export const testCalendar = (id: string) =>
  request(`/connectors/calendars/${encodeURIComponent(id)}/test`, "Couldn't read that calendar", { method: "POST" });
export const getCalendarAppCalendars = () =>
  request("/connectors/calendar-app", "Couldn't ask the Calendar app for its calendars");
export const setCalendarApp = (body: { on: boolean; names: string[] | null; default: string }) =>
  send("PUT", "/connectors/calendar-app", body, "Couldn't save the Calendar app settings");
export const removeCalendar = (id: string) =>
  request(`/connectors/calendars/${encodeURIComponent(id)}`, "Couldn't remove that calendar", { method: "DELETE" });

/* Background tasks a chat started: shell commands left running, finished
   ones with how they ended. */
export const getChatTasks = (cid: string) => request(`/conversations/${enc(cid)}/tasks`, "Couldn't load background tasks");
export const getTask = (tid: string) => request(`/tasks/${enc(tid)}`, "Couldn't read that task");
export const stopTask = (tid: string) => request(`/tasks/${enc(tid)}/stop`, "Couldn't stop that task", { method: "POST" });
export const dismissTask = (tid: string) =>
  request(`/tasks/${enc(tid)}`, "Couldn't clear that task", { method: "DELETE" });

/* The newspaper: today's issue, the archive, and making a new one (a
   background task). */
export const getNewspaper = () => request("/newspaper", "Couldn't load the paper");
export const getNewspaperIssue = (date: string) => request(`/newspaper/${enc(date)}`, "Couldn't load that issue");
export const makeNewspaper = (chat: string | null) => send("POST", "/newspaper", { chat }, "Couldn't start the paper");

export interface Person {
  id?: string;
  name: string;
  brief: string;
  email: string;
}
export const listPeople = () => request<{ people: Person[]; max: number }>("/people", "Couldn't load people");
export const savePerson = (person: Person) =>
  send<{ person: Person }>("POST", "/people", person, "Couldn't save that person");
export const deletePerson = (id: string) =>
  request(`/people/${enc(id)}`, "Couldn't remove that person", { method: "DELETE" });

/* Text selected in another app, waiting in the brain for the page that the
   Ask Shadow menu item opened. */
export interface Selection {
  text: string;
  cut: boolean;
}
export interface SelectionService {
  supported: boolean;
  installed: boolean;
  warning?: string | null;
}
export const getSelection = (id: string) => request<Selection>(`/selection/${enc(id)}`, "Couldn't get the selected text");
export const getSelectionService = () =>
  request<SelectionService>("/selection/service", "Couldn't check the Services menu");
export const setSelectionService = (on: boolean) =>
  send<SelectionService>("PUT", "/selection/service", { on }, "Couldn't change the Services menu");

/* Routines: a message Shadow sends itself at a set time. Days are 0 (Monday) to 6. */
export interface Routine {
  id?: string;
  name: string;
  message: string;
  newspaper: boolean;
  time: string;
  days: number[];
  aid: string;
  enabled: boolean;
  /** A reminder: its name is what to say, and no model runs. */
  remind?: boolean;
  /** Happens once, on this day (YYYY-MM-DD). Empty when it repeats. */
  date?: string;
  running?: boolean;
}
export const listRoutines = () => request<{ routines: Routine[]; max: number }>("/routines", "Couldn't load your routines");
export const saveRoutine = (routine: Routine) => send("POST", "/routines", routine, "Couldn't save that routine");
export const runRoutine = (id: string) =>
  request(`/routines/${enc(id)}/run`, "Couldn't run that routine", { method: "POST" });
export const deleteRoutine = (id: string) =>
  request(`/routines/${enc(id)}`, "Couldn't remove that routine", { method: "DELETE" });
