import type { Picked } from "@/lib/files";
import type { Rating, StreamEvent, VideoAttachment } from "@/types";
import { ApiError, enc, request, send, stream, url } from "./client";

export interface RunOptions {
  model: string | null;
  effort: string;
}

export interface SendOptions extends RunOptions {
  images?: string[];
  videos?: VideoAttachment[];
  /** Paths from uploadPicked. */
  files?: string[];
  skill?: string | null;
  voice?: boolean;
  anonymous?: boolean;
  planFirst?: boolean;
  studyFirst?: boolean;
}

type OnEvent = (event: StreamEvent) => void;

export function streamMessage(
  conversationId: string,
  message: string,
  options: SendOptions,
  onEvent: OnEvent,
  signal?: AbortSignal,
) {
  return stream<StreamEvent>(
    "/chat/stream",
    {
      conversation_id: conversationId,
      message,
      model: options.model,
      effort: options.effort,
      images: options.images ?? [],
      videos: options.videos ?? [],
      files: options.files ?? [],
      anonymous: options.anonymous ?? false,
      plan_first: options.planFirst ?? false,
      study: options.studyFirst ?? false,
      skill: options.skill ?? null,
      voice: options.voice ?? false,
    },
    onEvent,
    signal,
  );
}

export interface UploadedVideo extends VideoAttachment {
  bytes: number;
  seconds: number;
}

/* A file goes up as its raw bytes, before the message is sent: the brain
   streams it to disk. XHR rather than fetch, because only XHR reports upload
   progress, and a phone video is a gigabyte. */
function uploadBytes<T>(path: string, file: File, onProgress: (fraction: number) => void, signal: AbortSignal): Promise<T> {
  return new Promise((resolve, reject) => {
    const cancelled = () => new DOMException("Upload cancelled", "AbortError");
    if (signal.aborted) return reject(cancelled());
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url(path));
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let data: Record<string, unknown> = {};
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        /* a proxy error page; the status still says what happened */
      }
      if (xhr.status === 200) resolve(data as T);
      else reject(new ApiError((data.detail as string) || `Couldn't attach ${file.name} (${xhr.status}).`, xhr.status));
    };
    xhr.onerror = () => reject(new ApiError(`Couldn't attach ${file.name}: Shadow's brain didn't answer. Check it's running and try again.`));
    xhr.onabort = () => reject(cancelled());
    signal.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(file);
  });
}

export const uploadVideo = (file: File, onProgress: (fraction: number) => void, signal: AbortSignal) =>
  uploadBytes<UploadedVideo>(`/videos?name=${enc(file.name)}`, file, onProgress, signal);

/** Copies a file, or a folder file by file, into the workspace. Returns the path to send. */
export async function uploadPicked(picked: Picked, onProgress: (fraction: number) => void, signal: AbortSignal): Promise<string> {
  let top = "";
  const total = picked.files.length;
  try {
    for (const [i, { path, file }] of picked.files.entries()) {
      const query = `/files?path=${enc(path)}${top ? `&top=${enc(top)}` : ""}`;
      const done = await uploadBytes<{ path: string }>(query, file, (part) => onProgress((i + part) / total), signal);
      top = done.path;
    }
  } catch (e) {
    // Half a folder is worse than none.
    if (top) takeBackFile(top).catch((err: Error) => console.warn("[files] couldn't remove a half-copied folder:", err.message));
    throw e;
  }
  return top;
}

/** Removes the copy of something attached and then taken out before sending. */
export const takeBackFile = (path: string) => request(`/files?path=${enc(path)}`, "Couldn't remove that copy", { method: "DELETE" });

/* Answer the same question again. The brain drops the old reply first, so
   there is never a second answer left behind in chats.db. */
export function regenerateReply(conversationId: string, options: RunOptions, onEvent: OnEvent, signal?: AbortSignal) {
  return stream<StreamEvent>(
    "/chat/regenerate",
    { conversation_id: conversationId, model: options.model, effort: options.effort },
    onEvent,
    signal,
  );
}

/* Change the last question and answer it again. */
export function editMessage(
  conversationId: string,
  message: string,
  options: RunOptions,
  onEvent: OnEvent,
  signal?: AbortSignal,
) {
  return stream<StreamEvent>(
    "/chat/edit",
    { conversation_id: conversationId, message, model: options.model, effort: options.effort },
    onEvent,
    signal,
  );
}

/* Stop asks the brain to end the turn before the connection is dropped, so
   the reply written so far is saved, marked stopped, before the chat is
   re-read. */
export const stopChat = (conversationId: string | null) =>
  send("POST", "/chat/stop", { conversation_id: conversationId }, "Couldn't stop the reply");

/* Laya is slow for its first prediction after under a minute idle. Typing
   is the warning that a message is coming, so it gets warmed then. */
export const warmRouter = (model: string | null, conversationId: string | null) =>
  send("POST", "/router/warm", { model, conversation_id: conversationId }, "Couldn't warm the router");

export const answerPermission = (id: string, decision: string) =>
  send("POST", `/permission/${enc(id)}`, { decision }, "Couldn't send your answer");

export interface RatePayload {
  conversationId: string;
  messageId: string;
  rating: Rating;
  reasonCode?: string | null;
  reason?: string;
}

/* A thumb up or down on one reply, with an optional reason. Training signal,
   so the brain stores the whole turn alongside it. */
export const rateReply = ({ conversationId, messageId, rating, reasonCode, reason }: RatePayload) =>
  send(
    "POST",
    "/feedback",
    {
      conversation_id: conversationId,
      message_id: messageId,
      rating: rating ?? null,
      reason_code: reasonCode ?? null,
      reason: reason ?? "",
    },
    "Couldn't save that rating",
  );

/* The options picked on a quiz card, by the call's place in the reply's
   tools, so a reopened chat shows what was answered. */
export const saveQuizAnswers = (messageId: string, index: number, answers: (number | null)[]) =>
  send("POST", `/messages/${enc(messageId)}/quiz`, { index, answers }, "Couldn't save your answers");

/* Quiz questions the user missed, back when they are due. */
export interface ReviewQuestion {
  id: string;
  question: string;
  options: string[];
  answer: number;
  explain: string;
  source: string;
}
export const getReview = () => request<{ due: ReviewQuestion[]; waiting: number }>("/review", "Couldn't load your questions to go over");
export const answerReview = (id: string, picked: number) =>
  send<{ right: boolean; next: number | null }>("POST", `/review/${enc(id)}`, { picked }, "Couldn't save that answer");
export const removeReview = (id: string) => request(`/review/${enc(id)}`, "Couldn't remove that question", { method: "DELETE" });

export interface FileChange {
  path: string;
  status: "new" | "edited" | "moved" | "deleted";
  /** Where it was before, when it was moved. */
  was: string | null;
  added: number;
  removed: number;
  lines: string[];
  cut: number;
}
export interface ReplyChanges {
  /** The first 200; `total` counts them all. */
  files: FileChange[];
  total: number;
  undone: boolean;
  /** Why it can't be undone, or null when it can. */
  blocked: string | null;
}
export const getChanges = (messageId: string) =>
  request<ReplyChanges>(`/messages/${enc(messageId)}/changes`, "Couldn't look at what changed");
export const undoChanges = (messageId: string) =>
  request<{ undone: string[] }>(`/messages/${enc(messageId)}/undo`, "Couldn't undo that", { method: "POST" });

/** Forgets an anonymous chat in the brain, the only place it was kept. */
export const forgetChat = (cid: string) => send("POST", `/reset/${enc(cid)}`, undefined, "Couldn't close the anonymous chat");

export const listChatNotes = (cid: string) => request(`/conversations/${enc(cid)}/notes`, "Couldn't load this chat's notes");
export const addChatNote = (cid: string, text: string) =>
  send("POST", `/conversations/${enc(cid)}/notes`, { text }, "Couldn't add that note");
export const editChatNote = (id: string, text: string) => send("PATCH", `/notes/${enc(id)}`, { text }, "Couldn't change that note");
export const deleteChatNote = (id: string) => request(`/notes/${enc(id)}`, "Couldn't delete that note", { method: "DELETE" });
export const keepChatNote = (id: string) => send("POST", `/notes/${enc(id)}/keep`, undefined, "Couldn't keep that note");
