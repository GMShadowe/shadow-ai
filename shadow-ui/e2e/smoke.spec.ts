import { expect, test } from "@playwright/test";
import { fakeBrain } from "./brain.ts";

test("a message streams a reply into the chat", async ({ page }) => {
  const brain = await fakeBrain(page);
  await page.goto("/");

  await page.getByLabel("Message").fill("hello shadow");
  await page.keyboard.press("Enter");

  await expect(page.getByText("You said: hello shadow")).toBeVisible();
  expect(brain.sent).toHaveLength(1);
  expect(brain.sent[0]).toMatchObject({ message: "hello shadow", skill: null });
});

test("stop ends a reply that is still coming", async ({ page }) => {
  const brain = await fakeBrain(page);
  await page.goto("/");
  brain.holdNextReply();

  await page.getByLabel("Message").fill("write me a long essay");
  await page.keyboard.press("Enter");
  const stop = page.getByRole("button", { name: "Stop the reply" });
  await expect(stop).toBeVisible();

  await stop.click();

  await expect.poll(() => brain.stops).toBe(1);
  await expect(page.getByText("Stopped", { exact: true })).toBeVisible();
  await expect(stop).toBeHidden();
});

test("an added skill is reviewed before its first message goes out", async ({ page }) => {
  const brain = await fakeBrain(page);
  await page.goto("/");

  await page.getByLabel("Message").fill("/pdf-helper summarise report.pdf");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Enter");

  const review = page.getByRole("dialog", { name: /Review \/pdf-helper/ });
  await expect(review).toBeVisible();
  await expect(review).toContainText("file: pdf.md");
  await expect(review).toContainText("read_file");
  await expect(review).toContainText("scripts/extract.py");
  expect(brain.sent).toHaveLength(0);

  await review.getByRole("button", { name: "Cancel" }).click();
  await expect(review).toBeHidden();
  expect(brain.sent).toHaveLength(0);

  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Use this skill" }).click();
  await expect(page.getByText("You said: summarise report.pdf")).toBeVisible();
  expect(brain.approved).toEqual(["pdf-helper"]);
  expect(brain.sent[0]).toMatchObject({ skill: "pdf-helper", message: "summarise report.pdf" });
});

test("a skill can be sent on its own", async ({ page }) => {
  const brain = await fakeBrain(page);
  await page.goto("/");

  await page.getByLabel("Message").fill("/summarize");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Enter");

  await expect.poll(() => brain.sent.length).toBe(1);
  expect(brain.sent[0]).toMatchObject({ skill: "summarize", message: "/summarize" });
});

test("the sidebar can be kept open or closed, and remembers it", async ({ page }) => {
  await fakeBrain(page);
  await page.goto("/");
  const sidebar = page.getByRole("complementary", { name: "Sidebar" });
  const startedOpen = (await sidebar.getAttribute("data-expanded")) === "true";

  await page.getByRole("button", { name: startedOpen ? "Close sidebar" : "Keep sidebar open" }).click();
  await page.mouse.move(900, 400);
  await expect(sidebar).toHaveAttribute("data-expanded", String(!startedOpen));

  await page.reload();
  await page.mouse.move(900, 400);
  await expect(sidebar).toHaveAttribute("data-expanded", String(!startedOpen));
});

test("text selected in another app is asked about from the page it opens", async ({ page }) => {
  const brain = await fakeBrain(page);
  const id = "a1".repeat(16);
  await page.route(`**/api/selection/${id}`, (route) => route.fulfill({ json: { text: "Meet at noon.", cut: false } }));
  await page.goto(`/?ask=${id}`);

  await expect(page.getByText("Meet at noon.")).toBeVisible();
  await expect(page).toHaveURL("/");
  await page.getByRole("button", { name: /^Reply/ }).click();
  await expect(page.locator("textarea")).toBeFocused();
  await page.keyboard.type("yes, see you there");
  await page.keyboard.press("Enter");

  await expect.poll(() => brain.sent.length).toBe(1);
  expect(brain.sent[0].message).toBe("Write a reply saying yes, see you there\n\n[Selected text]\nMeet at noon.");
  await expect(page.getByLabel("Selected text", { exact: true })).toBeHidden();
});

test("a file is attached, sent as its path, and shown as a chip", async ({ page }) => {
  const brain = await fakeBrain(page);
  await page.route("**/api/files?*", (route) => route.fulfill({ json: { path: "Attachments/essay.docx", bytes: 4 } }));
  await page.goto("/");

  await page.getByLabel("Files to attach").setInputFiles({ name: "essay.docx", mimeType: "", buffer: Buffer.from("word") });
  await expect(page.getByRole("button", { name: "Remove essay.docx" })).toBeVisible();
  await page.getByLabel("Message").fill("summarise this");
  await page.keyboard.press("Enter");

  await expect.poll(() => brain.sent.length).toBe(1);
  expect(brain.sent[0].files).toEqual(["Attachments/essay.docx"]);
  await expect(page.getByRole("button", { name: "Remove essay.docx" })).toBeHidden();
});

test("a reply's file changes are shown, and undone", async ({ page }) => {
  await fakeBrain(page);
  const tools = [{ name: "edit_file", args: { path: "a.py" }, result: "Edited a.py: replaced 1 occurrence." }];
  await page.route("**/api/conversations", (r) => r.fulfill({ json: [{ id: "c1", title: "Fix the bug", updated_at: new Date().toISOString() }] }));
  await page.route("**/api/conversations/c1", (r) =>
    r.fulfill({ json: { id: "c1", title: "Fix the bug", running: false, messages: [
      { id: "u1", role: "user", content: "fix it" },
      { id: "a1", role: "assistant", content: "Fixed.", tools, workspace: "/w" },
    ] } }),
  );
  await page.route("**/api/files/info?*", (r) => r.fulfill({ json: { path: "a.py", name: "a.py", kind: "Python file", folder: false, files: 1, bytes: 9 } }));
  await page.route("**/api/messages/a1/changes", (r) =>
    r.fulfill({ json: { undone: false, blocked: null, total: 1, files: [{ path: "a.py", status: "edited", was: null, added: 1, removed: 1, lines: ["@@ -1 +1 @@", "-x = 1", "+x = 5"], cut: 0 }] } }),
  );
  await page.route("**/api/messages/a1/undo", (r) => r.fulfill({ json: { undone: ["a.py"] } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Fix the bug", exact: true }).first().click();

  const card = page.getByRole("region", { name: "File changes" });
  await card.getByRole("button", { name: /a\.py/ }).click();
  await expect(card.getByText("+x = 5")).toBeVisible();
  await card.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText(/^Undone\./)).toBeVisible();
  await expect(card).toBeHidden();
});

test("missed quiz questions come back on the empty screen", async ({ page }) => {
  await fakeBrain(page);
  const q = { id: "q1", question: "2 + 2?", options: ["3", "4"], answer: 1, explain: "Two pairs.", source: "ch3.pdf" };
  await page.route("**/api/review", (r) => r.fulfill({ json: { due: [q], waiting: 0 } }));
  await page.route("**/api/review/q1", (r) => r.fulfill({ json: { right: true, next: 3 } }));
  await page.goto("/");

  const card = page.getByRole("region", { name: "Questions to go over" });
  await card.getByRole("button", { name: "Start" }).click();
  await card.getByRole("button", { name: /4/ }).click();
  await expect(card.getByText("Comes back in 3 days.")).toBeVisible();
  await card.getByRole("button", { name: "Done" }).click();
  await expect(card).toBeHidden();
});

test("a job too big for the model is handed to a stronger one", async ({ page }) => {
  await fakeBrain(page);
  const asked: unknown[] = [];
  const to = { tier: "primal", label: "Primal", model: "gemma4:12b", installed: true, download_gb: 7.6, host: null };
  await page.route("**/api/conversations", (r) => r.fulfill({ json: [{ id: "c1", title: "Shop app", updated_at: new Date().toISOString() }] }));
  await page.route("**/api/conversations/c1", (r) =>
    r.fulfill({ json: { id: "c1", title: "Shop app", running: false, messages: [
      { id: "u1", role: "user", content: "build me a full shop app" },
      { id: "a1", role: "assistant", content: "That's too big for me. Want me to start with the product page?", tools: [], handoff: { reason: "big", to } },
    ] } }),
  );
  await page.route("**/api/chat/regenerate", (r) => {
    asked.push(r.request().postDataJSON().model);
    return r.fulfill({ status: 200, contentType: "text/event-stream", body: "" });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Shop app", exact: true }).first().click();

  const card = page.getByRole("region", { name: "A stronger model" });
  await card.getByRole("button", { name: "Try with Primal" }).click();
  await expect.poll(() => asked).toEqual(["primal"]);
});

test("a command that deletes can't be always allowed", async ({ page }) => {
  await fakeBrain(page);
  const card = { kind: "permission", id: "p1", name: "run_command", args: { command: "rm -r photos" }, once: true, decision: null,
    preview: "This deletes 214 files: photos. It can only change files inside your workspace. The workspace is copied first, so Undo can put its files back." };
  await page.route("**/api/conversations", (r) => r.fulfill({ json: [{ id: "c1", title: "Tidy up", updated_at: new Date().toISOString() }] }));
  await page.route("**/api/conversations/c1", (r) =>
    r.fulfill({ json: { id: "c1", title: "Tidy up", running: false, messages: [
      { id: "u1", role: "user", content: "delete the photos folder" }, { id: "a1", role: "assistant", content: "", tools: [card] },
    ] } }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Tidy up", exact: true }).first().click();

  await expect(page.getByText("This deletes 214 files: photos.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Allow", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Always allow/ })).toBeHidden();
});

test("a delete is asked about in the page, and only its button says yes", async ({ page }) => {
  await page.goto("/");
  const ask = () =>
    page.evaluate(async (module) => {
      const { confirmed } = await import(/* @vite-ignore */ module);
      return confirmed("Delete this chat? This can't be undone.");
    }, "/src/lib/confirm.ts");
  const box = page.getByRole("alertdialog", { name: /Delete this chat/ });

  const dismissed = ask();
  await expect(box.getByRole("button", { name: "Cancel" })).toBeFocused();
  await page.keyboard.press("Escape");
  expect(await dismissed).toBe(false);
  await expect(box).toHaveCount(0);

  const agreed = ask();
  await box.getByRole("button", { name: "Delete" }).click();
  expect(await agreed).toBe(true);
});
