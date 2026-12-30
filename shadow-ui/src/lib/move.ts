import { flushSync } from "react-dom";

/* Moving from one whole screen to another. The browser holds the old screen
   as a picture while React draws the new one, then styles/moves.css animates
   between them. `kind` names the animation. Without support for it (macOS 14
   and older) the change simply happens. */
export type Move = "next" | "back" | "enter" | "in" | "out" | "voice" | "voice-out" | "paper" | "paper-out";

let latest = 0;
let changing = false;

export async function move(kind: Move, change: () => unknown, load?: () => Promise<unknown>) {
  // Part of a bigger move, like going home from the assistants page while the newspaper was open.
  if (changing) {
    change();
    return;
  }
  // A screen still downloading would be photographed empty. If it can't load, showing it says why.
  await load?.().catch(() => {});
  if (!document.startViewTransition) {
    change();
    return;
  }
  const mine = ++latest;
  document.documentElement.dataset.move = kind;
  const transition = document.startViewTransition(async () => {
    let result: unknown;
    changing = true;
    try {
      flushSync(() => {
        result = change();
      });
    } finally {
      changing = false;
    }
    await result;
    // Lazy screens and changes made after an await reach the page a moment later.
    await new Promise((done) => setTimeout(done, 32));
  });
  // Rejects when a newer move replaces this one, which is fine.
  transition.ready.catch(() => {});
  // The change itself failing still has to be seen.
  await transition.updateCallbackDone.catch(console.error);
  await transition.finished.catch(() => {});
  if (mine === latest) delete document.documentElement.dataset.move;
}
