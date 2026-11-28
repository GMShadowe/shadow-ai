import { expect, it } from "vitest";
import { interleave, issueNumber, pack, tileSize } from "./layout";

it("packs tiles without overlap or gaps on the left", () => {
  const tiles = [
    { key: "brief", width: 2, height: 2 },
    { key: "a", ...tileSize("high") },
    { key: "b", ...tileSize("low") },
    { key: "c", ...tileSize("low") },
    { key: "d", ...tileSize("medium") },
  ];
  const placed = pack(tiles, 4);
  const cells = new Set<string>();
  for (const t of placed)
    for (let y = t.row; y < t.row + t.height; y++)
      for (let x = t.column; x < t.column + t.width; x++) {
        expect(cells.has(`${x},${y}`)).toBe(false);
        cells.add(`${x},${y}`);
      }
  expect(placed.find((t) => t.key === "b")).toMatchObject({ row: 2, column: 0 });
});

it("never makes a tile wider than the page", () => {
  expect(pack([{ key: "a", width: 2, height: 2 }], 1)[0].width).toBe(1);
});

it("spreads the big stories through the page", () => {
  const order = interleave([
    { id: 1, importance: "high" }, { id: 2, importance: "high" },
    { id: 3, importance: "low" }, { id: 4, importance: "low" }, { id: 5, importance: "low" }, { id: 6, importance: "low" },
  ]).map((a) => a.id);
  expect(order.indexOf(2)).toBeGreaterThan(1);
  expect(issueNumber("2026-01-01")).toBe(1);
});
