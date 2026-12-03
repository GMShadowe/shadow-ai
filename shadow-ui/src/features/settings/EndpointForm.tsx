import { useState } from "react";
import type { Json } from "@/lib/api/client";
import { addCustomModel } from "@/lib/api";
import { OutboundIcon } from "@/components/icons";
import { SmallButton, Toggle } from "./controls";

/* OpenAI-compatible providers someone can get a key from in a few minutes.
   No prices: rates change, and a wrong number is worse than none. */
export const API_PROVIDERS = [
  {
    name: "OpenRouter",
    base_url: "https://openrouter.ai/api/v1",
    keys: "https://openrouter.ai/keys",
    what: "Hundreds of models behind one key, some of them free.",
  },
  {
    name: "Groq",
    base_url: "https://api.groq.com/openai/v1",
    keys: "https://console.groq.com/keys",
    what: "Open models, answered very fast.",
  },
  {
    name: "Google AI Studio",
    base_url: "https://generativelanguage.googleapis.com/v1beta/openai/",
    keys: "https://aistudio.google.com/apikey",
    what: "Google's Gemini models.",
  },
  {
    name: "DeepSeek",
    base_url: "https://api.deepseek.com",
    keys: "https://platform.deepseek.com/api_keys",
    what: "DeepSeek's own models, at a low price.",
  },
];

const BLANK = { label: "", base_url: "", model: "", key: "", vision: false };

export default function EndpointForm({ onAdded, onCancel }: { onAdded: (result: Json) => void; onCancel?: () => void }) {
  const [key, setKey] = useState(BLANK);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function add() {
    setBusy(true);
    setError(null);
    try {
      const r = await addCustomModel({ kind: "byok", ...key });
      setKey(BLANK);
      onAdded(r);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="animate-rise mt-3 rounded-lg border border-danger/40 bg-danger/5 p-3">
      <div className="flex items-start gap-2.5">
        <OutboundIcon width={15} height={15} className="mt-0.5 shrink-0 text-danger" />
        <div className="text-xs leading-relaxed text-ink">
          <strong className="font-medium text-danger">This sends your conversation off this computer, and bills you for it.</strong>{" "}
          Everything in a turn goes to the endpoint you name: your messages, files Shadow read, tool
          results, and any images you attach. The provider decides what it keeps. Shadow's other models all
          run here; this one doesn't. Your key is stored in Shadow's data folder, readable only by you, and
          is sent to that endpoint and nowhere else.
          <div className="mt-2">
            The cost is yours. One message is not one call: Shadow works in steps, and at high
            effort a single turn can be dozens of calls, each one sending the whole conversation
            so far. Shadow counts the tokens the provider reports and can cap them, but it
            cannot know your rates, so it never shows a price.
          </div>
        </div>
      </div>

      <div className="mt-3">
        <span className="text-[11px] text-ink-muted">Where to get a key</span>
        <div className="mt-1 grid gap-1 sm:grid-cols-2">
          {API_PROVIDERS.map((p) => (
            <div
              key={p.name}
              className={`rounded-md border px-2.5 py-2 ${key.base_url === p.base_url ? "border-signal" : "border-line"}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] text-ink">{p.name}</span>
                <span className="flex gap-1">
                  <a
                    href={p.keys}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded px-1.5 py-0.5 text-[11px] text-signal underline-offset-2 hover:underline"
                  >
                    Get a key
                  </a>
                  <SmallButton onClick={() => setKey({ ...key, base_url: p.base_url, label: key.label || p.name })}>
                    Use
                  </SmallButton>
                </span>
              </div>
              <div className="mt-0.5 text-[11px] leading-snug text-ink-muted">{p.what}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="mt-3 space-y-2">
        {[
          ["base_url", "Base URL", "https://api.openai.com/v1"],
          ["model", "Model name, as the provider writes it", "gpt-4o-mini"],
          ["label", "Name it (optional)", "Work GPT"],
        ].map(([field, label, placeholder]) => (
          <label key={field} className="block">
            <span className="text-[11px] text-ink-muted">{label}</span>
            <input
              value={String(key[field as keyof typeof key])}
              onChange={(e) => setKey({ ...key, [field]: e.target.value })}
              placeholder={placeholder}
              className="mt-0.5 w-full rounded-md border border-line bg-panel-alt px-2.5 py-1.5 font-mono text-[13px] text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none"
            />
          </label>
        ))}
        <label className="block">
          <span className="text-[11px] text-ink-muted">API key</span>
          <input
            type="password"
            value={key.key}
            onChange={(e) => setKey({ ...key, key: e.target.value })}
            placeholder="sk-…"
            autoComplete="off"
            className="mt-0.5 w-full rounded-md border border-line bg-panel-alt px-2.5 py-1.5 font-mono text-[13px] text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none"
          />
        </label>
        <label className="flex items-center justify-between gap-3 pt-1">
          <span className="text-xs text-ink-muted">
            This model can see images. Leave off if you're not sure — attachments will be refused rather
            than silently dropped.
          </span>
          <Toggle checked={key.vision} onChange={(v) => setKey({ ...key, vision: v })} />
        </label>
      </div>

      {error && <div className="mt-2 text-xs text-danger">{error}</div>}

      <div className="mt-3 flex items-center justify-between gap-2">
        <span className="text-[11px] text-ink-muted">Shadow tests it as soon as you add it.</span>
        <div className="flex gap-2">
          {onCancel && <SmallButton onClick={onCancel}>Cancel</SmallButton>}
          <SmallButton onClick={add} disabled={!key.base_url || !key.model || !key.key || busy}>
            {busy ? "Adding" : "Add and test"}
          </SmallButton>
        </div>
      </div>
    </div>
  );
}
