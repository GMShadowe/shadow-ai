import type { SVGProps } from "react";

export type IconProps = SVGProps<SVGSVGElement>;

/* 1.75 rather than 2: the icons sit beside 13-14px text at weight 400-500,
   and a 2px stroke read heavier than the words next to it. */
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

export function PaperclipIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
    </svg>
  );
}

export function ChevronIcon(props: IconProps) {
  return (
    <svg {...base} width={14} height={14} {...props}>
      <path d="M6 9l6 6 6-6" />
    </svg>
  );
}

export function ArrowUpIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 19V5M5 12l7-7 7 7" />
    </svg>
  );
}

export function SlidersIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" />
    </svg>
  );
}

export function ArrowLeftIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M19 12H5M12 19l-7-7 7-7" />
    </svg>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M18 6L6 18M6 6l12 12" />
    </svg>
  );
}

export function PencilIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 20h9M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
    </svg>
  );
}

export function TrashIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
    </svg>
  );
}

export function IncognitoIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M2 11h20" />
      <path d="M5 11l2-6h10l2 6" />
      <circle cx="7" cy="16" r="3" />
      <circle cx="17" cy="16" r="3" />
      <path d="M10 16h4" />
    </svg>
  );
}

export function PinIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 17v5" />
      <path d="M9 3h6l-1 6 3 3v2H7v-2l3-3-1-6Z" />
    </svg>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 5v14M5 12h14" />
    </svg>
  );
}

export function CopyIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="9" y="9" width="13" height="13" rx="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </svg>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M20 6L9 17l-5-5" />
    </svg>
  );
}

export function StopIcon(props: IconProps) {
  return (
    <svg {...base} fill="currentColor" stroke="none" {...props}>
      <rect x="6" y="6" width="12" height="12" rx="2" />
    </svg>
  );
}

export function SidebarIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <path d="M9 3v18" />
    </svg>
  );
}

/* Message actions */
export function RefreshIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M20.5 12a8.5 8.5 0 1 1-2.6-6.1" />
      <path d="M20.5 4.5v4h-4" />
    </svg>
  );
}

/* A thumb, drawn once. Dislike is the same shape flipped, so the pair can
   never drift apart. */
const THUMB = (
  <>
    <path d="M7 10v10H4.5A1.5 1.5 0 0 1 3 18.5v-7A1.5 1.5 0 0 1 4.5 10z" />
    <path d="M7 10l4.2-6.4a1.8 1.8 0 0 1 3.3 1V8.5h3.6a2 2 0 0 1 1.95 2.45l-1.3 6A2 2 0 0 1 16.6 20H7" />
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

/* Settings icons.

   One family with the rest of the app: the same 24x24 box, the same 2px
   stroke, round caps, no fills. Each one is two or three strokes, because
   anything finer turns to mush at 15px — so where a dot is needed it is a
   zero-length stroke ("h.01") rather than a filled circle, which keeps the
   weight identical to every other icon here. */

export function GeneralIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <path d="M7.5 10.5l2.5 2-2.5 2" />
      <path d="M13 14.5h4" />
    </svg>
  );
}

export function PersonalityIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 7a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-6l-7 4V7z" />
      <path d="M9 9.5v3M15 9.5v3" />
    </svg>
  );
}

export function MemoryIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 7h10M4 12h16M4 17h7" />
      <path d="M18.5 7h.01" />
    </svg>
  );
}

export function ToolsIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="2" />
    </svg>
  );
}

export function PrivacyIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="4" y="10" width="16" height="10" rx="3" />
      <path d="M8 10V7.5a4 4 0 0 1 8 0V10" />
    </svg>
  );
}

export function AppearanceIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
          <path d="M20 4L9 15" />
          <path d="M8.5 13.5a3.5 3.5 0 0 0-3.5 3.5c0 1-.5 2-1.5 2.5 1.5 1 4 .5 5-1a3.5 3.5 0 0 0 0-5z" />
        </svg>
  );
}

export function BrainIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="7.5" y="7.5" width="9" height="9" rx="2.5" />
      <path d="M12 3.5v4M12 16.5v4M3.5 12h4M16.5 12h4" />
    </svg>
  );
}

export function DataIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3.5" y="4.5" width="17" height="6" rx="2.5" />
      <rect x="3.5" y="13.5" width="17" height="6" rx="2.5" />
      <path d="M7.5 7.5h.01M7.5 16.5h.01" />
    </svg>
  );
}

export function AboutIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 11.5v4.5" />
      <path d="M12 8h.01" />
    </svg>
  );
}

export function SkillsIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M6 3.5h8l4.5 4.5v12H6z" />
      <path d="M9.5 13l2 2 4-4" />
    </svg>
  );
}

export function OutboundIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M19 14v4a2.5 2.5 0 0 1-2.5 2.5h-10A2.5 2.5 0 0 1 4 18V7.5A2.5 2.5 0 0 1 6.5 5H11" />
      <path d="M15 4h5v5" />
      <path d="M20 4l-8 8" />
    </svg>
  );
}

export function DownloadIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 4v10" />
      <path d="M8 10.5l4 4 4-4" />
      <path d="M5 20h14" />
    </svg>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="M15.5 15.5L20 20" />
    </svg>
  );
}

/* Voice mode */
export function SpeakerIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z" />
      <path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11" />
    </svg>
  );
}

export function SpeakerOffIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z" />
      <path d="m16 9.5 5 5M21 9.5l-5 5" />
    </svg>
  );
}

export function MicIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 3.5a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0v-5a3 3 0 0 1 3-3z" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0" />
      <path d="M12 18v2.5M8.5 20.5h7" />
    </svg>
  );
}

export function HistoryIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1" />
      <path d="M3.5 4.5v4h4" />
      <path d="M12 8v4.4l3 1.8" />
    </svg>
  );
}

export function ListIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M9 6.5h11M9 12h11M9 17.5h7" />
      <path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" />
    </svg>
  );
}

/* Plan mode: a checklist, two steps ticked. */
export function PlanIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="m3.5 6.5 1.5 1.5 3-3" />
      <path d="m3.5 12.5 1.5 1.5 3-3" />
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

export function QuizIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.3" />
      <path d="M12 17h.01" />
    </svg>
  );
}

export function ChartIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 19.5h16" />
      <path d="M6.5 19.5v-6M11 19.5V8M15.5 19.5v-8.5M20 19.5V5.5" />
    </svg>
  );
}

export function ImageIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
      <circle cx="9" cy="10" r="1.6" />
      <path d="M4.5 17.5l4.6-4.3a2 2 0 0 1 2.7 0l4.4 4.1M14.5 14.3l1.6-1.5a2 2 0 0 1 2.7 0l1.7 1.6" />
    </svg>
  );
}

/* An assistant. A head and shoulders, two strokes, because at 15px a
   detailed figure turns to mud. */
export function AssistantIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 20a7 7 0 0 1 14 0" />
    </svg>
  );
}

/* The switcher's up/down chevron pair, for a control that opens a list of
   things to swap between rather than a menu of actions. */
export function SwapIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M7 9l5-5 5 5" />
      <path d="M17 15l-5 5-5-5" />
    </svg>
  );
}

export function TerminalIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="m7.5 10.5 2.5 2-2.5 2" />
      <path d="M13 14.5h4" />
    </svg>
  );
}

/* New chat: a page with a pen across its corner. */
export function ComposeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M11 4.5H6.5a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V13" />
      <path d="M17.6 3.9a1.9 1.9 0 0 1 2.7 2.7L13 13.9l-3.5.8.8-3.5z" />
    </svg>
  );
}

/* Web access: on when the brain may reach the internet. */
export function GlobeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M3.5 12h17M12 3.5c2.4 2.4 3.5 5.3 3.5 8.5s-1.1 6.1-3.5 8.5c-2.4-2.4-3.5-5.3-3.5-8.5s1.1-6.1 3.5-8.5z" />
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

export function HelpIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M9.6 9.4a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.7" />
      <path d="M12 17h.01" />
    </svg>
  );
}

export function ArrowUpRightIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M7 17 17 7M8.5 7H17v8.5" />
    </svg>
  );
}

/* The spark pinwheel: five tall sparks at one angle to an open centre. The
   brand mark, so it is filled where the icons are drawn in strokes; the paths
   are shadow-web's (components/brand.tsx). */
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
      <path d="M20 12a7.5 7.5 0 0 1-11 6.6L4.5 20l1.4-4.5A7.5 7.5 0 1 1 20 12z" />
    </svg>
  );
}

export function CodeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="m8.5 8-4 4 4 4M15.5 8l4 4-4 4" />
    </svg>
  );
}

export function FolderIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M3.5 7.5a2 2 0 0 1 2-2h3.6l2 2.2h7.4a2 2 0 0 1 2 2v7.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z" />
    </svg>
  );
}

export function WrapIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 6.5h16M4 12h12.5a3 3 0 0 1 0 6H13" />
      <path d="m15 16-2 2 2 2M4 17.5h5" />
    </svg>
  );
}

export function ArrowRightIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}

export function EyeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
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

/* The voice-mode button: a short waveform. */
export function WaveIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4" />
    </svg>
  );
}

export function ArrowDownIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 5v14M5 12l7 7 7-7" />
    </svg>
  );
}

export function ShareIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M12 15V3.5M7.5 8 12 3.5 16.5 8" />
      <path d="M5 12.5V18a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5.5" />
    </svg>
  );
}

export function HomeIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5H15v-5.5H9v5.5H5.5A1.5 1.5 0 0 1 4 19z" />
    </svg>
  );
}

export function CalendarIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="5" width="18" height="16" rx="2" />
      <path d="M3 10h18M8 3v4M16 3v4" />
      <path d="M8 14h.01M12 14h.01M16 14h.01M8 17.5h.01M12 17.5h.01" />
    </svg>
  );
}

export function NewspaperIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <path d="M4 5h13v13a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2z" />
      <path d="M17 9h3v9a2 2 0 0 1-4 0" />
      <path d="M8 9h5M8 13h5M8 16h3" />
    </svg>
  );
}

export function MailIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <path d="m3.5 6.5 8.5 6.5 8.5-6.5" />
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
      <path d="M13.5 3.5H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9z" />
      <path d="M13.5 3.5V9H19" />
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

/* Deep search: a magnifier with a spark in it. */
export function DeepSearchIcon(props: IconProps) {
  return (
    <svg {...base} {...props}>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m20 20-4.8-4.8" />
      <path d="M10.5 7.5v6M7.5 10.5h6" />
    </svg>
  );
}
