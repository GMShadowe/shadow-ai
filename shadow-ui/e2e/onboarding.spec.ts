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
  const routines: Record<string, unknown>[] = [];
  await page.route("**/api/routines", (route) => {
    if (route.request().method() === "POST") routines.push({ ...route.request().postDataJSON(), id: "r1" });
    return route.fulfill(json({ routines: routines.slice(-1), max: 10 }));
  });
  await page.route("**/api/assistants", (route) => route.fulfill(json({ active: "default", assistants: [{ id: "default", name: "Shadow" }] })));
  await page.route("**/api/people", (route) => route.fulfill(json({ people: [] })));
  await page.goto("/");
  return { saved, routines };
}

const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name, exact: true });

test("a quick start is a name and the download, and says what was picked", async ({ page }) => {
  const { saved } = await freshInstall(page);
  await button(page, "Quick start").click();
  await expect(page.getByText("It asks before deleting, sending, or running a")).toBeVisible();
  await button(page, "Continue").click();
  await expect(page.getByRole("heading", { name: "Shadow is yours." })).toBeVisible();
  expect(saved[0]).toMatchObject({ name: "Shadow", model: "default", tone: "friendly" });
  await button(page, "Start chatting").click();
  await expect(page.getByPlaceholder(/Message/)).toBeVisible();
});

test("the thorough setup saves its five answers, and going back keeps them", async ({ page }) => {
  const { saved } = await freshInstall(page);
  await button(page, "Take me through it").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Nova");
  await button(page, "Continue").click();

  await page.getByRole("radio", { name: "Primal" }).hover();
  await expect(page.getByText("Doesn't fit this computer.")).toBeVisible();
  await page.getByRole("radio", { name: "Plus" }).click();
  await button(page, "Continue").click();

  await page.getByRole("radio", { name: "Dry" }).hover();
  await expect(page.getByText("Sleep. Skim the main points")).toBeVisible();
  await expect(page.getByRole("radio", { name: "Friendly" })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("radio", { name: "Dry" }).click();
  await button(page, "Continue").click();

  await page.getByRole("radiogroup").nth(2).getByRole("radio", { name: "Off" }).click();
  await button(page, "Back").click();
  await expect(page.getByRole("radio", { name: "Dry" })).toHaveAttribute("aria-checked", "true");
  await button(page, "Continue").click();
  await button(page, "Continue").click();

  await page.getByRole("switch", { name: "What it notices" }).click();
  await button(page, "Continue").click();
  await button(page, "Skip").click();
  await expect(page.getByRole("heading", { name: "Nova is yours." })).toBeVisible();
  expect(saved[0]).toMatchObject({ name: "Nova", model: "plus", tone: "dry", auto_memory: true, tools: { web_search: "off", write_file: "on", run_command: "ask" } });
});

async function toTheCards(page: Page) {
  const brain = await freshInstall(page);
  await button(page, "Take me through it").click();
  for (let i = 0; i < 5; i++) await button(page, "Continue").click();
  await expect(page.getByRole("heading", { name: "What Shadow can do" })).toBeVisible();
  return brain;
}

test("a card turns over into its setting, saves it, and shows it when turned back", async ({ page }) => {
  const { saved } = await toTheCards(page);
  await button(page, /Your city/).click();
  await page.getByPlaceholder("Ahmedabad").fill("Pune");
  await button(page, "Save").click();
  await expect.poll(() => saved.at(-1)).toEqual({ location: "Pune" });
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(button(page, /Your city.*Pune/)).toBeFocused();
  await expect(button(page, "Continue")).toBeVisible();
});

test("a card closed while it is still turning goes back", async ({ page }) => {
  await toTheCards(page);
  await button(page, /People/).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("the newspaper card makes a daily routine", async ({ page }) => {
  const { routines } = await toTheCards(page);
  await button(page, /The Daily 4B/).click();
  await page.getByLabel("Time").fill("06:30");
  expect(routines).toHaveLength(0);
  await page.getByRole("switch", { name: "Make it every day" }).click();
  await expect.poll(() => routines.at(-1)).toMatchObject({ newspaper: true, time: "06:30", enabled: true, aid: "default" });
});

test("a quick start can turn into the thorough one", async ({ page }) => {
  await freshInstall(page);
  await button(page, "Quick start").click();
  await page.getByRole("textbox", { name: "Name" }).fill("Nova");
  await button(page, "Choose these myself").click();
  await expect(page.getByRole("textbox", { name: "Name" })).toHaveValue("Nova");
  await button(page, "Continue").click();
  await expect(page.getByRole("radio", { name: "Default" })).toBeVisible();
});

test("a failed download can be tried again, now or after skipping it", async ({ page }) => {
  const network = { down: true };
  await freshInstall(page, network);
  await button(page, "Quick start").click();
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

test("moving between screens leaves nothing behind, out of setup and in the app", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await freshInstall(page);
  const settled = () => expect(page.locator("html")).not.toHaveAttribute("data-move");
  await button(page, "Quick start").click();
  await button(page, "Continue").click();
  await button(page, "Start chatting").click();
  await expect(page.getByPlaceholder(/Message/)).toBeVisible();
  await settled();
  await button(page, "Newspaper").click();
  await expect(page.getByPlaceholder(/Message/)).toHaveCount(0);
  await button(page, "Voice mode").click();
  await page.keyboard.press("Escape");
  await settled();
  await button(page, "Newspaper").click();
  await expect(page.getByPlaceholder(/Message/)).toHaveCount(0);
  await settled();
  await page.keyboard.press("Escape");
  await expect(page.getByPlaceholder(/Message/)).toBeVisible();
  await settled();
  expect(errors).toEqual([]);
});
