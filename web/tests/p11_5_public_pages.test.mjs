import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("P11.5: all four public-mode routes exist in web/app", () => {
  for (const route of ["terms", "privacy", "licences", "sample-deal"]) {
    const file = path.join(WEB_ROOT, "app", route, "page.tsx");
    assert.equal(fs.existsSync(file), true, `Missing public-mode page: ${file}`);
  }
});

test("P11.5: Terms and Privacy use TO BE WRITTEN BY LEGAL without invented legal prose", () => {
  for (const route of ["terms", "privacy"]) {
    const src = fs.readFileSync(path.join(WEB_ROOT, "app", route, "page.tsx"), "utf8");
    assert.ok(
      src.includes("TO BE WRITTEN BY LEGAL"),
      `${route}/page.tsx must include TO BE WRITTEN BY LEGAL`,
    );
  }
});

test("P11.5: Licences page includes OSS notices and TO BE WRITTEN BY LEGAL without external URLs", () => {
  const src = fs.readFileSync(path.join(WEB_ROOT, "app", "licences", "page.tsx"), "utf8");
  assert.ok(src.includes("TO BE WRITTEN BY LEGAL"));
  assert.ok(src.includes("FastAPI") || src.includes("Next.js"));
  assert.equal(/https?:\/\//.test(src), false, "Licences page must not contain external URLs");
});

test("P11.5: Sample Deal page is read-only, clearly marked SYNTHETIC, and links exist in AppShell", () => {
  const sampleSrc = fs.readFileSync(
    path.join(WEB_ROOT, "app", "sample-deal", "page.tsx"),
    "utf8",
  );
  assert.ok(sampleSrc.includes("SYNTHETIC"));
  assert.ok(sampleSrc.includes("Read-only"));

  const shellSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "AppShell.tsx"), "utf8");
  for (const href of ["/terms/", "/privacy/", "/licences/", "/sample-deal/"]) {
    assert.ok(shellSrc.includes(href), `AppShell footer missing link to ${href}`);
  }
});
