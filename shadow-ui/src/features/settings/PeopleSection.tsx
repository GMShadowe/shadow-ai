import { useEffect, useState } from "react";
import { deletePerson, listPeople, savePerson, type Person } from "@/lib/api";
import { PencilIcon, PlusIcon, TrashIcon } from "@/components/icons";
import { GroupTitle, Note, SmallButton } from "./controls";
import { confirmed } from "@/lib/confirm";

const FIELD =
  "w-full rounded-md border border-line bg-panel-alt px-2.5 py-1.5 text-[13px] text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none";
const ICON_BUTTON =
  "shrink-0 rounded-xs p-1 text-ink-muted transition-colors duration-150 hover:text-ink focus-visible:text-ink";
const BLANK: Person = { name: "", brief: "", email: "" };

function PersonForm({ start, onSave, onCancel }: { start: Person; onSave: (p: Person) => Promise<boolean>; onCancel: () => void }) {
  const [person, setPerson] = useState(start);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<Person>) => setPerson({ ...person, ...patch });

  async function save() {
    setBusy(true);
    const ok = await onSave(person);
    setBusy(false);
    if (ok) onCancel();
  }

  return (
    <div className="animate-rise space-y-2 rounded-lg border border-line bg-panel p-3">
      <input autoFocus className={FIELD} value={person.name} maxLength={80} placeholder="Name" aria-label="Name"
        onChange={(e) => set({ name: e.target.value })} />
      <input className={FIELD} value={person.brief} maxLength={300} placeholder="Who they are to you, like my sister, studies in Pune"
        aria-label="Short brief" onChange={(e) => set({ brief: e.target.value })} />
      <input className={`${FIELD} font-mono`} value={person.email} type="email" placeholder="Email (optional)"
        aria-label="Email" onChange={(e) => set({ email: e.target.value })} />
      <div className="flex justify-end gap-2">
        <SmallButton onClick={onCancel}>Cancel</SmallButton>
        <SmallButton onClick={save} disabled={!person.name.trim() || busy}>{busy ? "Saving" : "Save"}</SmallButton>
      </div>
    </div>
  );
}

/* The people the user knows. The email is only for mailing them: Shadow
   writes a name in the mail tool and the brain fills in the address. */
export default function PeopleSection() {
  const [people, setPeople] = useState<Person[] | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = () =>
    listPeople()
      .then((r) => setPeople(r.people))
      .catch((e: Error) => setError(e.message));

  useEffect(() => {
    reload();
  }, []);

  async function save(person: Person) {
    try {
      await savePerson(person);
      setError(null);
      await reload();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    }
  }

  async function remove(person: Person) {
    if (!(await confirmed(`Remove ${person.name}? Shadow forgets their brief and email.`))) return;
    try {
      await deletePerson(person.id!);
      await reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (!people) {
    return error ? <div className="text-xs text-danger">{error}</div> : <div className="shimmer text-sm">Loading</div>;
  }

  return (
    <div>
      <GroupTitle>People</GroupTitle>
      <Note>
        The people you know, so Shadow knows who you mean. Tell Shadow about someone in a chat, or add them here. An
        email is used only to mail that person: Shadow writes their name, and the address is filled in on this
        computer. With a model that sends the conversation out, people are off.
      </Note>

      {error && <div className="mt-2 text-xs text-danger">{error}</div>}

      <ul className="mt-3 space-y-1.5">
        {people.map((person) =>
          editing === person.id ? (
            <li key={person.id}>
              <PersonForm start={person} onSave={save} onCancel={() => setEditing(null)} />
            </li>
          ) : (
            <li key={person.id} className="flex items-start gap-2 rounded-lg border border-line bg-panel px-3 py-2">
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-medium text-ink">{person.name}</div>
                {person.brief && <div className="text-[13px] text-ink-muted">{person.brief}</div>}
                {person.email && <div className="truncate font-mono text-xs text-ink-muted">{person.email}</div>}
              </div>
              <button type="button" className={ICON_BUTTON} aria-label={`Edit ${person.name}`} onClick={() => setEditing(person.id!)}>
                <PencilIcon width={14} height={14} />
              </button>
              <button type="button" className={ICON_BUTTON} aria-label={`Remove ${person.name}`} onClick={() => remove(person)}>
                <TrashIcon width={14} height={14} />
              </button>
            </li>
          ),
        )}
      </ul>

      <div className="mt-3">
        {editing === "new" ? (
          <PersonForm start={BLANK} onSave={save} onCancel={() => setEditing(null)} />
        ) : (
          <SmallButton onClick={() => setEditing("new")}>
            <span className="flex items-center gap-1.5">
              <PlusIcon width={14} height={14} />
              Add a person
            </span>
          </SmallButton>
        )}
        {!people.length && editing !== "new" && (
          <div className="mt-1.5 text-[11px] text-ink-muted">No one yet. Try telling Shadow "Riya is my sister".</div>
        )}
      </div>
    </div>
  );
}
