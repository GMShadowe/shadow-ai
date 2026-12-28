/* In place of window.confirm, which the desktop app's Mac window doesn't show
   and answers "no" to. The question starts with the verb the button gets. */
export function confirmed(question: string): Promise<boolean> {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.className = 
      "animate-pop m-auto w-[min(360px,calc(100vw-2rem))] rounded-2xl border border-line bg-menu p-5 text-ink shadow-2xl backdrop:bg-black/50";
    dialog.setAttribute("role", "alertdialog");

    const text = document.createElement("p");
    text.id = "confirm-question";
    text.className = "text-[14px] leading-relaxed";
    text.textContent = question;
    dialog.setAttribute("aria-labelledby", text.id);

    const button = (label: string, value: string, tone: string) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.className = `rounded-md border px-3.5 py-1.5 text-[13px] transition-[background-color,border-color,scale] duration-150 active:scale-[0.96] ${tone}`;
      b.onclick = () => dialog.close(value);
      return b;
    };
    const cancel = button("Cancel", "", "border-line text-ink/85 hover:border-ink/25");
    const go = button(question.split(" ")[0], "yes", "border-danger/40 text-danger hover:bg-danger/10");

    const row = document.createElement("div");
    row.className = "mt-5 flex justify-end gap-2";
    row.append(cancel, go);
    dialog.append(text, row);

    // The dialogs underneath listen on the document: Escape and a click here are not for them.
    for (const type of ["keydown", "mousedown", "pointerdown"]) dialog.addEventListener(type, (e) => e.stopPropagation());
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(dialog.returnValue === "yes");
    });

    document.body.append(dialog);
    dialog.showModal();
    cancel.focus();
  });
}
