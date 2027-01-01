import { useEffect, useImperativeHandle, useRef, useState, type ReactNode, type Ref } from "react";
import { ArrowUpIcon, CloseIcon, DeepSearchIcon, FileIcon, FolderIcon, PlanIcon, StudyIcon, GlobeIcon, GlobeOffIcon, ImageIcon, MicIcon, SkillsIcon, StopIcon, VideoIcon } from "@/components/icons";
import IconButton from "@/components/ui/IconButton";
import Tooltip from "@/components/ui/Tooltip";
import { takeBackFile, uploadPicked, uploadVideo } from "@/lib/api";
import { fromDrop, fromFolderInput, type Picked } from "@/lib/files";
import { clock } from "@/lib/format";
import { fileToImage } from "@/lib/images";
import { isVideoFile } from "@/lib/videos";
import type { ImageAttachment, Skill, VideoAttachment } from "@/types";
import PlusMenu from "./PlusMenu";
import SkillMenu from "./SkillMenu";
import SkillReview from "./SkillReview";

const MAX_IMAGES = 4;
const MAX_VIDEOS = 2;
const MAX_FILES = 5;
const MAX_IN_FOLDER = 500;
const MAX_FILE_BYTES = 200 * 1024 * 1024;

/* A video in the composer: uploading (progress 0-1) until the brain names its file. */
interface PendingVideo {
  id: string;
  name: string;
  progress: number;
  file?: string;
  seconds?: number;
}

/* A file or folder being copied into the workspace, until the brain says where. */
interface PendingFile {
  id: string;
  name: string;
  folder: boolean;
  count: number;
  progress: number;
  path?: string;
}
const MAX_HEIGHT = 216; // nine lines, then it scrolls

/* A skill is invoked by typing "/name" as the first thing in the message.
   The menu is open while that first word is still being typed. */
const SLASH = /^\/([a-z0-9_-]*)$/i;
const TYPED_SKILL = /^\/([a-z0-9_-]+)(\s+|$)/i;

function matchSkills(skills: Skill[], query: string) {
  const q = query.toLowerCase();
  if (!q) return skills;
  return skills.filter((s) => s.name.toLowerCase().includes(q) || (s.description ?? "").toLowerCase().includes(q));
}

export interface ComposerHandle {
  focus: () => void;
  /** Put text in the box (a starter), cursor at the end. */
  insert: (text: string) => void;
  /** Attach a skill to the next message, as picking it from the menu does. */
  pickSkill: (skill: Skill) => void;
}

interface ComposerProps {
  ref?: Ref<ComposerHandle>;
  onSend: (text: string, images: ImageAttachment[], skill: string | null, first: { plan: boolean; study: boolean }, videos: VideoAttachment[], files: string[]) => void;
  onStop: () => void;
  onTyping?: () => void;
  onValueChange?: (hasText: boolean) => void;
  streaming: boolean;
  disabled: boolean;
  /** Why the composer is disabled, shown as its placeholder. */
  disabledHint?: string;
  canAttach: boolean;
  /** Off in anonymous chats: the brain would keep the file after the chat is gone. */
  canAttachVideo: boolean;
  skills?: Skill[];
  offline: boolean;
  onToggleOffline: () => void;
  onOpenVoice: () => void;
  /** The model and effort picker, on the right of the controls row. */
  picker?: ReactNode;
  /** Who answers; named in the empty box. */
  assistantName?: string;
  /** Deep search was switched on: the app raises effort so there are steps to read several pages. */
  onDeepSearch?: () => void;
  /** Your recent messages, newest first: ↑ and ↓ in the box step through them. */
  history?: string[];
}

/* The prompt bar: one rounded field (20px radius) with the text on top and
   a row of controls under it - attach, web tools and skills on the left;
   the model, the microphone and the round send button on the right. The
   send button turns into stop while a reply streams, and its icon
   cross-fades between the two jobs. */
export default function Composer({
  ref,
  onSend,
  onStop,
  onTyping,
  onValueChange,
  streaming,
  disabled,
  disabledHint = "Waiting for Shadow…",
  canAttach,
  canAttachVideo,
  skills = [],
  offline,
  onToggleOffline,
  onOpenVoice,
  picker,
  assistantName = "Shadow",
  onDeepSearch,
  history = [],
}: ComposerProps) {
  const [value, setValue] = useState("");
  const [images, setImages] = useState<ImageAttachment[]>([]);
  const [videos, setVideos] = useState<PendingVideo[]>([]);
  const [docs, setDocs] = useState<PendingFile[]>([]);
  const uploads = useRef(new Map<string, AbortController>());
  const [notice, setNotice] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  // The skill picked for the next message; cleared on send.
  const [skill, setSkill] = useState<Skill | null>(null);
  // A message waiting on the review of an added skill nobody has read yet.
  const [review, setReview] = useState<{ name: string; text: string } | null>(null);
  const [menuIndex, setMenuIndex] = useState(0);
  const [menuClosed, setMenuClosed] = useState(false);
  // Deep search: the next message goes out as a thorough, cited web search.
  const [deep, setDeep] = useState(false);
  // Plan mode: the next message gets a plan to approve before anything is built.
  const [planFirst, setPlanFirst] = useState(false);
  // Study first: a researcher looks the topic up and hands Shadow its notes.
  const [study, setStudy] = useState(false);
  // Which earlier message ↑ has brought back (0 = the last one), or -1.
  const [recall, setRecall] = useState(-1);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const folderRef = useRef<HTMLInputElement>(null);

  function change(next: string) {
    setValue(next);
    onValueChange?.(next.trim().length > 0);
  }

  useImperativeHandle(ref, () => ({
    focus: () => textRef.current?.focus(),
    insert: (text: string) => {
      change(text);
      requestAnimationFrame(() => {
        const el = textRef.current;
        if (!el) return;
        el.focus();
        el.setSelectionRange(text.length, text.length);
      });
    },
    pickSkill: (picked: Skill) => {
      setSkill(picked);
      textRef.current?.focus();
    },
  }));

  useEffect(() => {
    textRef.current?.focus();
  }, []);

  useEffect(() => {
    const el = textRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, MAX_HEIGHT) + "px";
  }, [value]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), 4000);
    return () => clearTimeout(timer);
  }, [notice]);

  function addVideos(files: File[]) {
    if (!canAttachVideo) {
      setNotice("Videos can't be sent in an anonymous chat.");
      return;
    }
    const room = MAX_VIDEOS - videos.length;
    if (room <= 0) {
      setNotice(`You can attach up to ${MAX_VIDEOS} videos.`);
      return;
    }
    if (files.length > room) setNotice(`Only the first ${room} video(s) fit.`);
    for (const file of files.slice(0, room)) {
      const id = crypto.randomUUID();
      const abort = new AbortController();
      uploads.current.set(id, abort);
      setVideos((prev) => [...prev, { id, name: file.name, progress: 0 }]);
      const patch = (change: Partial<PendingVideo>) => setVideos((prev) => prev.map((v) => (v.id === id ? { ...v, ...change } : v)));
      uploadVideo(file, (progress) => patch({ progress }), abort.signal)
        .then((done) => patch({ progress: 1, file: done.file, seconds: done.seconds }))
        .catch((e: Error) => {
          setVideos((prev) => prev.filter((v) => v.id !== id));
          if (e.name !== "AbortError") setNotice(e.message);
        })
        .finally(() => uploads.current.delete(id));
    }
  }

  function attach(picked: Picked[]) {
    if (!picked.length) return;
    // Anonymous chats keep nothing, and a copy in the workspace would stay.
    if (!canAttachVideo) return setNotice("Files can't be sent in an anonymous chat.");
    const fits = picked.filter((p) => p.files.length > 0 && p.files.length <= MAX_IN_FOLDER && p.files.every((f) => f.file.size <= MAX_FILE_BYTES));
    const room = MAX_FILES - docs.length;
    if (fits.length < picked.length) {
      const left = picked.find((p) => !fits.includes(p))!;
      setNotice(
        !left.files.length
          ? `${left.name} is empty.`
          : left.files.length > MAX_IN_FOLDER
            ? `${left.name} has over ${MAX_IN_FOLDER} files. Attach a smaller folder.`
            : `${left.name} is too large: each file can be up to 200 MB.`,
      );
    } else if (fits.length > room) setNotice(`You can attach up to ${MAX_FILES} files or folders.`);
    for (const item of fits.slice(0, Math.max(0, room))) {
      const id = crypto.randomUUID();
      const abort = new AbortController();
      uploads.current.set(id, abort);
      setDocs((prev) => [...prev, { id, name: item.name, folder: item.folder, count: item.files.length, progress: 0 }]);
      const patch = (change: Partial<PendingFile>) => setDocs((prev) => prev.map((d) => (d.id === id ? { ...d, ...change } : d)));
      uploadPicked(item, (progress) => patch({ progress }), abort.signal)
        .then((path) => patch({ progress: 1, path }))
        .catch((e: Error) => {
          setDocs((prev) => prev.filter((d) => d.id !== id));
          if (e.name !== "AbortError") setNotice(e.message);
        })
        .finally(() => uploads.current.delete(id));
    }
    textRef.current?.focus();
  }

  const asPicked = (file: File): Picked => ({ name: file.name, folder: false, files: [{ path: file.name, file }] });

  function removeDoc(doc: PendingFile) {
    uploads.current.get(doc.id)?.abort();
    setDocs((prev) => prev.filter((d) => d.id !== doc.id));
    if (doc.path) takeBackFile(doc.path).catch((e: Error) => console.warn("[files]", e.message));
  }

  function removeVideo(id: string) {
    uploads.current.get(id)?.abort();
    setVideos((prev) => prev.filter((v) => v.id !== id));
  }

  async function addFiles(list: FileList | File[]) {
    const all = [...list];
    const clips = all.filter(isVideoFile);
    if (clips.length) addVideos(clips);
    const files = all.filter((f) => f.type.startsWith("image/"));
    attach(all.filter((f) => !clips.includes(f) && !files.includes(f)).map(asPicked));
    if (files.length === 0) return;
    if (!canAttach) {
      setNotice("This model can't see images. Pick a different one in the model menu.");
      return;
    }
    const room = MAX_IMAGES - images.length;
    if (room <= 0) {
      setNotice(`You can attach up to ${MAX_IMAGES} images.`);
      return;
    }
    try {
      const added = await Promise.all(files.slice(0, room).map(fileToImage));
      setImages((prev) => [...prev, ...added].slice(0, MAX_IMAGES));
      if (files.length > room) setNotice(`Only the first ${room} image(s) fit.`);
    } catch (e) {
      setNotice((e as Error).message);
    }
  }

  const slash = SLASH.exec(value);
  const query = slash ? slash[1] : "";
  const matches = slash ? matchSkills(skills, query) : [];
  const menuOpen = !!slash && !menuClosed && !disabled;
  const index = Math.min(menuIndex, Math.max(0, matches.length - 1));

  function pickSkill(picked: Skill) {
    setSkill(picked);
    change("");
    setMenuIndex(0);
    textRef.current?.focus();
  }

  const uploading = videos.some((v) => !v.file) || docs.some((d) => !d.path);
  const hasContent = value.trim().length > 0 || images.length > 0 || videos.length > 0 || docs.length > 0 || skill !== null;
  const canSend = !disabled && !streaming && hasContent && !uploading;

  function submit() {
    if (!canSend) return;
    // "/summarize notes.md" typed straight through counts as picking it.
    let text = value.trim();
    let chosen = skill;
    const typed = TYPED_SKILL.exec(text);
    if (typed) {
      const found = skills.find((s) => s.name.toLowerCase() === typed[1].toLowerCase());
      if (found) {
        chosen = found;
        text = text.slice(typed[0].length).trim();
      }
    }
    if (!text && images.length === 0 && videos.length === 0 && docs.length === 0) {
      if (!chosen) return;
      text = `/${chosen.name}`;
    }
    // Worded so the router sends it to research, and the model reads widely.
    if (deep) text = `Search the web thoroughly for this, read several sources and cite each one: ${text}`;
    if (chosen && chosen.trusted === false) {
      setReview({ name: chosen.name, text });
      return;
    }
    finishSend(text, chosen?.name ?? null);
  }

  function finishSend(text: string, name: string | null) {
    const attached = videos.flatMap((v) => (v.file ? [{ file: v.file, name: v.name }] : []));
    onSend(text, images, name, { plan: planFirst, study }, attached, docs.flatMap((d) => (d.path ? [d.path] : [])));
    change("");
    setImages([]);
    setVideos([]);
    setDocs([]);
    setSkill(null);
    setDeep(false);
    setPlanFirst(false);
    setStudy(false);
    setRecall(-1);
  }

  // The main button's job right now.
  const job: "stop" | "send" = streaming ? "stop" : "send";
  const jobLabel = job === "stop" ? "Stop the reply" : "Send";

  return (
    <div className="px-4 pb-2">
      <div className="mx-auto max-w-[48rem]">
        <div
          onDragOver={(e) => {
            if ([...e.dataTransfer.types].includes("Files")) {
              e.preventDefault();
              setDragging(true);
            }
          }}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            fromDrop(e.dataTransfer, MAX_IN_FOLDER)
              .then(({ files, folders }) => {
                if (files.length) addFiles(files);
                attach(folders);
              })
              .catch((err: Error) => setNotice(`Couldn't read what you dropped: ${err.message}`));
          }}
          className={`composer-shell relative rounded-2xl bg-composer p-2 ${disabled ? "opacity-60" : ""}`}
        >
          {review && (
            <SkillReview
              name={review.name}
              onCancel={() => setReview(null)}
              onApproved={() => {
                setReview(null);
                finishSend(review.text, review.name);
              }}
            />
          )}
          {menuOpen && <SkillMenu skills={matches} index={index} query={query} onPick={pickSkill} onHover={setMenuIndex} />}

          {dragging && (
            <div className="animate-fade pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-2xl border-2 border-dashed border-ink/30 bg-composer/95 text-[14px] text-ink">
              {canAttachVideo ? "Drop files or folders here" : "Drop images here"}
            </div>
          )}

          {images.length > 0 && (
            <div className="flex flex-wrap gap-2 px-1.5 pb-1 pt-1">
              {images.map((img, i) => (
                <div
                  key={img.id}
                  className="animate-pop group relative h-14 w-14 overflow-hidden rounded-2xl"
                  style={{ animationDelay: `${i * 50}ms` }}
                >
                  <img src={img.dataUrl} alt="Attached" className="content-img h-full w-full rounded-2xl object-cover" />
                  <button
                    type="button"
                    onClick={() => setImages((prev) => prev.filter((x) => x.id !== img.id))}
                    aria-label="Remove image"
                    className="absolute right-1 top-1 grid h-5 w-5 place-items-center rounded-pill bg-black/75 text-white opacity-0 transition-opacity duration-100 group-hover:opacity-100 focus-visible:opacity-100"
                  >
                    <CloseIcon width={11} height={11} />
                  </button>
                </div>
              ))}
            </div>
          )}

          {docs.length > 0 && (
            <div className="flex flex-wrap gap-2 px-1.5 pb-1 pt-1">
              {docs.map((d) => {
                const Icon = d.folder ? FolderIcon : FileIcon;
                return (
                  <span
                    key={d.id}
                    className="animate-pop relative flex h-9 max-w-64 items-center gap-2 overflow-hidden rounded-xl border border-line bg-panel pl-2.5 pr-1 text-[13px] text-ink"
                  >
                    <Icon width={14} height={14} className="shrink-0 text-signal" />
                    <span className="min-w-0 truncate" title={d.name}>
                      {d.name}
                    </span>
                    {(!d.path || d.folder) && (
                      <span className="shrink-0 font-mono text-[11.5px] tabular-nums text-ink-muted">
                        {d.path ? `${d.count} ${d.count === 1 ? "file" : "files"}` : `${Math.round(d.progress * 100)}%`}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() => removeDoc(d)}
                      aria-label={d.path ? `Remove ${d.name}` : `Stop attaching ${d.name}`}
                      className="grid h-6 w-6 shrink-0 place-items-center rounded-md text-ink-muted transition-[background-color,color,scale] duration-150 hover:bg-ink/[0.07] hover:text-ink enabled:active:scale-[0.92]"
                    >
                      <CloseIcon width={11} height={11} />
                    </button>
                  </span>
                );
              })}
            </div>
          )}

          {videos.length > 0 && (
            <div className="flex flex-wrap gap-2 px-1.5 pb-1 pt-1">
              {videos.map((v) => (
                <span
                  key={v.id}
                  className="animate-pop relative flex h-9 max-w-64 items-center gap-2 overflow-hidden rounded-xl border border-line bg-panel pl-2.5 pr-1 text-[13px] text-ink"
                >
                  <VideoIcon width={14} height={14} className="shrink-0 text-signal" />
                  <span className="min-w-0 truncate" title={v.name}>
                    {v.name}
                  </span>
                  <span className="shrink-0 font-mono text-[11.5px] tabular-nums text-ink-muted">
                    {v.file ? clock(v.seconds ?? 0) : `${Math.round(v.progress * 100)}%`}
                  </span>
                  <button
                    type="button"
                    onClick={() => removeVideo(v.id)}
                    aria-label={v.file ? `Remove ${v.name}` : `Stop attaching ${v.name}`}
                    className="grid h-6 w-6 shrink-0 place-items-center rounded-md text-ink-muted transition-[background-color,color,scale] duration-150 hover:bg-ink/[0.07] hover:text-ink enabled:active:scale-[0.92]"
                  >
                    <CloseIcon width={11} height={11} />
                  </button>
                  {!v.file && (
                    <span
                      role="progressbar"
                      aria-label={`Attaching ${v.name}`}
                      aria-valuenow={Math.round(v.progress * 100)}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-signal transition-transform duration-300"
                      style={{ transform: `scaleX(${v.progress})` }}
                    />
                  )}
                </span>
              ))}
            </div>
          )}

          {deep && (
            <div className="flex items-center gap-2 px-1.5 pt-1">
              <span className="animate-pop flex items-center gap-1.5 rounded-pill bg-glow-b py-1 pl-2.5 pr-1.5 text-[13px] font-medium text-bubble-ink">
                <DeepSearchIcon width={13} height={13} />
                Deep search
                <button
                  type="button"
                  onClick={() => {
                    setDeep(false);
                    textRef.current?.focus();
                  }}
                  aria-label="Turn deep search off"
                  className="grid h-4 w-4 place-items-center rounded-pill hover:bg-bubble-ink/15"
                >
                  <CloseIcon width={10} height={10} />
                </button>
              </span>
              <span className="truncate text-[12px] text-ink-faint">Searches the web, reads several sources, cites them</span>
            </div>
          )}

          {planFirst && (
            <div className="flex items-center gap-2 px-1.5 pt-1">
              <span className="animate-pop flex items-center gap-1.5 rounded-pill bg-signal/15 py-1 pl-2.5 pr-1.5 text-[13px] font-medium text-signal">
                <PlanIcon width={13} height={13} />
                Plan first
                <button
                  type="button"
                  onClick={() => {
                    setPlanFirst(false);
                    textRef.current?.focus();
                  }}
                  aria-label="Turn plan mode off"
                  className="grid h-4 w-4 place-items-center rounded-pill hover:bg-signal/20"
                >
                  <CloseIcon width={10} height={10} />
                </button>
              </span>
              <span className="truncate text-[12px] text-ink-faint">Shadow writes a plan for you to approve, and builds nothing yet</span>
            </div>
          )}

          {study && (
            <div className="flex items-center gap-2 px-1.5 pt-1">
              <span className="animate-pop flex items-center gap-1.5 rounded-pill bg-signal/15 py-1 pl-2.5 pr-1.5 text-[13px] font-medium text-signal">
                <StudyIcon width={13} height={13} />
                Study first
                <button
                  type="button"
                  onClick={() => {
                    setStudy(false);
                    textRef.current?.focus();
                  }}
                  aria-label="Turn study off"
                  className="grid h-4 w-4 place-items-center rounded-pill hover:bg-signal/20"
                >
                  <CloseIcon width={10} height={10} />
                </button>
              </span>
              <span className="truncate text-[12px] text-ink-faint">A researcher reads up on it first, and Shadow gets its notes</span>
            </div>
          )}

          {skill && (
            <div className="flex flex-wrap items-center gap-2 px-1.5 pt-1">
              <span className="animate-pop flex items-center gap-1.5 rounded-pill bg-signal/15 py-1 pl-2.5 pr-1.5 text-[13px] text-signal">
                /{skill.name}
                <button
                  type="button"
                  onClick={() => {
                    setSkill(null);
                    textRef.current?.focus();
                  }}
                  aria-label={`Don't use the ${skill.name} skill`}
                  className="grid h-4 w-4 place-items-center rounded-pill hover:bg-signal/20"
                >
                  <CloseIcon width={10} height={10} />
                </button>
              </span>
              <span className="truncate text-[12px] text-ink-faint">{skill.description}</span>
            </div>
          )}

          <textarea
            ref={textRef}
            rows={1}
            value={value}
            disabled={disabled}
            aria-label="Message"
            aria-controls={menuOpen ? "skill-menu" : undefined}
            aria-activedescendant={menuOpen && matches[index] ? `skill-${matches[index].name}` : undefined}
            onChange={(e) => {
              change(e.target.value);
              if (e.target.value.trim()) onTyping?.();
              setMenuClosed(false);
              setMenuIndex(0);
              setRecall(-1); // typing makes it your own text again
            }}
            onKeyDown={(e) => {
              if (menuOpen && matches.length > 0 && ["ArrowDown", "ArrowUp", "Tab"].includes(e.key)) {
                e.preventDefault();
                const step = e.key === "ArrowUp" ? matches.length - 1 : 1;
                setMenuIndex((i) => (Math.min(i, matches.length - 1) + step) % matches.length);
                return;
              }
              // ↑ in an empty box (or while stepping back) brings back your
              // earlier messages, newest first; ↓ goes forward, then empty.
              const el = e.currentTarget;
              // A one-line message steps on every arrow; a longer one only from its first / last line.
              const oneLine = !el.value.includes("\n");
              const atStart = oneLine || (el.selectionStart === 0 && el.selectionEnd === 0);
              const atEnd = oneLine || el.selectionStart === el.value.length;
              if (e.key === "ArrowUp" && history.length && (value === "" || (recall >= 0 && atStart))) {
                const next = Math.min(recall + 1, history.length - 1);
                if (next !== recall) {
                  e.preventDefault();
                  setRecall(next);
                  change(history[next]);
                }
                return;
              }
              if (e.key === "ArrowDown" && recall >= 0 && atEnd) {
                e.preventDefault();
                const next = recall - 1;
                setRecall(next);
                change(next < 0 ? "" : history[next]);
                return;
              }
              if (e.key === "Escape" && recall >= 0) {
                e.preventDefault();
                setRecall(-1);
                change("");
                return;
              }
              if (e.key === "Escape" && menuOpen) {
                e.preventDefault();
                setMenuClosed(true);
                return;
              }
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                if (menuOpen && matches.length > 0) pickSkill(matches[index]);
                else submit();
              }
              if (e.key === "Backspace" && !value && skill) setSkill(null);
            }}
            onPaste={(e) => {
              const files = [...e.clipboardData.files];
              if (files.length) {
                e.preventDefault();
                addFiles(files);
              }
            }}
            placeholder={disabled ? disabledHint : deep ? "What should Shadow dig into?" : planFirst ? "What should Shadow plan?" : study ? "What should Shadow study, and do with it?" : skill ? `What should ${skill.name} work on?` : `Message ${assistantName}`}
            className="block max-h-[216px] w-full resize-none bg-transparent px-2.5 pb-2 pt-2 text-base leading-6 text-ink placeholder:text-ink-faint focus:outline-none disabled:cursor-not-allowed"
          />

          <div className="flex items-center gap-1 pt-1">
            <input
              ref={fileRef}
              type="file"
              aria-label="Files to attach"
              accept={canAttachVideo ? undefined : "image/*"}
              multiple
              hidden
              onChange={(e) => {
                if (e.target.files) addFiles(e.target.files);
                e.target.value = "";
              }}
            />
            <input
              ref={(el) => {
                folderRef.current = el;
                el?.setAttribute("webkitdirectory", "");
              }}
              type="file"
              hidden
              onChange={(e) => {
                if (e.target.files) attach(fromFolderInput(e.target.files));
                e.target.value = "";
              }}
            />
            <PlusMenu
              disabled={disabled}
              items={[
                {
                  id: "files",
                  label: canAttachVideo ? "Files and photos" : "Photos",
                  hint: canAttachVideo
                    ? canAttach
                      ? "PDF, Word, Excel, photos, videos…"
                      : "Not photos: this model can't see"
                    : canAttach
                      ? "Only photos in an anonymous chat"
                      : "This model can't see images",
                  icon: canAttachVideo ? FileIcon : ImageIcon,
                  tone: "bg-signal/15 text-signal",
                  disabled: !canAttach && !canAttachVideo,
                  onPick: () => fileRef.current?.click(),
                },
                {
                  id: "folder",
                  label: "Folder",
                  hint: canAttachVideo ? "Everything in it, up to 500 files" : "Not in an anonymous chat",
                  icon: FolderIcon,
                  tone: "bg-signal/15 text-signal",
                  disabled: !canAttachVideo,
                  onPick: () => folderRef.current?.click(),
                },
                {
                  id: "plan",
                  label: planFirst ? "Plan first is on" : "Plan first",
                  hint: "For a big job: a plan to approve before anything is built",
                  icon: PlanIcon,
                  tone: "bg-signal/15 text-signal",
                  onPick: () => {
                    setPlanFirst((p) => !p);
                    textRef.current?.focus();
                  },
                },
                {
                  id: "study",
                  label: study ? "Study first is on" : "Study first",
                  hint: offline ? "Web tools are blocked (offline)" : "Reads up on a topic, then answers with notes",
                  icon: StudyIcon,
                  tone: "bg-signal/15 text-signal",
                  disabled: offline,
                  onPick: () => {
                    setStudy((s) => !s);
                    textRef.current?.focus();
                  },
                },
                {
                  id: "deep",
                  label: deep ? "Deep search is on" : "Deep search",
                  hint: offline ? "Web tools are blocked (offline)" : "Reads several sources, cites them",
                  icon: DeepSearchIcon,
                  tone: "bg-glow-b text-bubble-ink",
                  disabled: offline,
                  onPick: () => {
                    setDeep((d) => !d);
                    if (!deep) onDeepSearch?.();
                    textRef.current?.focus();
                  },
                },
                ...(skills.length
                  ? [
                      {
                        id: "skill",
                        label: "Use a skill",
                        hint: `${skills.length} installed · or type /`,
                        icon: SkillsIcon,
                        tone: "bg-ink text-bg",
                        onPick: () => {
                          if (!value) change("/");
                          setMenuClosed(false);
                          textRef.current?.focus();
                        },
                      },
                    ]
                  : []),
                { id: "voice", label: "Voice mode", hint: "Talk instead of typing", icon: MicIcon, tone: "bg-ok/15 text-ok", onPick: onOpenVoice },
              ]}
            />

            <Tooltip label={offline ? "Offline: web tools are blocked" : "Web tools are allowed"} keys={offline ? "click to allow" : "click to block"}>
              {(describe) => (
                <button
                  type="button"
                  onClick={onToggleOffline}
                  aria-pressed={!offline}
                  aria-label={offline ? "Allow web tools" : "Block web tools (offline mode)"}
                  {...describe}
                  className={`flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[13.5px] transition-[background-color,color,scale] duration-150 ease-smooth enabled:active:scale-[0.96] ${
                    offline ? "bg-danger/10 text-danger hover:bg-danger/15" : "text-ink-muted hover:bg-ink/[0.07] hover:text-ink"
                  }`}
                >
                  {offline ? <GlobeOffIcon width={16} height={16} /> : <GlobeIcon width={16} height={16} className="nudge-globe" />}
                  {offline ? "Offline" : "Web"}
                </button>
              )}
            </Tooltip>

            {skills.length > 0 && (
              <IconButton
                label="Skills"
                keys="/"
                size="sm"
                active={menuOpen}
                disabled={disabled}
                onClick={() => {
                  // Same as typing "/": opens the skill menu in the box.
                  if (!value) change("/");
                  setMenuClosed(false);
                  textRef.current?.focus();
                }}
                className="relative"
              >
                <SkillsIcon width={17} height={17} />
                {skill && <span className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full bg-tone-yellow" aria-hidden="true" />}
              </IconButton>
            )}

            <div className="ml-auto flex items-center gap-1">
              {picker}
              {value.length > 280 && (
                <span className="animate-fade mr-1 font-mono text-[11px] tabular-nums text-ink-faint">{value.length.toLocaleString()}</span>
              )}
              <IconButton label="Voice mode" size="sm" onClick={onOpenVoice}>
                <MicIcon width={17} height={17} className="nudge-grow" />
              </IconButton>
              <Tooltip label={jobLabel} keys={job === "send" ? "↵" : undefined}>
                {(describe) => (
                  <button
                    type="button"
                    onClick={job === "stop" ? onStop : submit}
                    disabled={job === "send" && !canSend}
                    aria-label={jobLabel}
                    {...describe}
                    className={`relative ml-0.5 grid h-8 w-8 place-items-center rounded-control transition-[background-color,color,opacity,scale] duration-150 ease-smooth enabled:active:scale-[0.96] ${
                      job === "stop" ? "bg-ink text-bg enabled:hover:opacity-85" : "bg-signal text-bg enabled:hover:opacity-90 disabled:bg-ink/15 disabled:text-ink-faint"
                    }`}
                  >
                    <ArrowUpIcon width={18} height={18} strokeWidth={2.25} className="swap-icon nudge-up absolute" data-on={job === "send"} />
                    <StopIcon width={12} height={12} className="swap-icon absolute" data-on={job === "stop"} />
                  </button>
                )}
              </Tooltip>
            </div>
          </div>
        </div>

        {notice && (
          <p role="status" className="animate-fade mt-2 text-center text-[12px] text-danger">
            {notice}
          </p>
        )}
        {/* Key hints, quiet, on a wide window only. */}
        <p className="mt-1.5 hidden justify-end gap-3 px-2 font-mono text-[10.5px] text-ink-faint/80 md:flex" aria-hidden="true">
          {recall >= 0 ? (
            <span className="text-signal">
              earlier message {recall + 1} of {history.length} · ↑↓ step · esc clear
            </span>
          ) : (
            history.length > 0 && <span>↑ earlier messages</span>
          )}
          <span>↵ send</span>
          <span>⇧ ↵ new line</span>
          <span>/ skills</span>
        </p>
      </div>
    </div>
  );
}
