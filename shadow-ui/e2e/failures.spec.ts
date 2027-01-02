import { expect, test, type Page } from "@playwright/test";
import { fakeBrain } from "./brain.ts";

async function openFeedback(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Send feedback" }).click();
  return page.getByRole("dialog", { name: "Send feedback" });
}

test("feedback says it leaves the computer, and sends exactly what it shows", async ({ page }) => {
  await fakeBrain(page);
  const sent: unknown[] = [];
  await page.route("**/api/feedback/send", (r) => {
    sent.push(r.request().postDataJSON());
    return r.fulfill({ json: { ok: true } });
  });
  const form = await openFeedback(page);
  await expect(form).toContainText("This leaves your computer.");
  await expect(form).toContainText("forms.shdw.co.in");
  await expect(form.getByRole("button", { name: "Send", exact: true })).toBeDisabled();

  await form.getByLabel("Your feedback").fill("It froze");
  await form.getByRole("button", { name: "See exactly what is sent" }).click();
  const shown = form.getByLabel("Exactly what is sent");
  await expect(shown).toContainText("POST https://forms.shdw.co.in/feedback-ai");
  const body = async () => JSON.parse((await shown.innerText()).split("\n\n").slice(1).join("\n\n"));
  expect(await body()).toEqual({ kind: "problem", message: "It froze" });

  await form.getByRole("checkbox", { name: "Send log data too" }).click();
  const promised = await body();
  expect(promised.log).toContain("all fine");
  expect(sent).toEqual([]);

  await form.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText("Sent. Thank you.")).toBeVisible();
  expect(sent).toEqual([promised]);
});

test("feedback that couldn't be sent says so and keeps the words", async ({ page }) => {
  await fakeBrain(page);
  await page.route("**/api/feedback/send", (r) => r.fulfill({ status: 502, json: { detail: "This wasn't sent: it answered 530." } }));
  const form = await openFeedback(page);
  await form.getByLabel("Your feedback").fill("It froze");
  await form.getByRole("button", { name: "Send", exact: true }).click();
  await expect(form.getByRole("alert")).toContainText("wasn't sent");
  await page.keyboard.press("Escape");
  await expect(form).toBeHidden();
  await page.getByRole("button", { name: "Send feedback" }).click();
  await expect(form.getByLabel("Your feedback")).toHaveValue("It froze");
});

test("a brain that dies mid-reply is explained, and the message can be tried again", async ({ page }) => {
  await fakeBrain(page);
  await page.goto("/");
  await page.route("**/api/chat/stream", (r) => r.abort());
  await page.getByLabel("Message").fill("hello");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toContainText("brain stopped answering");

  let again = 0;
  await page.route("**/api/chat/regenerate", (r) => {
    again += 1;
    return r.fulfill({ contentType: "text/event-stream", body: "" });
  });
  await page.getByRole("button", { name: "Try again" }).click();
  await expect.poll(() => again).toBe(1);
});

test("the button that fixes a failure stays after the chat is read again", async ({ page }) => {
  await fakeBrain(page);
  const message = "The model qwen3.5:4b isn't downloaded yet.";
  await page.goto("/");
  await page.route("**/api/chat/stream", (r) =>
    r.fulfill({ contentType: "text/event-stream", body: `data: ${JSON.stringify({ type: "error", kind: "model_missing", action: "pull", model: "qwen3.5:4b", message })}\n\n` }),
  );
  const read = page.waitForResponse((r) => /\/api\/conversations\/[^/]+$/.test(r.url()));
  await page.route(/\/api\/conversations\/[^/]+$/, (r) =>
    r.fulfill({ json: { id: "c", title: "hello", running: false, messages: [{ id: "u", role: "user", content: "hello" }, { id: "e", role: "error", content: message }] } }),
  );
  await page.getByLabel("Message").fill("hello");
  await page.keyboard.press("Enter");
  await read;
  await page.waitForTimeout(200);
  await expect(page.getByRole("button", { name: "Download qwen3.5:4b" })).toBeVisible();
});

test("one message that can't be drawn leaves the rest of the chat, and is logged", async ({ page }) => {
  await fakeBrain(page);
  await page.route("**/api/conversations", (r) => r.fulfill({ json: [{ id: "c1", title: "Odd one", updated_at: new Date().toISOString() }] }));
  await page.route("**/api/conversations/c1", (r) =>
    r.fulfill({ json: { id: "c1", title: "Odd one", running: false, messages: [
      { id: "u1", role: "user", content: "first" },
      { id: "a1", role: "assistant", content: "the broken one", tools: [], route: "chat", skill: { not: "a name" } },
      { id: "u2", role: "user", content: "still here" },
    ] } }),
  );
  const logged = page.waitForRequest("**/api/window-error");
  await page.goto("/");
  await page.getByRole("button", { name: "Odd one", exact: true }).click();
  await expect(page.getByText("here is its plain text")).toBeVisible();
  await expect(page.getByText("the broken one")).toBeVisible();
  await expect(page.getByText("still here")).toBeVisible();
  await logged;
});

test("a screen that breaks offers a way on, not an empty window", async ({ page }) => {
  await fakeBrain(page);
  await page.route("**/api/status", async (r) => r.fulfill({ json: { onboarded: true, models: [null] } }));
  await page.goto("/");
  await expect(page.getByText("This screen broke")).toBeVisible();
  await expect(page.getByRole("button", { name: "Reload Shadow" })).toBeVisible();
  await page.getByRole("button", { name: "Send feedback" }).click();
  await expect(page.getByLabel("Your feedback")).toHaveValue(/A screen broke/);
});
