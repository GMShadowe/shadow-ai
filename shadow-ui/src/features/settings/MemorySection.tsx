import { useEffect, useState } from "react";
import type { Json } from "@/lib/api/client";
import { clearMemory, deleteMemory, editMemory, getRecentChats, listMemory } from "@/lib/api";
import { PencilIcon, PinIcon, TrashIcon } from "@/components/icons";
import { GroupTitle, Note, Row, SmallButton, Toggle } from "./controls";
import { confirmed } from "@/lib/confirm";

const SOURCE: Record<string, string> = { asked: "you asked", auto: "noticed", user: "saved" };

const ICON_BUTTON =
  "shrink-0 rounded-xs p-1 text-ink-muted transition-[opacity,color] duration-150 hover:text-ink focus-visible:opacity-100";

function MemoryRow({
  memory,
  coreFull,
  onChange,
  onRemove,
}: {
  memory: Json;
  coreFull: boolean;
  onChange: (patch: { text?: string; core?: boolean }) => Promise<boolean>;
  onRemove: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(memory.text);

  async function saveText() {
    if (text.trim() === memory.text) return setEditing(false);
    if (await onChange({ text })) setEditing(false);
  }

  return (
    <li className="group flex items-start gap-2 rounded-lg border border-line bg-panel px-3 py-2">
      <div className="min-w-0 flex-1">
        {editing ? (
          <input
            autoFocus
            value={text}
            maxLength={300}
            onChange={(e) => setText(e.target.value)}
            onBlur={saveText}
            onKeyDown={(e) => {
              if (e.key === "Enter") saveText();
              if (e.key === "Escape") {
                setText(memory.text);
                setEditing(false);
              }
            }}
            className="w-full rounded-md border border-signal bg-panel-alt px-2 py-1 text-sm text-ink focus:outline-none"
          />
        ) : (
          <div className="text-sm text-ink">{memory.text}</div>
        )}
        <div className="mt-0.5 text-[11px] text-ink-muted">{SOURCE[memory.source] ?? memory.source}</div>
      </div>
      <button
        type="button"
        onClick={() => onChange({ core: !memory.core })}
        disabled={!memory.core && coreFull}
        title={memory.core ? "Remembered always. Click to remember only when it comes up" : coreFull ? "Core is full. Unpin one first" : "Remember always"}
        aria-label={memory.core ? "Unpin from core" : "Pin to core"}
        aria-pressed={!!memory.core}
        className={`${ICON_BUTTON} ${memory.core ? "text-signal" : "opacity-0 group-hover:opacity-100"} disabled:cursor-not-allowed disabled:opacity-30`}
      >
        <PinIcon width={13} height={13} />
      </button>
      <button
        type="button"
        onClick={() => setEditing(true)}
        aria-label="Edit this"
        className={`${ICON_BUTTON} opacity-0 group-hover:opacity-100`}
      >
        <PencilIcon width={13} height={13} />
      </button>
      <button
        type="button"
        onClick={onRemove}
        aria-label="Forget this"
        className={`${ICON_BUTTON} opacity-0 hover:text-danger group-hover:opacity-100`}
      >
        <TrashIcon width={13} height={13} />
      </button>
    </li>
  );
}

/* Earlier chats: what a new chat is told about the last ones, and whether the rest can be searched. Shown so
   nothing about it is hidden, but not editable - only off, which deletes it. */
function RecentChats({ on, save }: { on: boolean; save: (patch: Record<string, unknown>) => Promise<void> }) {
  const [chats, setChats] = useState<Json[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!on) return;
    getRecentChats()
      .then((r) => setChats(r.chats))
      .catch((e: Error) => setError(e.message));
  }, [on]);

  return (
    <>
      <Row
        label="Remember earlier chats"
        description="A new chat knows what you were just doing, and Shadow can find what you said in any earlier chat. It all stays on this computer. Turning this off deletes the summaries and the search, not your chats."
      >
        <Toggle
          checked={on}
          onChange={(v) => {
            if (!v) setChats(null);
            save({ recent_chats: v });
          }}
        />
      </Row>
      {on && error && <div className="py-2 text-xs text-danger">{error}</div>}
      {on && chats && chats.length > 0 && (
        <ul className="space-y-1 pb-3">
          {chats.map((c) => (
            <li key={c.chat} className="rounded-lg border border-line bg-panel-alt px-3 py-2">
              <div className="truncate text-[12px] font-medium text-ink">{c.title}</div>
              <div className="mt-0.5 text-[12.5px] leading-normal text-ink-muted">{c.summary}</div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/* Long-term memory. Core facts are in every prompt; the rest is looked up
   only when a message asks about the user or the past. */
export default function MemorySection({ data, save }: { data: Json; save: (patch: Record<string, unknown>) => Promise<void> }) {
  const [memories, setMemories] = useState<Json[] | null>(null);
  const [maxCore, setMaxCore] = useState(12);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listMemory()
      .then((r) => {
        setMemories(r.memories);
        if (r.max_core) setMaxCore(r.max_core);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  async function change(id: string, patch: { text?: string; core?: boolean }) {
    setError(null);
    try {
      const { memory } = await editMemory(id, patch);
      setMemories((prev) => (prev ?? []).map((m) => (m.id === id ? memory : m)));
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    }
  }

  async function removeOne(id: string) {
    try {
      await deleteMemory(id);
      setMemories((prev) => (prev ?? []).filter((m) => m.id !== id));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function removeAll() {
    if (!(await confirmed("Forget everything this assistant has remembered? This can't be undone."))) return;
    try {
      await clearMemory();
      setMemories([]);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const core = (memories ?? []).filter((m) => m.core);
  const rest = (memories ?? []).filter((m) => !m.core);
  const coreFull = core.length >= maxCore;
  const rows = (list: Json[]) => (
    <ul className="space-y-1">
      {list.map((m) => (
        <MemoryRow
          key={m.id}
          memory={m}
          coreFull={coreFull}
          onChange={(patch) => change(m.id, patch)}
          onRemove={() => removeOne(m.id)}
        />
      ))}
    </ul>
  );

  return (
    <div>
      <div className="divide-y divide-line">
        <Row
          label="Remember things automatically"
          description="Let the assistant notice and save durable facts about you on its own. When off, it only remembers when you say 'remember…'."
        >
          <Toggle checked={!!data.profile.auto_memory} onChange={(v) => save({ auto_memory: v })} />
        </Row>
        <RecentChats on={data.profile.recent_chats !== false} save={save} />
      </div>

      {error && <div className="mt-3 text-xs text-danger">{error}</div>}
      {memories === null && !error && <div className="shimmer mt-4 text-sm">Loading</div>}

      {memories && memories.length === 0 && (
        <div className="mt-4">
          <Note>Nothing remembered yet. Tell the assistant "remember that…" or turn on automatic memory above.</Note>
        </div>
      )}

      {memories && memories.length > 0 && (
        <>
          <div className="mt-4 flex items-center justify-between">
            <GroupTitle>
              Always remembered ({core.length} of {maxCore})
            </GroupTitle>
            <SmallButton danger onClick={removeAll}>
              Forget all
            </SmallButton>
          </div>
          <Note>Core facts, like your name and how you like replies, are in every chat. Pin a fact to add it.</Note>
          {core.length > 0 && <div className="mt-2">{rows(core)}</div>}

          {rest.length > 0 && (
            <>
              <div className="mt-5">
                <GroupTitle>Remembered when it comes up ({rest.length})</GroupTitle>
              </div>
              <Note>Looked up only when you ask about yourself or something from before.</Note>
              <div className="mt-2">{rows(rest)}</div>
            </>
          )}
        </>
      )}
    </div>
  );
}
