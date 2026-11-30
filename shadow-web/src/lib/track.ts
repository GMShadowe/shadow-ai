export const COLLECT_URL = process.env.NEXT_PUBLIC_COLLECT_URL?.replace(/\/$/, "") ?? "";

type Event = "pageview" | "form_start" | "waitlist_joined" | "waitlist_error";

export function track(name: Event, detail = "") {
  if (!COLLECT_URL || (navigator as { globalPrivacyControl?: boolean }).globalPrivacyControl) return;
  const source = new URLSearchParams(location.search).get("utm_source") ?? "";
  navigator.sendBeacon(
    `${COLLECT_URL}/e`,
    JSON.stringify({ n: name, p: location.pathname, r: document.referrer, s: source, w: innerWidth, x: detail }),
  );
}
