import test from "node:test";
import assert from "node:assert/strict";

test("a list of named entries is shown as a short summary, never raw JSON", async () => {
  const { valueText } = await import("../components/facts/labels.ts");
  const raw = JSON.stringify([
    { name: "FUND ONE", shares: "10" },
    { name: "FUND TWO", shares: "20" },
    { name: "FUND THREE", shares: "30" },
    { name: "FUND FOUR", shares: "40" },
  ]);
  const shown = valueText(raw);
  assert.ok(!shown.includes("{"), shown);
  assert.ok(shown.startsWith("4 entries: FUND ONE, FUND TWO, FUND THREE"), shown);
  assert.ok(shown.includes("1 more"), shown);
});

test("plain values and malformed JSON pass through unchanged", async () => {
  const { valueText } = await import("../components/facts/labels.ts");
  assert.equal(valueText("700.00"), "700.00");
  assert.equal(valueText("[not json"), "[not json");
  assert.equal(valueText('["a","b"]'), "2 entries: a, b");
  assert.equal(valueText("[]"), "No entries");
});
