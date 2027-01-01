import { useState } from "react";

/* The class that makes a sliding thumb lean toward its new place: anchored on
   the side it leaves, replayed on every change (see .stretch-a in effects.css). */
export function useStretch(index: number) {
  const [last, setLast] = useState(index);
  const [move, setMove] = useState({ dir: 0, n: 0 });
  if (index !== last) {
    setLast(index);
    setMove({ dir: Math.sign(index - last), n: move.n + 1 });
  }
  if (!move.dir) return "";
  return `${move.dir > 0 ? "origin-left" : "origin-right"} ${move.n % 2 ? "stretch-a" : "stretch-b"}`;
}
