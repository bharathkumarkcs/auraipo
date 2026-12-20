import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (rel) => fs.readFileSync(path.join(root, rel), "utf8");
const page = read("app/page.tsx");
const showcase = read("components/landing/Showcase.tsx");
const steps = read("components/landing/Steps.tsx");
const motion = read("components/landing/motion.ts");
const css = read("app/landing.css");
const layout = read("app/layout.tsx");

test("landing keeps its core sections and the disclaimer", () => {
  for (const id of ['id="why"', 'id="features"', 'id="how"', 'id="faq"']) assert.ok(page.includes(id), id);
  assert.ok(page.includes("Draft for review, not investment advice."));
});

test("landing names no bank and no individual team members", () => {
  assert.doesNotMatch(page, /AU Small Finance|Small Finance Bank|\bAU SFB\b/i);
  for (const name of ["Team:"]) assert.ok(!page.includes(name), name);
});

test("GitHub link points at the public repository and opens safely", () => {
  assert.ok(page.includes('href="https://github.com/bharathkumarkcs/auraipo"'));
  assert.ok(!page.includes("github.com/bharathkcs/aura-ipo"));
  assert.ok(page.includes('rel="noopener noreferrer"'));
});

test("landing drops results, output screenshots and the demo checklist", () => {
  for (const gone of ["Demo checklist", "Walk the demo", "What the reviewer gets", "landingResults", "/walkthrough/", "Why you can trust it"]) {
    assert.ok(!page.includes(gone), gone);
  }
});

test("hackathon credit sits in the footer and never names a use case", () => {
  assert.doesNotMatch(page + showcase + steps, /use case/i);
  const footer = page.slice(page.indexOf("<footer"));
  assert.ok(footer.includes("Built for the AUreka Hackathon 2026"));
  assert.ok(!page.slice(0, page.indexOf("<footer")).includes("AUreka"));
});

test("hero carousel advances by itself every four seconds and can pause", () => {
  assert.ok(page.includes("<Showcase />"));
  assert.match(showcase, /SLIDE_MS = 4000/);
  assert.ok(showcase.includes('aria-roledescription="carousel"'));
  assert.ok(motion.includes("onPointerEnter") && motion.includes("onFocus"));
  assert.ok(motion.includes("prefers-reduced-motion"));
  assert.ok(css.includes("prefers-reduced-motion"));
});

test("carousel arithmetic is internally consistent", () => {
  // P/E = 412.00 / 18.40 = 22.39 (2 dp); market cap = 10.00 Cr shares x 412.00 = 4,120.00 Cr.
  assert.equal((41200 / 1840).toFixed(2), "22.39");
  assert.ok(showcase.includes("22.39×") && showcase.includes("₹ 4,120.00 Cr"));
  assert.ok(showcase.includes("synthetic sample"));
});

test("Try it uses the configured app URL, with a local fallback and snapshot deal", () => {
  assert.match(page, /NEXT_PUBLIC_APP_URL\s*\?\?\s*"\/app\/"/);
  assert.ok(page.includes("/tonbo-demo/"));
});

test("landing references AURA only, never a bank logo file", () => {
  assert.ok(page.includes("/brand/aura-logo.png"));
  assert.doesNotMatch(page, /(?:au|bank)[-_]logo\.(?:svg|png|webp)/i);
});

test("landing uses no inline style attributes, because the CSP blocks them", () => {
  for (const [name, src] of [["page", page], ["showcase", showcase], ["steps", steps]]) {
    assert.doesNotMatch(src, /style=\{/, name);
  }
  assert.ok(css.includes("animation-duration: 4000ms"));
});

test("landing stylesheet is loaded by the root layout", () => {
  assert.ok(layout.includes('import "./landing.css";'));
});
