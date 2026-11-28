import { describe, expect, it } from "vitest";
import { parseResults, searchLabel } from "./searchParse";

const GROUPED = `Results for "IT colleges Ahmedabad fees":
1. Top IT colleges
   https://example.com/ahmedabad
   LDCE, fees ₹6,000

Results for "EUR INR rate":
1. Euro to rupee
   https://example.com/rate
   1 EUR = 103 INR`;

describe("several searches in one call", () => {
  it("reads every result and keeps headers out of the snippets", () => {
    const items = parseResults(GROUPED);
    expect(items?.map((i) => i.url)).toEqual(["https://example.com/ahmedabad", "https://example.com/rate"]);
    expect(items?.[0].snippet).toBe("LDCE, fees ₹6,000");
  });

  it("labels the call with every query", () => {
    expect(searchLabel({ queries: ["IT colleges Ahmedabad fees", "EUR INR rate"] })).toBe(
      "IT colleges Ahmedabad fees · EUR INR rate",
    );
    expect(searchLabel({ query: "rust latest" })).toBe("rust latest");
    expect(searchLabel(undefined)).toBeUndefined();
  });
});
