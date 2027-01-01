import { useEffect, useState } from "react";
import type { Json } from "@/lib/api/client";
import { getConnectors, removeMailAccount, saveMailAccount, testMailAccount } from "@/lib/api";
import { MailIcon } from "@/components/icons";
import { GroupTitle, Note, Pill, Row, SavedInput, SmallButton } from "./controls";
import CalendarConnector from "./CalendarConnector";
import { confirmed } from "@/lib/confirm";

const FIELD =
  "mt-0.5 w-full rounded-md border border-line bg-panel-alt px-2.5 py-1.5 text-[13px] text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none";

const EMPTY = { provider: "gmail", address: "", password: "", imap_host: "", smtp_host: "" };

/* One mail account for the app. Reading, drafting and sending happen on the
   user's own mail server; the password is stored by the brain and never read
   back. */
export default function ConnectorsSection({
  offline,
  notesFolder,
  saveSettings,
}: {
  offline: boolean;
  notesFolder: string;
  saveSettings: (patch: Record<string, unknown>) => Promise<unknown>;
}) {
  const [state, setState] = useState<Json>(null);
  const [form, setForm] = useState(EMPTY);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<Json>(null);

  useEffect(() => {
    getConnectors()
      .then(setState)
      .catch((e: Error) => setError(e.message));
  }, []);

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

  if (!state) {
    return error ? <div className="text-xs text-danger">{error}</div> : <div className="shimmer text-sm">Loading</div>;
  }

  const presets: Json[] = state.mail_presets ?? [];
  const preset = presets.find((p) => p.id === form.provider) ?? presets[0];
  const account = state.mail;
  const ready = form.address.trim() && form.password.trim() && (form.provider !== "other" || (form.imap_host && form.smtp_host));

  const save = () =>
    run("save", async () => {
      const r = await saveMailAccount(form);
      setState({ ...state, mail: r.mail, mail_problem: null });
      setStatus(r.status);
      setAdding(false);
      setForm(EMPTY);
    });

  return (
    <div>
      <GroupTitle>Mail</GroupTitle>
      <Note>
        Shadow reads, drafts and sends mail on your own account, talking straight to your mail server with an app
        password. Your mail goes from there to the model on this computer and nowhere else. Sending and drafting ask
        you every time, and with a model that sends the conversation out, mail is off.
      </Note>

      {state.mail_problem && <div className="mt-2 text-xs text-danger">{state.mail_problem}</div>}

      {account && (
        <div className="mt-2 divide-y divide-line">
          <Row
            label={account.address}
            description={`${account.provider_label} · ${account.imap_host} · password ${account.password_hint}${
              status ? ` · ${status.messages ?? "?"} in inbox, ${status.unread ?? "?"} unread` : ""
            }`}
          >
            <div className="flex items-center gap-2">
              <Pill tone="live">connected</Pill>
              <SmallButton
                disabled={offline || busy === "test"}
                onClick={() => run("test", async () => setStatus((await testMailAccount()).status))}
              >
                {busy === "test" ? "Testing" : "Test"}
              </SmallButton>
              <SmallButton
                danger
                onClick={() =>
                  run("remove", async () => {
                    if (!(await confirmed(`Remove ${account.address}? Shadow forgets the password.`))) return;
                    await removeMailAccount();
                    setState({ ...state, mail: null });
                    setStatus(null);
                  })
                }
              >
                Remove
              </SmallButton>
            </div>
          </Row>
        </div>
      )}

      {error && <div className="mt-2 text-xs text-danger">{error}</div>}

      {!account && !adding && (
        <div className="mt-3">
          <SmallButton disabled={offline} onClick={() => setAdding(true)}>
            <span className="flex items-center gap-1.5">
              <MailIcon width={14} height={14} />
              Add a mail account
            </span>
          </SmallButton>
          {offline && <div className="mt-1.5 text-[11px] text-ink-muted">Turn offline mode off to add one.</div>}
        </div>
      )}

      {adding && (
        <div className="animate-rise mt-3 rounded-lg border border-line bg-panel p-3">
          <div className="flex flex-wrap gap-1.5">
            {presets.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setForm({ ...form, provider: p.id })}
                className={`rounded-pill border px-3 py-1 text-[12.5px] transition-[background-color,border-color,color,scale] duration-150 ease-smooth enabled:active:scale-[0.96] ${
                  form.provider === p.id
                    ? "border-signal bg-signal/10 text-ink"
                    : "border-line text-ink-muted hover:border-ink/20 hover:text-ink"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          {preset?.help && (
            <div className="mt-2 text-[11.5px] leading-relaxed text-ink-muted">
              {String(preset.help)
                .split(/(https:\/\/\S+)/)
                .map((part: string, i: number) =>
                  part.startsWith("https://") ? (
                    <a key={i} href={part} target="_blank" rel="noreferrer" className="text-signal underline-offset-2 hover:underline">
                      {part.replace("https://", "")}
                    </a>
                  ) : (
                    part
                  ),
                )}
            </div>
          )}

          <div className="mt-3 space-y-2">
            <label className="block">
              <span className="text-[11px] text-ink-muted">Email address</span>
              <input
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
                placeholder="you@gmail.com"
                autoComplete="email"
                className={FIELD}
              />
            </label>
            <label className="block">
              <span className="text-[11px] text-ink-muted">App password (not your normal password)</span>
              <input
                type="password"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                placeholder="xxxx xxxx xxxx xxxx"
                autoComplete="off"
                className={`${FIELD} font-mono`}
              />
            </label>
            {form.provider === "other" &&
              (["imap_host", "smtp_host"] as const).map((field) => (
                <label key={field} className="block">
                  <span className="text-[11px] text-ink-muted">
                    {field === "imap_host" ? "IMAP server (port 993)" : "SMTP server (port 465)"}
                  </span>
                  <input
                    value={form[field]}
                    onChange={(e) => setForm({ ...form, [field]: e.target.value })}
                    placeholder={field === "imap_host" ? "imap.example.com" : "smtp.example.com"}
                    className={`${FIELD} font-mono`}
                  />
                </label>
              ))}
          </div>

          <div className="mt-3 flex items-center justify-between gap-2">
            <span className="text-[11px] text-ink-muted">Shadow signs in before saving anything.</span>
            <div className="flex gap-2">
              <SmallButton onClick={() => setAdding(false)}>Cancel</SmallButton>
              <SmallButton onClick={save} disabled={!ready || busy === "save"}>
                {busy === "save" ? "Signing in" : "Add"}
              </SmallButton>
            </div>
          </div>
        </div>
      )}

      <CalendarConnector
        initial={state.calendars ?? []}
        problem={state.calendar_problem}
        help={state.calendar_help ?? {}}
        max={state.max_calendars ?? 5}
        calendarApp={state.calendar_app}
        offline={offline}
      />

      <GroupTitle>Notes</GroupTitle>
      <Note>
        Shadow finds, reads and writes your notes as markdown files you can open in any editor. They stay on this
        computer, and with a model that sends the conversation out, notes are off.
      </Note>
      <Row
        label="Notes folder"
        description={
          notesFolder
            ? "Shadow uses the notes in this folder. They're yours: deleting the assistant leaves them where they are."
            : "Empty: the assistant keeps its own notes, deleted with it. Paste the full path of a folder of markdown notes, like an Obsidian vault, to use those instead."
        }
        stacked
      >
        <SavedInput value={notesFolder} onSave={(notes_folder) => saveSettings({ notes_folder })} placeholder="/Users/you/Documents/Vault" mono />
      </Row>
    </div>
  );
}
