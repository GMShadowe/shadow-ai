/* Text selected in another app travels inside the message after this mark, so
   the brain answers with no tools, on a re-run or an edit too. Kept in step
   with MARK in shadow-brain/selection.py. */
export const SELECTED = "\n\n[Selected text]\n";

const REPLY = "Write a reply saying ";
const HOLDING_REPLY = `${REPLY}I got this and will get back to them soon.`;

export const ASKS = [
  { label: "Explain", hint: "What it means, simply", ask: "Explain this in simple words." },
  { label: "Rewrite", hint: "Clearer, same meaning", ask: "Rewrite this so it is clearer. Keep the meaning, tone and language." },
  // Started for the user to finish: a small model left to decide says yes to everything.
  { label: "Reply", hint: "Say what to answer", ask: REPLY, finish: true },
  { label: "Summarize", hint: "Only the main points", ask: "Summarize this in a few short points." },
];

export function withSelection(question: string, text: string): string {
  const asked = question.trim();
  return `${asked === REPLY.trim() ? HOLDING_REPLY : asked || ASKS[0].ask}${SELECTED}${text}`;
}

/** The id in "/?ask=<id>", which the Mac's Ask Shadow menu item opens. */
export function askedId(search: string): string | null {
  const id = new URLSearchParams(search).get("ask");
  return id && /^[0-9a-f]{32}$/.test(id) ? id : null;
}
