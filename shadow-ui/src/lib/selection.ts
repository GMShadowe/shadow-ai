/* Text selected in another app travels inside the message after this mark, so
   the brain answers with no tools, on a re-run or an edit too. Kept in step
   with MARK in shadow-brain/selection.py. */
export const SELECTED = "\n\n[Selected text]\n";

export const ASKS = [
  { label: "Explain", hint: "What it means, simply", ask: "Explain this in simple words." },
  { label: "Rewrite", hint: "Clearer, same meaning", ask: "Rewrite this so it is clearer. Keep the meaning, tone and language." },
  { label: "Reply", hint: "A reply you can paste", ask: "Write a reply to this that I can send." },
  { label: "Summarize", hint: "Only the main points", ask: "Summarize this in a few short points." },
];

export function withSelection(question: string, text: string): string {
  return `${question.trim() || ASKS[0].ask}${SELECTED}${text}`;
}

/** The id in "/?ask=<id>", which the Mac's Ask Shadow menu item opens. */
export function askedId(search: string): string | null {
  const id = new URLSearchParams(search).get("ask");
  return id && /^[0-9a-f]{32}$/.test(id) ? id : null;
}
