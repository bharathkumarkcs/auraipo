import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const page = fs.readFileSync(path.join(root, "app/page.tsx"), "utf8");
const data = fs.readFileSync(path.join(root, "lib/landing-data.ts"), "utf8");

test("landing has every required section and the original disclaimer", () => {
  for (const heading of ["The problem", "How it works", "Why you can trust it", "Results", "Outputs", "Demo checklist", "Tech and safety"]) {
    assert.ok(page.includes(heading), heading);
  }
  assert.ok(page.includes("Draft for review, not investment advice."));
  assert.ok(page.includes("not approved by, AU Small Finance Bank"));
});

test("Try it uses the configured app URL, with a local fallback and snapshot deal", () => {
  assert.match(page, /NEXT_PUBLIC_APP_URL\s*\?\?\s*"\/app\/"/);
  assert.ok(page.includes("/tonbo-demo/"));
});

test("results derive from reports and percentages show denominators", () => {
  assert.ok(data.includes("accuracy_unseen_rounds.md"));
  assert.ok(data.includes("baseline_comparison.md"));
  assert.ok(data.includes("scorecard.md"));
  assert.ok(page.includes("{unseen.correct}/{unseen.rows}"));
  assert.ok(page.includes("{unseen.correct}/{unseen.shown}"));
  assert.ok(page.includes("{baseline.naiveCorrect}/{baseline.rows}"));
});

test("landing references AURA only, never a bank logo file", () => {
  assert.ok(page.includes("/brand/aura-logo.png"));
  assert.doesNotMatch(page, /(?:au|bank)[-_]logo\.(?:svg|png|webp)/i);
});
