import { getStore } from "@netlify/blobs";

const PER_DAY = 5;

type Context = { ip: string; next: () => Promise<Response> };
declare const Netlify: { env: { get: (name: string) => string | undefined } };

// The IP is never stored: only a hash salted with a secret, under today's date.
// shortcut: earlier days' counters stay in the store; prune by prefix if it ever grows.
async function counterKey(ip: string, day: string) {
  const salt = Netlify.env.get("SIGNUP_SALT") ?? "";
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${salt}:${day}:${ip}`));
  return `${day}/${Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("")}`;
}

export default async function signupLimit(request: Request, context: Context) {
  if (request.method !== "POST") return context.next();
  const key = await counterKey(context.ip, new Date().toISOString().slice(0, 10));
  const store = getStore({ name: "signup-limit", consistency: "strong" });
  const count = Number((await store.get(key)) ?? 0);
  if (count >= PER_DAY) {
    return new Response("Too many sign-ups from this network today. Try again tomorrow.", { status: 429 });
  }
  await store.set(key, String(count + 1));
  return context.next();
}

export const config = { path: "/__forms.html" };
