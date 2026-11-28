import { expect, it } from "vitest";
import { planOf, planSummary } from "./planList";

it("reads the plan the model sent and says what's next", () => {
  const plan = planOf({ steps: ["make folder", "write app.js", "run it"], done: 1 });
  expect(plan).toEqual({ steps: ["make folder", "write app.js", "run it"], done: 1 });
  expect(planSummary(plan!)).toBe("1/3 done · next: write app.js");
  expect(planSummary(planOf({ steps: "1. a\n2. b", done: 7 })!)).toBe("2/2 done");
  expect(planOf({ steps: ["one"] })).toBeNull();
});
