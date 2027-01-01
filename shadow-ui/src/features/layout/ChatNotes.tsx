import { useEffect, useState } from "react";
import { BrainIcon, CheckIcon, PencilIcon, TrashIcon } from "@/components/icons";
import type { Json } from "@/lib/api/client";
import { addChatNote, deleteChatNote, editChatNote, keepChatNote, listChatNotes } from "@/lib/api";

/* Chat memory: notes Shadow keeps about this chat, in its prompt even after
   older messages are trimmed. Shadow writes them in the background once the
   chat goes quiet, so the list is read again every few seconds while the
   window is in front. */

const NOTES_POLL_MS = 10_000;

const ICON_BUTTON =
  "shrink-0 rounded-xs p-1 text-ink-faint opacity-0 transition-[opacity,color] duration-150 hover:text-ink focus-visible:opacity-100 group-hover:opacity-100";

function NoteRow({ note, onChanged, onError }: { note: Json; onChanged: () => void; onError: (e: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(note.text);
  const [kept, setKept] = useState(false);

  async function act(run: () => Promise<unknown>) {
    try {
      await run();
      onChanged();
      return true;
    } catch (e) {
      onError((e as Error).message);
      return false;
    }
  }

  async function save() {
    if (text.trim() === note.text) return setEditing(false);
    if (await act(() => editChatNote(note.id, text))) setEditing(false);
  }

  return (
    <li className="group -mx-1.5 flex items-start gap-1 rounded-md px-1.5 py-1.5 hover:bg-ink/[0.04]">
      <div className="min-w-0 flex-1">
        {editing ? (
          <input
            autoFocus
            aria-label="Edit note"
            value={text}
            maxLength={200}
            onChange={(e) => setText(e.target.value)}
            onBlur={save}
            onKeyDown={(e) => {
              if (e.key === "Enter") save();
              if (e.key === "Escape") {
                setText(note.text);
                setEditing(false);
              }
            }}
            className="w-full rounded-md border border-signal bg-panel-alt px-1.5 py-0.5 text-[13px] text-ink focus:outline-none"
          />
        ) : (
          <div className="text-[13px] leading-snug text-ink">{note.text}</div>
        )}
        <div className="mt-0.5 text-[11px] text-ink-faint">{note.source === "shadow" ? "Shadow noted" : "You added"}</div>
      </div>
      <button
        type="button"
        disabled={kept}
        onClick={() => act(() => keepChatNote(note.id)).then((ok) => ok && setKept(true))}
        title={kept ? "Kept in long-term memory" : "Keep forever: every chat can find it"}
        aria-label={kept ? "Kept in long-term memory" : "Keep forever"}
        className={`${ICON_BUTTON} ${kept ? "text-ok opacity-100" : ""}`}
      >
        {kept ? <CheckIcon width={13} height={13} /> : <BrainIcon width={13} height={13} />}
      </button>
      <button type="button" onClick={() => setEditing(true)} aria-label="Edit note" className={ICON_BUTTON}>
        <PencilIcon width={13} height={13} />
      </button>
      <button
        type="button"
        onClick={() => act(() => deleteChatNote(note.id))}
        aria-label="Delete note"
        className={`${ICON_BUTTON} hover:text-danger`}
      >
        <TrashIcon width={13} height={13} />
      </button>
    </li>
  );
}

export default function ChatNotes({ chatId, version, anonymous = false }: { chatId: string | null; version: number; anonymous?: boolean }) {
  const [loaded, setLoaded] = useState<{ chat: string | null; notes: Json[]; max: number }>({ chat: null, notes: [], max: 12 });
  const notes = loaded.chat === chatId ? loaded.notes : [];
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    if (!chatId || anonymous) return;
    let live = true;
    const load = () =>
      listChatNotes(chatId)
        .then((r) => {
          if (!live) return;
          setLoaded({ chat: chatId, notes: r.notes, max: r.max });
          setError(null);
        })
        .catch((e: Error) => live && setError(e.message));
    load();
    const poll = window.setInterval(() => document.visibilityState === "visible" && load(), NOTES_POLL_MS);
    return () => {
      live = false;
      window.clearInterval(poll);
    };
  }, [chatId, version, reload, anonymous]);

  const refresh = () => setReload((n) => n + 1);

  if (anonymous) {
    return <p className="text-[12.5px] leading-normal text-ink-faint">An anonymous chat keeps no notes, and Shadow can't see your memories in it.</p>;
  }

  async function add() {
    if (!chatId || !draft.trim()) return;
    try {
      await addChatNote(chatId, draft);
      setDraft("");
      setError(null);
      refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
      {notes.length === 0 ? (
        <p className="text-[12.5px] leading-normal text-ink-faint">
          {chatId
            ? "Decisions, numbers and names from this chat show up here once it goes quiet. They stay in Shadow's mind even when older messages are trimmed."
            : "Notes about this chat show up here once it has started."}
        </p>
      ) : (
        <ul className="space-y-px">
          {notes.map((n) => (
            <NoteRow key={`${n.id}:${n.text}`} note={n} onChanged={refresh} onError={setError} />
          ))}
        </ul>
      )}
      {chatId && notes.length < loaded.max && (
        <input
          value={draft}
          maxLength={200}
          aria-label="Add a note to this chat"
          placeholder="Add a note"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && add()}
          className="mt-2 h-8 w-full rounded-md border border-line bg-transparent px-2 text-[13px] text-ink placeholder:text-ink-faint focus:border-signal focus:outline-none"
        />
      )}
      {error && <p className="mt-1.5 text-[12px] text-danger">{error}</p>}
    </>
  );
}
