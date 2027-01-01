import { logWindowError } from "@/lib/api";

const MOST = 20;
let sent = 0;

/** Puts a mistake in the window into Shadow's own log on this computer, where a crash can be looked up later. */
export function reportWindowError(error: unknown): void {
  if (sent >= MOST) return; // one that repeats on every frame would fill the log
  sent += 1;
  const { message, stack } = error instanceof Error ? error : { message: String(error), stack: "" };
  logWindowError(message.slice(0, 2000), (stack ?? "").slice(0, 6000)).catch((e) => console.warn("[window] couldn't log an error:", (e as Error).message));
}

export function watchWindowErrors(): void {
  window.addEventListener("error", (e) => reportWindowError(e.error ?? e.message));
  window.addEventListener("unhandledrejection", (e) => reportWindowError(e.reason));
}
