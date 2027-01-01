import { useState } from "react";
import type { Json } from "@/lib/api/client";
import { addCalendar, removeCalendar, testCalendar } from "@/lib/api";
import { CalendarIcon } from "@/components/icons";
import { GroupTitle, Note, Row, SmallButton } from "./controls";
import CalendarAppSource from "./CalendarAppSource";
import { confirmed } from "@/lib/confirm";

const FIELD =
  "mt-0.5 w-full rounded-md border border-line bg-panel-alt px-2.5 py-1.5 text-[13px] text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none";

const SOURCES: { id: string; label: string }[] = [
  { id: "google", label: "Google" },
  { id: "outlook", label: "Outlook" },
  { id: "icloud", label: "iCloud" },
];

function upcoming(status: Json) {
  const n = status?.next_week;
  if (n == null) return "";
  const count = ` · ${n === 0 ? "nothing" : n === 1 ? "1 event" : `${n} events`} in the next 7 days`;
  if (status.app_calendar) return `${count} · changes go to “${status.app_calendar}” in Calendar`;
  return status.app_problem ? `${count} · ${status.app_problem}` : count;
}

/* Calendars read through their private iCal addresses; changes go through
   the Mac's Calendar app in the brain, not through these. The address is a credential, so it
   goes to the brain once and only the host comes back. */
export default function CalendarConnector({
  initial,
  problem,
  help,
  max,
  offline,
  calendarApp,
}: {
  initial: Json[];
  problem: string | null;
  help: Record<string, string>;
  max: number;
  offline: boolean;
  calendarApp?: Json;
}) {
  const [held, setHeld] = useState<Json[]>(initial);
  const [statuses, setStatuses] = useState<Record<string, Json>>({});
  const [adding, setAdding] = useState(false);
  const [source, setSource] = useState("google");
  const [form, setForm] = useState({ name: "", url: "" });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(what: string, fn: () => Promise<void>) {
    setBusy(what);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const save = () =>
    run("save", async () => {
      const r = await addCalendar({ name: form.name.trim(), url: form.url.trim() });
      setHeld(r.calendars);
      setStatuses((s) => ({ ...s, [r.status.id]: r.status }));
      setAdding(false);
      setForm({ name: "", url: "" });
    });

  return (
    <div>
      <GroupTitle>Calendars</GroupTitle>
      <Note>
        {calendarApp?.available
          ? "Shadow reads and changes your calendars through the Mac's Calendar app, so any account added to this Mac works with nothing to paste, and asks you before every change. You can also add a calendar by its private iCal link, read straight from its server."
          : "Shadow reads your calendars through their private iCal link, straight from the calendar's server, so it can tell you what's on and when you're free."}{" "}
        Anyone with an iCal link can read that calendar, so Shadow keeps it in a file only you can open and never shows it
        again. With a model that sends the conversation out, calendars are off.
      </Note>

      {calendarApp?.available && <CalendarAppSource initial={calendarApp} />}

      {problem && <div className="mt-2 text-xs text-danger">{problem}</div>}

      {held.length > 0 && (
        <div className="mt-2 divide-y divide-line">
          {held.map((c) => (
            <Row key={c.id} label={c.name} description={`${c.host}${upcoming(statuses[c.id])}`}>
              <div className="flex items-center gap-2">
                <SmallButton
                  disabled={offline || busy === `test:${c.id}`}
                  onClick={() =>
                    run(`test:${c.id}`, async () => {
                      const r = await testCalendar(c.id);
                      setStatuses((s) => ({ ...s, [c.id]: r.status }));
                    })
                  }
                >
                  {busy === `test:${c.id}` ? "Reading" : "Test"}
                </SmallButton>
                <SmallButton
                  danger
                  onClick={() =>
                    run(`remove:${c.id}`, async () => {
                      if (!(await confirmed(`Remove ${c.name}? Shadow forgets its address.`))) return;
                      setHeld((await removeCalendar(c.id)).calendars);
                    })
                  }
                >
                  Remove
                </SmallButton>
              </div>
            </Row>
          ))}
        </div>
      )}

      {error && <div className="mt-2 text-xs text-danger">{error}</div>}

      {!adding && held.length < max && (
        <div className="mt-3">
          <SmallButton disabled={offline} onClick={() => setAdding(true)}>
            <span className="flex items-center gap-1.5">
              <CalendarIcon width={14} height={14} />
              {held.length ? "Add another calendar by link" : "Add a calendar by link"}
            </span>
          </SmallButton>
          {offline && <div className="mt-1.5 text-[11px] text-ink-muted">Turn offline mode off to add one.</div>}
        </div>
      )}

      {adding && (
        <div className="animate-rise mt-3 rounded-lg border border-line bg-panel p-3">
          <div className="flex flex-wrap gap-1.5">
            {SOURCES.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setSource(s.id)}
                className={`rounded-pill border px-3 py-1 text-[12.5px] transition-[background-color,border-color,color,scale] duration-150 ease-smooth enabled:active:scale-[0.96] ${
                  source === s.id
                    ? "border-signal bg-signal/10 text-ink"
                    : "border-line text-ink-muted hover:border-ink/20 hover:text-ink"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
          {help[source] && <div className="mt-2 text-[11.5px] leading-relaxed text-ink-muted">{help[source]}</div>}

          <div className="mt-3 space-y-2">
            <label className="block">
              <span className="text-[11px] text-ink-muted">iCal address</span>
              <input
                type="password"
                value={form.url}
                onChange={(e) => setForm({ ...form, url: e.target.value })}
                placeholder="https://calendar.google.com/calendar/ical/…/basic.ics"
                autoComplete="off"
                spellCheck={false}
                className={`${FIELD} font-mono`}
              />
            </label>
            <label className="block">
              <span className="text-[11px] text-ink-muted">Name (optional)</span>
              <input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Work"
                maxLength={40}
                className={FIELD}
              />
            </label>
          </div>

          <div className="mt-3 flex items-center justify-between gap-2">
            <span className="text-[11px] text-ink-muted">Shadow reads the calendar before saving anything.</span>
            <div className="flex gap-2">
              <SmallButton onClick={() => setAdding(false)}>Cancel</SmallButton>
              <SmallButton onClick={save} disabled={!form.url.trim() || busy === "save"}>
                {busy === "save" ? "Reading" : "Add"}
              </SmallButton>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
