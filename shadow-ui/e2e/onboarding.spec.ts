import { expect, test, type Page } from "@playwright/test";
import { fakeBrain } from "./brain.ts";
import fixtures from "./brain-fixtures.json" with { type: "json" };

const FITS: Record<string, object> = {
  default: { fits: true, expect: "Answers quickly here.", download_gb: 3.3, needs: "8 GB of memory" },
  plus: { fits: true, expect: "Answers at a steady pace here.", download_gb: 6.6, needs: "16 GB of memory" },
  primal: { fits: false, download_gb: 8, needs: "18 GB of memory" },
};

/** A fresh install. Downloads fail for as long as `network.down`. */
async function freshInstall(page: Page, network = { down: false }) {
  await fakeBrain(page);
  const saved: Record<string, unknown>[] = [];
  let onboarded = false;
  const json = (body: unknown) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  const settings = fixtures["/settings"];
  const fresh = { ...settings, recommended_model: "default", models: settings.models.map((m) => ({ ...m, ...FITS[m.id] })) };

  await page.route("**/api/status", (route) => route.fulfill(json({ ...fixtures["/status"], onboarded })));
  await page.route("**/api/settings", (route) => {
    if (route.request().method() === "PUT") {
      const patch = route.request().postDataJSON();
      saved.push(patch);
      onboarded ||= !!patch.onboarded;
    }
    return route.fulfill(json(fresh));
  });
  await page.route("**/api/models/needed*", (route) => route.fulfill(json({ ollama_up: true, missing: ["qwen3.5:4b", "nomic-embed-text"] })));
  await page.route("**/api/models/pull", (route) => {
    const event = network.down ? { type: "error", message: "The connection dropped." } : { type: "done" };
    return route.fulfill({ status: 200, contentType: "text/event-stream", body: `data: ${JSON.stringify(event)}\n\n` });
  });
  await page.goto("/");
  return saved;
}

const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name, exact: true });

test("a quick start is a name and the download, and says what was picked", async ({ page }) => {
  const saved = await freshInstall(page);
  await button(page, /Quick start/).click();
  await expect(page.getByText("Before deleting, sending, or running a command")).toBeVisible();
  await button(page, "Continue").click();
  await expect(page.getByRole("heading", { name: "Shadow is yours." })).toBeVisible();
  expect(saved[0]).toMatchObject({ name: "Shadow", model: "default", tone: "friendly" });
  await button(page, "Start chatting").click();
  await expect(page.getByPlaceholder(/Message/)).toBeVisible();
});

test("the thorough setup saves what was chosen at each step, and going back keeps it", async ({ page }) => {
  const saved = await freshInstall(page);
  await button(page, /Take me through it/).click();
  await page.getByRole("radio", { name: /Plus/ }).click();
  await button(page, "Continue with Plus").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Nova");
  await button(page, "Continue").click();

  await page.getByRole("radio", { name: "Dry" }).click();
  await expect(page.getByText("Sleep. Skim the main points")).toBeVisible();
  await button(page, "Continue").click();

  await page.getByRole("radiogroup").nth(2).getByRole("radio", { name: "Off" }).click();
  await expect(page.getByText("Never searches or opens pages.")).toBeVisible();
  await button(page, "Back").click();
  await expect(page.getByRole("radio", { name: "Dry" })).toHaveAttribute("aria-checked", "true");
  await button(page, "Continue").click();
  await button(page, "Continue").click();

  await page.getByRole("switch", { name: "Notice things on its own" }).click();
  await button(page, "Finish").click();
  await expect(page.getByRole("heading", { name: "Nova is yours." })).toBeVisible();
  expect(saved[0]).toMatchObject({ name: "Nova", model: "plus", tone: "dry", auto_memory: true, tools: { web_search: "off", write_file: "on", run_command: "ask" } });
});

test("a quick start can turn into the thorough one", async ({ page }) => {
  await freshInstall(page);
  await button(page, /Quick start/).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Nova");
  await button(page, "Choose these myself").click();
  await button(page, /Continue with/).click();
  await expect(page.getByRole("textbox", { name: "Name" })).toHaveValue("Nova");
});

test("a failed download can be tried again, now or after skipping it", async ({ page }) => {
  const network = { down: true };
  await freshInstall(page, network);
  await button(page, /Quick start/).click();
  await button(page, "Continue").click();
  await expect(page.getByText("The connection dropped.")).toBeVisible();
  await button(page, "Skip for now").click();
  await expect(page.getByText("isn't downloaded, so Shadow can't reply yet")).toBeVisible();
  await button(page, "Try the download again").click();
  await expect(page.getByText("The connection dropped.")).toBeVisible();
  network.down = false;
  await button(page, "Try again").click();
  await expect(page.getByRole("heading", { name: "Shadow is yours." })).toBeVisible();
});
