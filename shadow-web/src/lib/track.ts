export const UMAMI_ID = process.env.NEXT_PUBLIC_UMAMI_ID ?? "";

type Event = "form_start" | "waitlist_joined" | "waitlist_error";
type Umami = { track: (name: string, data?: Record<string, string>) => void };

// window.umami exists only once the script loaded, which Analytics skips under Global Privacy Control.
export function track(name: Event, detail = "") {
  (window as { umami?: Umami }).umami?.track(name, detail ? { detail } : undefined);
}
