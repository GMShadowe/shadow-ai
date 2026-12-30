import { flushSync } from "react-dom";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { listAssistants, listRoutines, saveRoutine, type Routine } from "@/lib/api";
import { loadPref, PREF, savePref } from "@/lib/prefs";
import { CloseIcon, HistoryIcon, MicIcon, NewspaperIcon, PeopleIcon, PersonalityIcon, PinIcon, PlugIcon, SparkIcon, type IconProps } from "@/components/icons";
import AnywhereSection from "@/features/settings/AnywhereSection";
import ConnectorsSection from "@/features/settings/ConnectorsSection";
import PeopleSection from "@/features/settings/PeopleSection";
import RoutinesSection from "@/features/settings/RoutinesSection";
import { Note, Row, SavedInput, SmallButton, Toggle, useDone } from "@/features/settings/controls";
import type { AssistantProfile } from "./AssistantWizard";

/* The last screen of the thorough setup: what Shadow can do, as cards. Each
   one turns over into the real setting, saved as it is changed, so leaving
   at any moment loses nothing. */

type Save = (patch: Partial<AssistantProfile>) => Promise<boolean>;

interface Card {
  id: string;
  title: string;
  says: string;
  icon: (props: IconProps) => ReactNode;
  size?: string;
  accent?: boolean;
  /** What it is set to now, shown on the front in place of `says`. */
  now?: string;
  setting: ReactNode;
}

function Paper() {
  const [routine, setRoutine] = useState<Routine | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const [{ routines }, { active }] = await Promise.all([listRoutines(), listAssistants()]);
    setRoutine(
      routines.find((r) => r.newspaper) ?? {
        name: "The Daily 4B", message: "", newspaper: true, time: "07:00", days: [0, 1, 2, 3, 4, 5, 6], aid: active, enabled: false,
      }
    );
  };
  useEffect(() => {
    load().catch((e: Error) => setError(e.message));
  }, []);

  async function change(patch: Partial<Routine>) {
    const next = { ...routine!, ...patch };
    setRoutine(next);
    setError(null);
    if (!next.enabled && !next.id) return;
    try {
      await saveRoutine(next);
      await load();
    } catch (e) {
      setError((e as Error).message);
      setRoutine(routine);
    }
  }

  return (
    <div>
      <Note>
        A newspaper Shadow makes for you. It gathers stories from news sites, and the model on this computer picks and
        edits them. Shadow has to be running and the computer awake; if it was asleep, the paper comes up to 3 hours late.
      </Note>
      {routine && (
        <div className="mt-2 divide-y divide-line">
          <Row label="Make it every day" description="You can also ask for one any time with !newspaper in a chat.">
            <Toggle label="Make it every day" checked={routine.enabled} onChange={(enabled) => change({ enabled })} />
          </Row>
          <Row label="Ready to read from">
            <input
              type="time"
              aria-label="Time"
              value={routine.time}
              onChange={(e) => e.target.value && change({ time: e.target.value })}
              className="rounded-md border border-line bg-panel-alt px-2.5 py-1.5 text-sm text-ink focus:border-signal focus:outline-none"
            />
          </Row>
        </div>
      )}
      {error && <div className="mt-2 text-xs text-danger">{error}</div>}
    </div>
  );
}

function About({ value, save }: { value: string; save: Save }) {
  const [text, setText] = useState(value);
  const [saved, flashSaved] = useDone();
  return (
    <div className="space-y-3">
      <textarea
        aria-label="About you"
        value={text}
        maxLength={1000}
        rows={6}
        placeholder="I'm in my second year of college. Explain maths with examples."
        onChange={(e) => setText(e.target.value)}
        className="w-full resize-none rounded-md border border-line bg-panel-alt px-3 py-2 text-sm leading-relaxed text-ink placeholder:text-ink-muted focus:border-signal focus:outline-none"
      />
      <SmallButton disabled={text === value} done={saved} onClick={async () => (await save({ custom_instructions: text })) && flashSaved()}>
        Save
      </SmallButton>
    </div>
  );
}

/* A small front page: today's date over columns of set type. */
function FrontPage() {
  return (
    <span aria-hidden="true" className="mt-4 block text-bubble-ink/70">
      <span className="block border-y border-current py-1 text-[11px]">
        {new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
      </span>
      <span className="mt-2.5 grid grid-cols-3 gap-3">
        {[6, 5, 6].map((lines, c) => (
          <span key={c} className="grid content-start gap-1.5">
            {Array.from({ length: lines }, (_, i) => (
              <span key={i} className="h-px bg-current" style={{ width: i === lines - 1 ? "60%" : "100%" }} />
            ))}
          </span>
        ))}
      </span>
    </span>
  );
}

function Front({ card, number }: { card: Card; number: number }) {
  const Icon = card.icon;
  const quiet = card.accent ? "text-bubble-ink/75" : "text-ink-muted";
  return (
    <span className={`flex h-full w-full flex-col rounded-2xl border p-4 text-left ${card.accent ? "border-signal bg-signal text-bubble-ink" : "border-line bg-panel text-ink"}`}>
      <span className="flex items-start justify-between">
        <span className={`font-mono text-[12px] ${quiet}`}>{number}</span>
        <Icon className={`${card.accent ? "size-9" : "size-5"} ${quiet}`} />
      </span>
      {card.accent && <FrontPage />}
      <span className={`mt-auto font-serif leading-[1.1] tracking-[-0.02em] ${card.accent ? "text-[2.75rem]" : "text-[1.75rem]"}`}>{card.title}</span>
      <span className={`mt-1.5 line-clamp-2 leading-snug ${card.accent ? "text-[15px]" : "text-[13px]"} ${card.now ? "text-ink" : quiet}`}>{card.now || card.says}</span>
    </span>
  );
}

const TURN = { duration: 560, easing: "cubic-bezier(0.23, 1, 0.32, 1)", fill: "both" } as const;

/** One card turned over, covering the grid. `from` is the card it grew out of. */
function Turned({ card, number, from, onClosed }: { card: Card; number: number; from: HTMLElement; onClosed: () => void }) {
  const flip = useRef<HTMLDivElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const turning = useRef<Animation | null>(null);
  const closing = useRef(false);
  const [landed, setLanded] = useState(false);

  function turn(back: boolean) {
    const px = (n: number) => `${n}px`;
    const grid = from.parentElement!;
    const small = { left: px(from.offsetLeft), top: px(from.offsetTop), width: px(from.offsetWidth), height: px(from.offsetHeight), transform: "perspective(1600px) rotateY(0deg)" };
    const full = { left: "0px", top: "0px", width: px(grid.offsetWidth), height: px(grid.offsetHeight), transform: "perspective(1600px) rotateY(180deg)" };
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    return flip.current!.animate(back ? [full, small] : [small, full], { ...TURN, duration: still ? 0 : TURN.duration });
  }

  useLayoutEffect(() => {
    const animation = turn(false);
    turning.current = animation;
    animation.onfinish = () => {
      // Its last frame is let go, so the panel follows the grid if the window changes size.
      animation.cancel();
      setLanded(true);
      close.current?.focus();
    };
    return () => animation.cancel();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function leave() {
    if (closing.current) return;
    closing.current = true;
    if (landed) {
      setLanded(false);
      turning.current = turn(true);
    } else turning.current!.reverse();
    turning.current!.onfinish = onClosed;
  }

  // On the window: saving disables the button that had focus, and a key pressed then reaches nothing in here.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && leave();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <div
      ref={flip}
      className="flip"
      data-landed={landed || undefined}
      style={{ inset: 0 }}
      role="dialog"
      aria-label={card.title}
    >
      <div className="flip-front" aria-hidden="true">
        <Front card={card} number={number} />
      </div>
      <div className="flip-back flex flex-col overflow-hidden rounded-2xl border border-line bg-bg text-left">
        <div className="flex items-center gap-4 border-b border-line px-6 py-4">
          <span className="font-mono text-[12px] text-ink-muted">{number}</span>
          <h2 className="flex-1 font-serif text-[1.75rem] leading-none tracking-[-0.02em] text-ink">{card.title}</h2>
          <button ref={close} type="button" onClick={leave} aria-label="Turn the card back" className="press rounded-md p-2 text-ink-muted hover:bg-panel hover:text-ink">
            <CloseIcon width={16} height={16} />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-6 py-5">{card.setting}</div>
      </div>
    </div>
  );
}

export default function Extras({ profile, mac, save, onOpen }: { profile: AssistantProfile; mac: boolean; save: Save; onOpen: () => void }) {
  const [open, setOpen] = useState<{ id: string; from: HTMLElement } | null>(null);
  const [speak, setSpeak] = useState(() => loadPref(PREF.speak) !== "off");

  const cards: Card[] = [
    {
      id: "paper", title: "The Daily 4B", says: "Your own newspaper, made on this computer every morning.", icon: NewspaperIcon,
      size: "col-span-2 row-span-2", accent: true, setting: <Paper />,
    },
    {
      id: "connectors", title: "Mail, calendar and notes", says: "Ask what's on tomorrow, or have it draft a reply.", icon: PlugIcon, size: "col-span-2",
      setting: <ConnectorsSection offline={false} notesFolder={String(profile.notes_folder ?? "")} saveSettings={save} />,
    },
    {
      id: "location", title: "Your city", says: "For the weather and local news.", icon: PinIcon, now: profile.location,
      setting: (
        <Row label="City" description="Sent to a weather service about once an hour, and to Google News for local stories. Leave it empty to send nothing." stacked>
          <SavedInput value={profile.location} onSave={(location) => save({ location: location.trim() })} placeholder="Ahmedabad" />
        </Row>
      ),
    },
    { id: "people", title: "People", says: "Who you mean when you say a name.", icon: PeopleIcon, setting: <PeopleSection /> },
    { id: "about", title: "About you", says: "What it should always know.", icon: PersonalityIcon, now: profile.custom_instructions, setting: <About value={profile.custom_instructions} save={save} /> },
    { id: "routines", title: "Routines", says: "Things it does at a set time.", icon: HistoryIcon, size: mac ? "" : "col-span-2", setting: <RoutinesSection /> },
    {
      id: "voice", title: "Voice", says: "Talk to it. It answers out loud.", icon: MicIcon, now: speak ? "" : "Talk to it. It answers in text.",
      setting: (
        <div>
          <Note>Press the microphone in a chat and talk. Your voice is turned into text on this computer and never sent anywhere.</Note>
          <Row label="Read answers out loud" description="In the voice screen. You can mute it there too.">
            <Toggle
              label="Read answers out loud"
              checked={speak}
              onChange={(on) => {
                savePref(PREF.speak, on ? "on" : "off");
                setSpeak(on);
              }}
            />
          </Row>
        </div>
      ),
    },
    ...(mac ? [{ id: "anywhere", title: "Any app", says: "Select text anywhere and ask about it.", icon: SparkIcon, setting: <AnywhereSection /> }] : []),
  ];
  const index = cards.findIndex((c) => c.id === open?.id);

  return (
    <div className="relative mx-auto grid w-full max-w-5xl auto-rows-[minmax(9.5rem,1fr)] grid-cols-2 gap-3 md:grid-cols-4">
      {cards.map((card, i) => (
        <button
          key={card.id}
          type="button"
          inert={!!open}
          onClick={(e) => {
            setOpen({ id: card.id, from: e.currentTarget });
            onOpen();
          }}
          className={`press rounded-2xl hover:-translate-y-0.5 ${card.size ?? ""} ${open?.id === card.id ? "invisible" : open ? "opacity-30" : ""}`}
        >
          <Front card={card} number={i + 1} />
        </button>
      ))}
      {open && (
        <Turned
          key={open.id}
          card={cards[index]}
          number={index + 1}
          from={open.from}
          onClosed={() => {
            flushSync(() => setOpen(null));
            open.from.focus();
          }}
        />
      )}
    </div>
  );
}
