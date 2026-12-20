import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("every API call waits for one session check, so a browser gets one private workspace", () => {
  const api = read("lib/api.ts");
  assert.ok(api.includes("export function ensureSession"));
  const calls = api.match(/const res = await fetch\(`\$\{baseUrl\}\$\{path\}`/g) ?? [];
  const gated = api.match(/await beforeCall\(baseUrl, path\);\s*\n\s*const res = await fetch\(`\$\{baseUrl\}\$\{path\}`/g) ?? [];
  assert.ok(calls.length > 0);
  assert.equal(gated.length, calls.length, "each API fetch must wait for the session check");
});

test("a saved deal from another workspace is forgotten", () => {
  const ctx = read("lib/deal-context.tsx");
  assert.ok(ctx.includes("items.some((d) => d.deal_id === saved.id)"));
  assert.ok(ctx.includes("setDeal(items.length === 1"));
});
