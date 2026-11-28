/* The bento grid, ported from The Daily 4B: tiles sized by how important a
   story is, packed left to right, top to bottom, with no gaps left behind. */

export interface Tile {
  key: string;
  width: number;
  height: number;
}

export interface Placed extends Tile {
  row: number;
  column: number;
}

export function tileSize(importance: string): { width: number; height: number } {
  if (importance === "high") return { width: 2, height: 2 };
  if (importance === "medium") return { width: 2, height: 1 };
  return { width: 1, height: 1 };
}

export function pack(items: Tile[], columns: number): Placed[] {
  const taken: boolean[][] = [];
  const free = (row: number, column: number, width: number, height: number) => {
    if (column + width > columns) return false;
    for (let y = row; y < row + height; y++) for (let x = column; x < column + width; x++) if (taken[y]?.[x]) return false;
    return true;
  };
  const placed = items.map((item) => {
    const width = Math.min(item.width, columns);
    for (let row = 0; ; row++) {
      for (let column = 0; column < columns; column++) {
        if (free(row, column, width, item.height)) {
          for (let y = row; y < row + item.height; y++) {
            taken[y] ??= [];
            for (let x = column; x < column + width; x++) taken[y][x] = true;
          }
          return { ...item, width, row, column };
        }
      }
    }
  });
  return placed.sort((a, b) => a.row - b.row || a.column - b.column);
}

/* Big, medium and small stories spread through the page instead of the big
   ones all landing at the top. */
export function interleave<T extends { importance: string }>(list: T[]): T[] {
  const groups: Record<string, T[]> = { high: [], medium: [], low: [] };
  for (const item of list) (groups[item.importance] ?? groups.low).push(item);
  return Object.values(groups)
    .flatMap((group) => group.map((item, i) => ({ item, pos: (i + 0.5) / group.length })))
    .sort((a, b) => a.pos - b.pos)
    .map(({ item }) => item);
}

export const SECTIONS: Record<string, string> = {
  world: "World", local: "Local", business: "Business", tech: "Technology", science: "Science",
  health: "Health", climate: "Climate", culture: "Culture", sports: "Sports",
};

export function section(key: string): string {
  return SECTIONS[key] ?? key.charAt(0).toUpperCase() + key.slice(1);
}

export function issueNumber(date: string): number {
  const d = new Date(`${date}T00:00:00`);
  return Math.floor((d.getTime() - new Date(d.getFullYear(), 0, 1).getTime()) / 86_400_000) + 1;
}
