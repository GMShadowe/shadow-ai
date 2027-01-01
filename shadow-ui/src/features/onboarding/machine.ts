import type { ModelInfo } from "@/types";

export interface Hardware {
  os?: string;
  machine?: string;
  chip?: string;
  cpu_cores?: number;
  ram_total_gb?: number;
  disk_free_gb?: number;
  gpu?: { name: string; vram_gb: number; vendor: string } | null;
  runs_on_cpu?: boolean;
}

/* A built-in tier as setup shows it. Everything here comes from the brain's
   model list, which already knows what fits this computer. */
export interface Tier {
  id: string;
  label: string;
  base: string;
  bytes: number;
  approx: boolean;
  needs: string;
  blurb: string;
  fits: boolean;
  strong: boolean;
}

export const EMBEDDER = { label: "Memory", base: "nomic-embed-text", bytes: 274_302_450, approx: false };
/* Describes a video's frames, so any chat model can answer about a video. */
export const VIDEO_MODEL = { label: "Video", base: "qwen3.5:2b", bytes: 1_900_000_000, approx: true };

export function toTier(m: ModelInfo): Tier {
  return {
    id: m.id,
    label: m.label,
    base: m.model ?? m.id,
    bytes: (m.download_gb ?? 0) * 1e9,
    approx: !!m.download_approx,
    needs: m.needs ?? "",
    blurb: [m.description, m.expect].filter(Boolean).join(" "),
    fits: m.fits ?? m.available,
    strong: !!m.strong,
  };
}

/* The built-in tiers, in the brain's order. */
export function builtInTiers(models: ModelInfo[]): Tier[] {
  return models.filter((m) => !m.custom).map(toTier);
}

/* The brain counts RAM in decimal gigabytes, so a 16 GB Mac reports 17.2.
   People know their machine by the number on the box. */
export function memoryOnTheBox(decimalGb: number): number {
  return Math.round((decimalGb * 1e9) / 2 ** 30);
}

export function formatBytes(bytes: number, approx = false): string {
  const gb = bytes / 1e9;
  const text = gb >= 1 ? `${gb.toFixed(gb >= 10 ? 0 : 1)} GB` : `${Math.round(bytes / 1e6)} MB`;
  return approx ? `about ${text}` : text;
}

/** What was found, in one line: "Apple M5 · 16 GB of memory · 148 GB free". */
export function machineLine(hw: Hardware): string {
  return [
    hw.chip ?? (hw.cpu_cores && `${hw.cpu_cores} cores`),
    hw.gpu && `${hw.gpu.name} ${hw.gpu.vram_gb} GB`,
    hw.ram_total_gb && `${memoryOnTheBox(hw.ram_total_gb)} GB of memory`,
    hw.disk_free_gb && `${Math.round(hw.disk_free_gb)} GB free`,
  ]
    .filter(Boolean)
    .join(" · ");
}
