import { useState } from "react";
import type { Json } from "@/lib/api/client";
import { getCalendarAppCalendars, setCalendarApp } from "@/lib/api";
import { Row, SmallButton, Toggle } from "./controls";

const SELECT =
  "rounded-md border border-line bg-panel-alt px-2 py-1 text-[12.5px] text-ink focus:border-signal focus:outline-none";

/* The Mac's Calendar app as a source: every account added to the Mac, read
   and changed on this computer. Listing the calendars is what makes macOS ask
   for permission, so it happens when the user opens the list, not on load. */
export default function CalendarAppSource({ initial }: { initial: Json }) {
  const [app, setApp] = useState<Json>(initial);
  const [list, setList] = useState<Json[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(next: { on: boolean; names: string[] | null; default: string }) {
    setError(null);
    try {
      setApp((await setCalendarApp(next)).calendar_app);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function open() {
    setBusy(true);
    setError(null);
    try {
      setList((await getCalendarAppCalendars()).calendars);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const names: string[] | null = app.names ?? null;
  const shown = (name: string) => names === null || names.includes(name);
  const writable = (list ?? []).filter((c) => c.writable && shown(c.name)).map((c) => c.name as string);

  function pick(name: string, on: boolean) {
    const all = (list ?? []).map((c) => c.name as string);
    const current = names ?? all;
    const next = on ? [...current, name] : current.filter((n) => n !== name);
    const everything = all.every((n) => next.includes(n));
    save({ on: true, names: everything ? null : next, default: next.includes(app.default) ? app.default : "" });
  }

  return (
    <div className="mt-2">
      <div className="divide-y divide-line">
        <Row
          label="This Mac's Calendar app"
          description="Every account added to the Mac: iCloud, Google, Exchange. Read and changed on this computer, offline too."
        >
          <Toggle
            checked={!!app.on}
            label="Use the Calendar app"
            onChange={(on) => save({ on, names, default: app.default ?? "" })}
          />
        </Row>
      </div>

      {app.on && !list && (
        <div className="mt-2">
          <SmallButton disabled={busy} onClick={open}>
            {busy ? "Asking Calendar" : names ? `${names.length} shown · Change` : "All calendars shown · Choose"}
          </SmallButton>
        </div>
      )}

      {app.on && list && (
        <div className="animate-rise mt-2 rounded-lg border border-line bg-panel p-3">
          <div className="space-y-1.5">
            {list.map((c) => (
              <label key={c.name} className="flex cursor-pointer items-center gap-2 text-[13px] text-ink">
                <input
                  type="checkbox"
                  checked={shown(c.name)}
                  onChange={(e) => pick(c.name, e.target.checked)}
                  className="accent-signal"
                />
                <span className="truncate">{c.name}</span>
                {!c.writable && <span className="text-[11px] text-ink-muted">read-only</span>}
              </label>
            ))}
          </div>
          {writable.length > 0 && (
            <label className="mt-3 flex items-center justify-between gap-2 text-[12px] text-ink-muted">
              New events go to
              <select
                value={writable.includes(app.default) ? app.default : writable[0]}
                onChange={(e) => save({ on: true, names, default: e.target.value })}
                className={SELECT}
              >
                {writable.map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      )}

      {error && <div className="mt-2 text-xs text-danger">{error}</div>}
    </div>
  );
}
