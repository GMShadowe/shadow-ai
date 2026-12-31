import type { SVGProps } from "react";

export type IconProps = SVGProps<SVGSVGElement>;

/* Shadow's own hand. Three habits make the family, so keep them on any new
   icon: a large outline (a frame or a ring) is left open by one even gap at
   its top-right, the way the brand mark is cut by even gaps; arrowheads and
   ticks are drawn as soft curves, not hard chevrons; and the brand spark
   stands in where an icon needs a mark of its own. 1.75 stroke, because 2
   read heavier than the 13-14px text beside it. */
const base = {
  width: 16,
  height: 16,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.75,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

const GAP = 4;
const n = (v: number) => Math.round(v * 100) / 100;

/* A rounded frame, open at the top-right. */
function frame(x: number, y: number, w: number, h: number, r: number) {
  const R = x + w;
  const B = y + h;
  return `M${R - r} ${y}A${r} ${r} 0 0 1 ${R} ${y + r}V${B - r}A${r} ${r} 0 0 1 ${R - r} ${B}H${x + r}A${r} ${r} 0 0 1 ${x} ${B - r}V${y + r}A${r} ${r} 0 0 1 ${x + r} ${y}H${R - r - GAP}`;
}

/* A circle, open at the top-right. */
function ring(cx: number, cy: number, r: number) {
  const half = Math.asin(GAP / 2 / r);
  const at = -Math.PI / 4;
  const p = (a: number) => `${n(cx + r * Math.cos(a))} ${n(cy + r * Math.sin(a))}`;
  return `M${p(at + half)}A${r} ${r} 0 1 1 ${p(at - half)}`;
}

/* The brand spark, small, for marking an icon as Shadow's. */
function spark(cx: number, cy: number, s: number) {
  return `M${cx} ${cy - s}c${n(s * 0.12)} ${n(s * 0.6)} ${n(s * 0.38)} ${n(s * 0.88)} ${s} ${s}c${n(-s * 0.62)} ${n(s * 0.12)} ${n(-s * 0.88)} ${n(s * 0.4)} ${-s} ${s}c${n(-s * 0.12)} ${n(-s * 0.6)} ${n(-s * 0.38)} ${n(-s * 0.88)} ${-s} ${-s}c${n(s * 0.62)} ${n(-s * 0.12)} ${n(s * 0.88)} ${n(-s * 0.4)} ${s} ${-s}z`;
}

export function PaperclipIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M9 12.5l5.6-5.6a2.9 2.9 0 0 1 4.1 4.1l-7.4 7.4a4.7 4.7 0 0 1-6.6-6.6l6.8-6.8" />
    </svg>
  );
}

export function ChevronIcon(props: IconProps) {
  return (
    <svg {...base} width={14} height={14} {...props}>
      <path d="M6.5 9.5c2.1 1.5 3.9 3.3 5.5 5.5 1.6-2.2 3.4-4 5.5-5.5" />
    </svg>
  );
}

export function ArrowUpIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 19V5.5" />
      <path d="M6.5 10.5C8.6 8.9 10.4 7.1 12 5c1.6 2.1 3.4 3.9 5.5 5.5" />
    </svg>
  );
}

export function ArrowDownIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 5v13.5" />
      <path d="M6.5 13.5c2.1 1.6 3.9 3.4 5.5 5.5 1.6-2.1 3.4-3.9 5.5-5.5" />
    </svg>
  );
}

export function ArrowLeftIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M19 12H5.5" />
      <path d="M10.5 6.5C8.9 8.6 7.1 10.4 5 12c2.1 1.6 3.9 3.4 5.5 5.5" />
    </svg>
  );
}

export function ArrowRightIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M5 12h13.5" />
      <path d="M13.5 6.5c1.6 2.1 3.4 3.9 5.5 5.5-2.1 1.6-3.9 3.4-5.5 5.5" />
    </svg>
  );
}

export function ArrowUpRightIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M7 17 17 7" />
      <path d="M9 6.8c2.8.4 5.4.5 8.2.2.3 2.8.2 5.4-.2 8.2" />
    </svg>
  );
}

export function SlidersIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 7.5h7.5M18.5 7.5H20M4 16.5h1.5M12.5 16.5H20" />
      <circle cx="15" cy="7.5" r="2.5" />
      <circle cx="9" cy="16.5" r="2.5" />
    </svg>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M7 7l10 10M17 7 7 17" />
    </svg>
  );
}

export function PencilIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M15.8 4.6a2.1 2.1 0 0 1 3 0l.6.6a2.1 2.1 0 0 1 0 3L9 18.6l-4.5 1 1-4.5z" />
      <path d="M13.5 20h6" />
    </svg>
  );
}

export function TrashIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 6.5c5.3-.7 10.7-.7 16 0" />
      <path d="M9.5 6V4.8c0-.7.6-1.3 1.3-1.3h2.4c.7 0 1.3.6 1.3 1.3V6" />
      <path d="M6.2 9.5l.8 9.1a2 2 0 0 0 2 1.9h6a2 2 0 0 0 2-1.9l.8-9.1" />
    </svg>
  );
}

export function IncognitoIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3 11.5c6-1 12-1 18 0" />
      <path d="M6 10.5l1.6-4.9a1 1 0 0 1 1.3-.6L12 6l3.1-1a1 1 0 0 1 1.3.6l1.6 4.9" />
      <circle cx="7.5" cy="16.5" r="2.5" />
      <circle cx="16.5" cy="16.5" r="2.5" />
      <path d="M10 16.5c1.3-.8 2.7-.8 4 0" />
    </svg>
  );
}

export function PinIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 16.5V21" />
      <path d="M9.5 3.5h5l.4 5.6c1.7.9 2.8 2.2 3.1 4.4H6c.3-2.2 1.4-3.5 3.1-4.4z" />
    </svg>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 5.5v13M5.5 12h13" />
    </svg>
  );
}

export function CopyIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={frame(8.5, 8.5, 12, 12, 3)} />
      <path d="M15.5 5.5V5.5a2.5 2.5 0 0 0-2.5-2.5H6a2.5 2.5 0 0 0-2.5 2.5V13A2.5 2.5 0 0 0 6 15.5h.5" />
    </svg>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4.5 12.5c1.7 1.2 3.1 2.6 4.4 4.5 2.6-4.6 6.1-8.3 10.6-11" />
    </svg>
  );
}

export function StopIcon(props: IconProps) {
  return (
    <svg {...base} fill="currentColor" stroke="none" {...props}>
      <rect x="6" y="6" width="12" height="12" rx="3.5" />
    </svg>
  );
}

export function SidebarIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={frame(3, 4, 18, 16, 4)} />
      <path d="M9 4v16" />
    </svg>
  );
}

/* Message actions */
export function RefreshIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M19.5 12.5a7.5 7.5 0 1 1-2.3-6.1" />
      <path d="M19.7 4.2c-.4 1.4-.4 2.8-.2 4.3-1.5.2-2.9.2-4.3-.2" />
    </svg>
  );
}

export function HistoryIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4.5 12.5a7.5 7.5 0 1 0 2.3-6.1" />
      <path d="M4.3 4.2c.4 1.4.4 2.8.2 4.3 1.5.2 2.9.2 4.3-.2" />
      <path d="M12 8.5v4l2.5 1.5" />
    </svg>
  );
}

/* A thumb, drawn once. Dislike is the same shape flipped, so the pair can
   never drift apart. */
const THUMB = (
  <>
    <path d="M7.5 10.5v9H5a1.5 1.5 0 0 1-1.5-1.5v-6A1.5 1.5 0 0 1 5 10.5z" />
    <path d="M7.5 10.5c1.8-1.6 3.2-3.6 4-6.1.3-1 1.3-1.5 2.2-1.1 1 .4 1.4 1.5 1.2 2.6l-.6 3h3.6a2 2 0 0 1 2 2.4l-1.2 6a2.5 2.5 0 0 1-2.5 2.2H7.5" />
  </>
);

export function ThumbUpIcon(props: IconProps) {
  return <svg {...base} {...props}>{THUMB}</svg>;
}

export function ThumbDownIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <g transform="translate(0,24) scale(1,-1)">{THUMB}</g>
    </svg>
  );
}

/* Settings sections */

/* The basics: a dial. */
export function GeneralIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(12, 12, 8.5)} />
      <path className="i-needle" d="M12 12.5l3.2-3.7" />
      <path d="M7.5 15.5h.01M16.5 15.5h.01" />
    </svg>
  );
}

/* How it sounds: a speech bubble that smiles. */
export function PersonalityIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 4c4.7 0 8 3 8 7s-3.3 7-8 7c-1 0-2-.1-2.9-.4L5 19.5l1.2-3.4C4.8 14.8 4 13 4 11c0-4 3.3-7 8-7z" />
      <path d="M9 11.5c1.6 1.6 4.4 1.6 6 0" />
    </svg>
  );
}

/* What it keeps: a bookmark. */
export function MemoryIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M6.5 5.5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v14.2c0 .5-.6.8-1 .5L12 17l-4.5 3.2c-.4.3-1 0-1-.5z" />
      <path d="M12 7.5v4M10 9.5h4" />
    </svg>
  );
}

export function PeopleIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="9" cy="8.5" r="3.2" />
      <path d="M3.5 19.5c.6-3.2 2.9-5 5.5-5s4.9 1.8 5.5 5" />
      <path className="i-lean" d="M15 5.4a3.2 3.2 0 0 1 0 6.2M17 14.8c1.9.6 3.2 2.2 3.5 4.7" />
    </svg>
  );
}

/* What it can do on this computer: a wrench. */
export function ToolsIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M14.7 4a4.6 4.6 0 0 0-4.4 6l-5.6 5.6a2 2 0 0 0 2.8 2.8l5.6-5.6a4.6 4.6 0 0 0 6-4.4l-2.6 2.5-2.7-.5-.5-2.7z" />
    </svg>
  );
}

/* A page with Shadow's spark on it. */
export function SkillsIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M13.5 3.5H8A2.5 2.5 0 0 0 5.5 6v12A2.5 2.5 0 0 0 8 20.5h8a2.5 2.5 0 0 0 2.5-2.5V8.5z" />
      <path d="M13.5 3.5v3a2 2 0 0 0 2 2h3" />
      <path className="i-spark" d={spark(12, 14, 3)} />
    </svg>
  );
}

/* Connectors: a plug. */
export function PlugIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M9 3.5v4M15 3.5v4" />
      <path d="M6.5 7.5h11V11a5.5 5.5 0 0 1-11 0z" />
      <path d="M12 16.5v1.5a2.5 2.5 0 0 0 2.5 2.5H16" />
    </svg>
  );
}

export function PrivacyIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="4.5" y="10" width="15" height="10.5" rx="3.5" />
      <path className="i-shackle" d="M8 10V7.5a4 4 0 0 1 8 0V10" />
      <path d="M12 14v2.5" />
    </svg>
  );
}

/* The look: a wave through a circle. */
export function AppearanceIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(12, 12, 8.5)} />
      <path className="i-draw" pathLength={1} d="M3.8 13.5c2.7-2 5.5-2 8.2 0s5.5 2 8.2 0" />
    </svg>
  );
}

/* Models: a chip with the spark at its heart. */
export function BrainIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={frame(6, 6, 12, 12, 3.5)} />
      <path d="M12 3v3M12 18v3M3 12h3M18 12h3" />
      <path className="i-spark" d={spark(12, 12, 2.4)} />
    </svg>
  );
}

export function DataIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M5 6.5c0-1.7 3.1-3 7-3s7 1.3 7 3-3.1 3-7 3-7-1.3-7-3z" />
      <path d="M5 6.5v11c0 1.7 3.1 3 7 3s7-1.3 7-3v-11" />
      <path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3" />
    </svg>
  );
}

export function AboutIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(12, 12, 8.5)} />
      <path d="M12 11v5" />
      <path className="i-dot" d="M12 7.8h.01" />
    </svg>
  );
}

export function OutboundIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M18.5 13.5V17a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V8.5a3 3 0 0 1 3-3h3.5" />
      <path d="M12.5 11.5 20 4" />
      <path d="M14.5 4c1.9.3 3.7.3 5.5 0-.3 1.8-.3 3.6 0 5.5" />
    </svg>
  );
}

export function DownloadIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 4v10.5" />
      <path d="M7.5 10.5c1.7 1.2 3.2 2.6 4.5 4.5 1.3-1.9 2.8-3.3 4.5-4.5" />
      <path d="M4.5 17v1a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-1" />
    </svg>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(10.5, 10.5, 6.5)} />
      <path d="M15.5 15.5 20 20" />
    </svg>
  );
}

/* Deep search: the magnifier with the spark in it. */
export function DeepSearchIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(10.5, 10.5, 6.5)} />
      <path d="M15.5 15.5 20 20" />
      <path d={spark(10.5, 10.5, 2.6)} />
    </svg>
  );
}

/* Voice mode */
const CONE = "M4 10a1 1 0 0 1 1-1h2.5L11 5.8c.6-.5 1.5-.1 1.5.7v11c0 .8-.9 1.2-1.5.7L7.5 15H5a1 1 0 0 1-1-1z";

export function SpeakerIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={CONE} />
      <path d="M15.5 9.5c1.3 1.4 1.3 3.6 0 5M18 7c2.7 2.8 2.7 7.2 0 10" />
    </svg>
  );
}

export function SpeakerOffIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={CONE} />
      <path d="M16 10l4 4M20 10l-4 4" />
    </svg>
  );
}

export function MicIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="9" y="3.5" width="6" height="11" rx="3" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0" />
      <path d="M12 18v2.5" />
    </svg>
  );
}

/* The voice-mode button: a short waveform, uneven like a real voice. */
export function WaveIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 10.5v3M8 8v8M12 5v14M16 8.5v7M20 10.5v3" />
    </svg>
  );
}

export function ListIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M9 6.5h10.5M9 12h10.5M9 17.5h6" />
      <path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" />
    </svg>
  );
}

/* Plan mode: a checklist, two steps ticked. */
export function PlanIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 6.5c.6.4 1.1.9 1.5 1.5.8-1.3 1.8-2.3 3-3" />
      <path d="M3.5 12.5c.6.4 1.1.9 1.5 1.5.8-1.3 1.8-2.3 3-3" />
      <path d="M11 7h9.5M11 13h9.5M11 18.5h6.5" />
      <path d="M5.5 18.5h.01" />
    </svg>
  );
}

/* Study first: an open book. */
export function StudyIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 6.5C10.5 5 8 4.5 4 4.5v13c4 0 6.5.5 8 2 1.5-1.5 4-2 8-2v-13c-4 0-6.5.5-8 2z" />
      <path d="M12 6.5v13" />
    </svg>
  );
}

const QUESTION = "M9.6 9.4a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.7";

export function QuizIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(12, 12, 8.5)} />
      <path d={QUESTION} />
      <path d="M12 17h.01" />
    </svg>
  );
}

export function HelpIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(12, 12, 8.5)} />
      <path d={QUESTION} />
      <path d="M12 17h.01" />
    </svg>
  );
}

export function ChartIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 20.5h16" />
      <path d="M6.5 17v-3.5M11 17V8.5M15.5 17v-6M20 17V5" />
    </svg>
  );
}

export function ImageIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={frame(3.5, 4.5, 17, 15, 4)} />
      <circle cx="9" cy="10" r="1.6" />
      <path d="M4.5 17.5l4.1-3.7a2 2 0 0 1 2.7 0L15.5 17.5M14 15.5l1.7-1.6a2 2 0 0 1 2.7 0l1.6 1.5" />
    </svg>
  );
}

export function VideoIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={frame(3, 6, 13, 12, 3.5)} />
      <path d="M16 10.5l3.7-2.3a.8.8 0 0 1 1.3.7v6.2a.8.8 0 0 1-1.3.7L16 13.5" />
    </svg>
  );
}

/* An assistant. A head and shoulders, two strokes, because at 15px a
   detailed figure turns to mud. */
export function AssistantIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="8.5" r="3.5" />
      <path d="M5.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5" />
    </svg>
  );
}

/* The switcher's up/down pair, for a control that opens a list of things to
   swap between rather than a menu of actions. */
export function SwapIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M7.5 9C9.1 7.2 10.5 5.7 12 4c1.5 1.7 2.9 3.2 4.5 5" />
      <path d="M16.5 15c-1.6 1.8-3 3.3-4.5 5-1.5-1.7-2.9-3.2-4.5-5" />
    </svg>
  );
}

export function TerminalIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M6.5 8.5c1.3 1 2.5 2.2 3.5 3.5-1 1.3-2.2 2.5-3.5 3.5" />
      <path d="M13 15.5h4.5" />
    </svg>
  );
}

/* New chat: a page with a pen across its corner. */
export function ComposeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M11 4.5H7A2.5 2.5 0 0 0 4.5 7v10A2.5 2.5 0 0 0 7 19.5h10a2.5 2.5 0 0 0 2.5-2.5v-4" />
      <path d="M17.8 3.7a1.8 1.8 0 0 1 2.5 2.5l-7.1 7.1-3.2.7.7-3.2z" />
    </svg>
  );
}

/* Web access: on when the brain may reach the internet. */
export function GlobeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={ring(12, 12, 8.5)} />
      <path d="M3.8 10.5c5.4 1.4 11 1.4 16.4 0" />
      <path d="M12 3.5c-2.3 2.6-3.4 5.4-3.4 8.5s1.1 5.9 3.4 8.5" />
    </svg>
  );
}

/* Offline: the globe with a stroke through it. */
export function GlobeOffIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M8.4 4.3A8.5 8.5 0 0 1 19.7 15.6M17.9 18.1A8.5 8.5 0 0 1 5.9 6.1" />
      <path d="M3.5 3.5l17 17" />
    </svg>
  );
}

/* The run picker's mark: a four-point spark. */
export function SparkIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 3.5c.6 4.4 2.6 6.9 7 8.5-4.4 1.6-6.4 4.1-7 8.5-.6-4.4-2.6-6.9-7-8.5 4.4-1.6 6.4-4.1 7-8.5z" />
    </svg>
  );
}

const PINWHEEL = [
  "M30.83 2.65 L30.1 3.77 L29.45 4.92 L28.88 6.09 L28.42 7.27 L28.05 8.44 L27.79 9.58 L27.63 10.69 L27.59 11.74 L27.65 12.73 L27.83 13.64 L28.11 14.47 L28.5 15.19 L28.99 15.8 L29.57 16.3 L28.9 15.92 L28.16 15.68 L27.35 15.56 L26.48 15.57 L25.56 15.72 L24.61 16 L23.63 16.4 L22.65 16.92 L21.66 17.56 L20.69 18.3 L19.74 19.15 L18.83 20.08 L17.97 21.08 L17.17 22.15 L17.9 21.03 L18.55 19.88 L19.12 18.71 L19.58 17.53 L19.95 16.36 L20.21 15.22 L20.37 14.11 L20.41 13.06 L20.35 12.07 L20.17 11.16 L19.89 10.33 L19.5 9.61 L19.01 9 L18.43 8.5 L19.1 8.88 L19.84 9.12 L20.65 9.24 L21.52 9.23 L22.44 9.08 L23.39 8.8 L24.37 8.4 L25.35 7.88 L26.34 7.24 L27.31 6.5 L28.26 5.65 L29.17 4.72 L30.03 3.72 Z",
  "M46.41 23.89 L45.13 23.55 L43.83 23.28 L42.54 23.11 L41.28 23.03 L40.05 23.04 L38.88 23.14 L37.78 23.34 L36.77 23.62 L35.85 23.99 L35.03 24.44 L34.34 24.97 L33.77 25.56 L33.34 26.21 L33.04 26.92 L33.2 26.17 L33.2 25.38 L33.06 24.58 L32.78 23.75 L32.36 22.93 L31.8 22.1 L31.12 21.3 L30.31 20.52 L29.4 19.78 L28.39 19.09 L27.3 18.45 L26.13 17.87 L24.91 17.37 L23.65 16.94 L24.94 17.28 L26.23 17.55 L27.52 17.72 L28.79 17.8 L30.01 17.79 L31.18 17.69 L32.28 17.49 L33.3 17.21 L34.22 16.84 L35.03 16.39 L35.73 15.87 L36.29 15.27 L36.73 14.62 L37.02 13.91 L36.87 14.66 L36.86 15.45 L37 16.26 L37.28 17.08 L37.71 17.91 L38.26 18.73 L38.95 19.53 L39.75 20.31 L40.66 21.05 L41.67 21.74 L42.77 22.38 L43.93 22.96 L45.15 23.46 Z",
  "M31.03 45.28 L30.96 43.95 L30.81 42.64 L30.58 41.36 L30.26 40.13 L29.87 38.97 L29.41 37.89 L28.89 36.9 L28.3 36.03 L27.67 35.26 L26.99 34.63 L26.28 34.13 L25.54 33.78 L24.78 33.56 L24.02 33.5 L24.78 33.42 L25.53 33.18 L26.25 32.8 L26.95 32.27 L27.6 31.62 L28.21 30.83 L28.77 29.93 L29.26 28.93 L29.68 27.83 L30.03 26.66 L30.3 25.42 L30.49 24.14 L30.59 22.82 L30.61 21.49 L30.68 22.82 L30.83 24.13 L31.06 25.41 L31.37 26.64 L31.76 27.8 L32.22 28.88 L32.75 29.86 L33.33 30.74 L33.97 31.51 L34.65 32.14 L35.36 32.64 L36.1 32.99 L36.85 33.2 L37.62 33.27 L36.86 33.35 L36.11 33.59 L35.38 33.97 L34.69 34.5 L34.03 35.15 L33.42 35.94 L32.87 36.83 L32.38 37.84 L31.96 38.93 L31.61 40.11 L31.34 41.35 L31.15 42.63 L31.05 43.95 Z",
  "M5.93 37.26 L7.18 36.78 L8.38 36.24 L9.52 35.62 L10.59 34.94 L11.58 34.21 L12.46 33.44 L13.24 32.64 L13.89 31.81 L14.42 30.97 L14.81 30.13 L15.07 29.3 L15.18 28.48 L15.14 27.7 L14.97 26.96 L15.29 27.65 L15.74 28.29 L16.33 28.86 L17.04 29.36 L17.87 29.78 L18.8 30.12 L19.83 30.37 L20.94 30.52 L22.11 30.59 L23.33 30.55 L24.59 30.43 L25.87 30.21 L27.16 29.9 L28.43 29.51 L27.19 29.98 L25.99 30.53 L24.84 31.15 L23.77 31.83 L22.79 32.56 L21.9 33.33 L21.13 34.13 L20.47 34.96 L19.94 35.8 L19.55 36.64 L19.3 37.47 L19.19 38.29 L19.22 39.07 L19.4 39.81 L19.08 39.12 L18.62 38.48 L18.03 37.91 L17.32 37.41 L16.49 36.99 L15.56 36.65 L14.53 36.4 L13.43 36.25 L12.26 36.18 L11.03 36.21 L9.77 36.34 L8.49 36.56 L7.2 36.87 Z",
  "M5.81 10.91 L6.64 11.95 L7.54 12.92 L8.48 13.82 L9.45 14.63 L10.45 15.34 L11.46 15.94 L12.46 16.43 L13.45 16.8 L14.41 17.04 L15.33 17.16 L16.2 17.14 L17.01 17 L17.75 16.72 L18.4 16.32 L17.84 16.84 L17.37 17.47 L17.01 18.21 L16.75 19.04 L16.61 19.96 L16.57 20.95 L16.66 22 L16.85 23.1 L17.15 24.24 L17.56 25.39 L18.07 26.55 L18.67 27.7 L19.36 28.83 L20.13 29.92 L19.29 28.88 L18.4 27.91 L17.46 27.01 L16.48 26.2 L15.49 25.49 L14.48 24.89 L13.47 24.4 L12.49 24.03 L11.52 23.79 L10.6 23.67 L9.73 23.69 L8.93 23.84 L8.19 24.11 L7.54 24.51 L8.1 23.99 L8.57 23.36 L8.93 22.62 L9.18 21.79 L9.33 20.87 L9.36 19.88 L9.28 18.83 L9.09 17.73 L8.78 16.6 L8.38 15.44 L7.87 14.28 L7.26 13.13 L6.57 12 Z",
];

export function LogoMark(props: IconProps) {
  return (
    <svg width={16} height={16} viewBox="0 0 48 48" aria-hidden="true" {...props}>
      {PINWHEEL.map((d) => (
        <path key={d.slice(0, 12)} d={d} fill="currentColor" />
      ))}
    </svg>
  );
}

/* Routes, so a reply says at a glance which kind of help it was. */
export function ChatIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 4.5c4.4 0 8 3 8 6.8s-3.6 6.7-8 6.7c-1 0-1.9-.1-2.8-.4L5 19.5l1.3-3.6C5 14.6 4 13 4 11.3 4 7.5 7.6 4.5 12 4.5z" />
    </svg>
  );
}

export function FeedbackIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 4.5c4.4 0 8 3 8 6.8s-3.6 6.7-8 6.7c-1 0-1.9-.1-2.8-.4L5 19.5l1.3-3.6C5 14.6 4 13 4 11.3 4 7.5 7.6 4.5 12 4.5z" />
      <path d="M12 8.3v3.2" />
      <path d="M12 14.4h.01" />
    </svg>
  );
}

export function CodeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M8 7.5c-1.4 1.5-2.6 3-3.5 4.5.9 1.5 2.1 3 3.5 4.5M16 7.5c1.4 1.5 2.6 3 3.5 4.5-.9 1.5-2.1 3-3.5 4.5" />
      <path d="M13.2 6l-2.4 12" />
    </svg>
  );
}

export function FolderIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 8A2.5 2.5 0 0 1 6 5.5h3.2c.6 0 1.1.3 1.5.7l1.2 1.3H18a2.5 2.5 0 0 1 2.5 2.5v7a2.5 2.5 0 0 1-2.5 2.5H6A2.5 2.5 0 0 1 3.5 17z" />
    </svg>
  );
}

export function WrapIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 6.5h16M4 12h12.5a3 3 0 0 1 0 6H13" />
      <path d="M15 16c-.7.7-1.4 1.4-2 2 .6.6 1.3 1.3 2 2M4 17.5h5" />
    </svg>
  );
}

export function EyeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M2.5 12c2.3-4 5.5-6.5 9.5-6.5s7.2 2.5 9.5 6.5c-2.3 4-5.5 6.5-9.5 6.5S4.8 16 2.5 12z" />
      <circle cx="12" cy="12" r="2.75" />
    </svg>
  );
}

export function DotsIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M5.5 12h.01M12 12h.01M18.5 12h.01" strokeWidth={3} />
    </svg>
  );
}

export function ShareIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 15V4" />
      <path d="M7.5 8.5c1.7-1.2 3.2-2.6 4.5-4.5 1.3 1.9 2.8 3.3 4.5 4.5" />
      <path d="M5 12.5V18a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5.5" />
    </svg>
  );
}

export function HomeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 10.2c0-.5.2-.9.6-1.2l6.5-5a1.5 1.5 0 0 1 1.8 0l6.5 5c.4.3.6.7.6 1.2v8.3a2 2 0 0 1-2 2h-3v-5.5H9v5.5H6a2 2 0 0 1-2-2z" />
    </svg>
  );
}

/* A calendar with one day circled. */
export function CalendarIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={frame(3.5, 5, 17, 15.5, 4)} />
      <path d="M8 3v4M16 3v4M3.5 10h17" />
      <circle cx="15.5" cy="15" r="1.8" />
    </svg>
  );
}

export function NewspaperIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 6a1.5 1.5 0 0 1 1.5-1.5h10A1.5 1.5 0 0 1 17 6v12a2 2 0 0 0 2 2H6.5A2.5 2.5 0 0 1 4 17.5z" />
      <path d="M17 9h2.5a.5.5 0 0 1 .5.5V18a1.5 1.5 0 0 1-3 0" />
      <path d="M8 9h5M8 13h5M8 16h3" />
    </svg>
  );
}

export function MailIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d={frame(3, 5, 18, 14, 4)} />
      <path d="M4 8c2.6 2 5.3 3.7 8 5.2 2.7-1.5 5.4-3.2 8-5.2" />
    </svg>
  );
}

export function LinkIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1" />
      <path d="M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1" />
    </svg>
  );
}

export function FileIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M13.5 3.5H8A2.5 2.5 0 0 0 5.5 6v12A2.5 2.5 0 0 0 8 20.5h8a2.5 2.5 0 0 0 2.5-2.5V8.5z" />
      <path d="M13.5 3.5v3a2 2 0 0 0 2 2h3" />
    </svg>
  );
}

/* The conversation's files and links: a list beside a stack. */
export function SourcesIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" strokeWidth={2.5} />
      <path d="M9 6.5h10.5M9 12h10.5M9 17.5h6" />
    </svg>
  );
}

export function GearIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 13.5a7.6 7.6 0 0 0 0-3l2-1.5-2-3.4-2.3 1a7.5 7.5 0 0 0-2.6-1.5L14 2.6h-4l-.5 2.5a7.5 7.5 0 0 0-2.6 1.5l-2.3-1-2 3.4 2 1.5a7.6 7.6 0 0 0 0 3l-2 1.5 2 3.4 2.3-1a7.5 7.5 0 0 0 2.6 1.5l.5 2.5h4l.5-2.5a7.5 7.5 0 0 0 2.6-1.5l2.3 1 2-3.4z" />
    </svg>
  );
}

/* The brand's four-point sparkle, filled. */
export function SparkleIcon(props: IconProps) {
  return (
    <svg {...base} fill="currentColor" stroke="none" {...props}>
      <path d="M12 2.5c.6 4.6 2.9 6.9 7.5 7.5v.01c-4.6.6-6.9 2.9-7.5 7.5h-.01c-.6-4.6-2.9-6.9-7.5-7.5V10c4.6-.6 6.9-2.9 7.5-7.5z" transform="translate(0 2)" />
    </svg>
  );
}
