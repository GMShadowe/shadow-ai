import { useEffect, useState } from "react";
import { deleteRoutine, listAssistants, listRoutines, runRoutine, saveRoutine, type Routine } from "@/lib/api";
import { PencilIcon, PlusIcon, TrashIcon } from "@/components/icons";
import { Note, SmallButton, Toggle } from "./controls";
import { confirmed } from "@/lib/confirm";

const FIELD =
  "w-full rounded-md border border-line bg-panel-alt px-2.5 py-1.5 text-[13px] text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none";
const ICON_BUTTON =
  "shrink-0 rounded-xs p-1 text-ink-muted transition-colors duration-150 hover:text-ink focus-visible:text-ink";
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

interface Assistant {
  id: string;
  name: string;
}

function when(r: Routine): string {
  if (r.date) {
    const day = new Date(`${r.date}T00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
    return `Once, ${day} at ${r.time}`;
  }
  const days =
    r.days.length === 7 ? "Every day" : r.days.join() === "0,1,2,3,4" ? "Weekdays" : r.days.map((d) => DAYS[d].slice(0, 3)).join(", ");
  return `${days} at ${r.time}`;
}

function RoutineForm({ start, assistants, onSave, onCancel }: { start: Routine; assistants: Assistant[]; onSave: (r: Routine) => Promise<boolean>; onCancel: () => void }) {
  const [routine, setRoutine] = useState(start);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<Routine>) => setRoutine({ ...routine, ...patch });
  const ready = routine.name.trim() && routine.time && (routine.date || routine.days.length) && (routine.remind || routine.message.trim() || routine.newspaper);

  async function save() {
    setBusy(true);
    const ok = await onSave(routine);
    setBusy(false);
    if (ok) onCancel();
  }

  return (
    <div className="animate-rise space-y-2.5 rounded-lg border border-line bg-panel p-3">
      <input autoFocus className={FIELD} value={routine.name} maxLength={60} placeholder={routine.remind ? "What to remind you of" : "Name, like Morning briefing"} aria-label={routine.remind ? "What to remind you of" : "Name"}
        onChange={(e) => set({ name: e.target.value })} />
      {!routine.remind && <>
      <textarea className={`${FIELD} resize-y`} rows={2} value={routine.message} maxLength={2000}
        placeholder="What to ask, like what's on my calendar today?" aria-label="What to ask"
        onChange={(e) => set({ message: e.target.value })} />
      <div className="flex items-center justify-between gap-3 text-[13px] text-ink">
        Make my newspaper too
        <Toggle checked={routine.newspaper} onChange={(newspaper) => set({ newspaper })} label="Make my newspaper too" />
      </div>
      </>}
      <div className="flex flex-wrap items-center gap-2">
        <input type="time" className={FIELD} style={{ width: "auto" }} value={routine.time} aria-label="Time" onChange={(e) => set({ time: e.target.value })} />
        {routine.date ? (
          <input type="date" className={FIELD} style={{ width: "auto" }} value={routine.date} aria-label="Day" onChange={(e) => e.target.value && set({ date: e.target.value })} />
        ) : (
        <div role="group" aria-label="Days" className="flex gap-1">
          {DAYS.map((day, d) => {
            const on = routine.days.includes(d);
            return (
              <button key={day} type="button" aria-label={day} aria-pressed={on}
                onClick={() => set({ days: on ? routine.days.filter((x) => x !== d) : [...routine.days, d].sort() })}
                className={`h-7 w-7 rounded-pill border text-xs transition-colors duration-150 ${on ? "border-signal bg-signal/15 text-ink" : "border-line text-ink-muted hover:text-ink"}`}>
                {day[0]}
              </button>
            );
          })}
        </div>
        )}
      </div>
      {assistants.length > 1 && (
        <select className={FIELD} value={routine.aid} aria-label="Assistant" onChange={(e) => set({ aid: e.target.value })}>
          {assistants.map((a) => (
            <option key={a.id} value={a.id}>{a.name}</option>
          ))}
        </select>
      )}
      <div className="flex justify-end gap-2">
        <SmallButton onClick={onCancel}>Cancel</SmallButton>
        <SmallButton onClick={save} disabled={!ready || busy}>{busy ? "Saving" : "Save"}</SmallButton>
      </div>
    </div>
  );
}

export default function RoutinesSection() {
  const [routines, setRoutines] = useState<Routine[] | null>(null);
  const [assistants, setAssistants] = useState<Assistant[]>([]);
  const [active, setActive] = useState("");
  const [max, setMax] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function reload() {
    const [r, a] = await Promise.all([listRoutines(), listAssistants()]);
    setRoutines(r.routines);
    setMax(r.max);
    setAssistants(a.assistants);
    setActive(a.active);
  }

  useEffect(() => {
    reload().catch((e: Error) => setError(e.message));
  }, []);

  async function act(change: () => Promise<unknown>) {
    try {
      await change();
      await reload();
      setError(null);
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    }
  }

  const save = (r: Routine) => act(() => saveRoutine(r));

  async function remove(r: Routine) {
    if (await confirmed(`Remove ${r.name}?${r.remind ? "" : " The chats it already made stay."}`)) act(() => deleteRoutine(r.id!));
  }

  if (!routines) {
    return error ? <div className="text-xs text-danger">{error}</div> : <div className="shimmer text-sm">Loading</div>;
  }

  const blank: Routine = { name: "", message: "", newspaper: false, time: "07:00", days: [0, 1, 2, 3, 4, 5, 6], aid: active, enabled: true };

  return (
    <div>
      <Note>
        Each one asks Shadow something at a set time and saves the answer as a new chat. Shadow has to be running and the
        computer awake. One missed while it slept runs when it wakes, up to 3 hours late. Routines wait below 20% battery,
        always use a model on this computer, and skip any tool set to Ask, since you aren't there to approve it. Reminders
        you ask for in a chat are here too. They only notify you, so battery doesn't matter, and a one-time reminder that was missed comes as soon
        as Shadow is back.
      </Note>

      {error && <div className="mt-2 text-xs text-danger">{error}</div>}

      <ul className="mt-3 space-y-1.5">
        {routines.map((r) =>
          editing === r.id ? (
            <li key={r.id}>
              <RoutineForm start={r} assistants={assistants} onSave={save} onCancel={() => setEditing(null)} />
            </li>
          ) : (
            <li key={r.id} className="flex items-center gap-2 rounded-lg border border-line bg-panel px-3 py-2">
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-medium text-ink">{r.name}</div>
                <div className="truncate text-xs text-ink-muted">
                  {r.remind && "Reminder. "}
                  {when(r)}
                  {assistants.length > 1 && `, ${assistants.find((a) => a.id === r.aid)?.name ?? "deleted assistant"}`}
                </div>
              </div>
              {!r.remind && <SmallButton onClick={() => act(() => runRoutine(r.id!))} disabled={r.running}>{r.running ? "Running" : "Run now"}</SmallButton>}
              <button type="button" className={ICON_BUTTON} aria-label={`Edit ${r.name}`} onClick={() => setEditing(r.id!)}>
                <PencilIcon width={14} height={14} />
              </button>
              <button type="button" className={ICON_BUTTON} aria-label={`Remove ${r.name}`} onClick={() => remove(r)}>
                <TrashIcon width={14} height={14} />
              </button>
              <Toggle checked={r.enabled} onChange={(enabled) => save({ ...r, enabled })} label={`${r.name} is on`} />
            </li>
          ),
        )}
      </ul>

      <div className="mt-3">
        {editing === "new" ? (
          <RoutineForm start={blank} assistants={assistants} onSave={save} onCancel={() => setEditing(null)} />
        ) : (
          routines.filter((r) => !r.remind).length < max && (
            <SmallButton onClick={() => setEditing("new")}>
              <span className="flex items-center gap-1.5">
                <PlusIcon width={14} height={14} />
                Add a routine
              </span>
            </SmallButton>
          )
        )}
      </div>
    </div>
  );
}
