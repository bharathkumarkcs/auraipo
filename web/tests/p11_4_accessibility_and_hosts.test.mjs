import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

function hexToRgb(hex) {
  const clean = hex.replace("#", "");
  const num = Number.parseInt(clean, 16);
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function relativeLuminance(hex) {
  const [r, g, b] = hexToRgb(hex).map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrastRatio(fgHex, bgHex) {
  const l1 = relativeLuminance(fgHex);
  const l2 = relativeLuminance(bgHex);
  const bright = Math.max(l1, l2);
  const dark = Math.min(l1, l2);
  return (bright + 0.05) / (dark + 0.05);
}

test("P11.4: no-external-hosts checker catches external URLs and passes on web/ source & export", async () => {
  const checker = await import("../scripts/check_no_external_hosts.mjs");

  const badHits = checker.findExternalUrlsInText(
    '<script src="https://cdn.example.com/app.js"></script>',
    "synthetic-test.html",
  );
  assert.equal(badHits.length, 1);

  const violations = checker.scanWebForExternalHosts(WEB_ROOT);
  assert.deepEqual(
    violations,
    [],
    `Found disallowed external host URLs: ${JSON.stringify(violations)}`,
  );
});

test("P11.4: AppShell provides skip link, keyboard landmarks, and globals.css enforces focus + reduced motion", () => {
  const shellSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "AppShell.tsx"), "utf8");
  assert.ok(shellSrc.includes('href="#main-content"'), "Missing skip-to-main-content link");
  assert.ok(shellSrc.includes("skip-link"), "Missing .skip-link class");
  assert.ok(shellSrc.includes('role="banner"'));
  assert.ok(shellSrc.includes('role="contentinfo"'));
  assert.ok(shellSrc.includes('aria-label="Primary navigation"'));

  const cssSrc = fs.readFileSync(path.join(WEB_ROOT, "app", "globals.css"), "utf8");
  assert.ok(cssSrc.includes(".skip-link"), "Missing .skip-link CSS");
  assert.ok(cssSrc.includes(":focus-visible"), "Missing :focus-visible CSS");
  assert.ok(
    cssSrc.includes("prefers-reduced-motion: reduce"),
    "Missing reduced-motion media query",
  );
});

test("P11.4: all UI colour pairs meet WCAG AA contrast (>= 4.5:1)", () => {
  const pairs = [
    ["#111827", "#ffffff", "text on surface"],
    ["#111827", "#f4f6f9", "text on bg"],
    ["#4b5563", "#ffffff", "muted on surface"],
    ["#1d4ed8", "#dbeafe", "accent on accent-soft"],
    ["#ffffff", "#1d4ed8", "white on primary button"],
    ["#166534", "#dcfce7", "ok badge text on ok bg"],
    ["#92400e", "#fef3c7", "warn badge text on warn bg"],
    ["#991b1b", "#fee2e2", "error badge text on error bg"],
    ["#78350f", "#fffbeb", "ai warn banner text"],
    ["#7f1d1d", "#fef2f2", "ai error banner text"],
    ["#1e3a8a", "#eff6ff", "ai info banner text"],
  ];
  for (const [fg, bg, label] of pairs) {
    const ratio = contrastRatio(fg, bg);
    assert.ok(ratio >= 4.5, `Contrast for ${label} (${fg} on ${bg}) is ${ratio.toFixed(2)} < 4.5`);
  }
});
