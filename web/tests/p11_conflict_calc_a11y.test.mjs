import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("Task 3: ConflictCourtView exposes keyboard radiogroup, ARIA validation, and live status", () => {
  const src = fs.readFileSync(
    path.join(WEB_ROOT, "components", "ConflictCourtView.tsx"),
    "utf8",
  );

  // Screen-reader semantics
  assert.ok(src.includes('role="radiogroup"'), "Missing role=radiogroup on conflict cards");
  assert.ok(src.includes('aria-labelledby="conflict-active-heading"'));
  assert.ok(src.includes('role="radio"'), "Missing role=radio on candidate buttons");
  assert.ok(src.includes("aria-checked={chosen}"), "Missing aria-checked on candidate buttons");
  assert.ok(src.includes('aria-required="true"'), "Missing aria-required on reason textarea");
  assert.ok(src.includes("aria-invalid="), "Missing aria-invalid on reason textarea");
  assert.ok(src.includes('aria-describedby="conflict-reason-hint"'));
  assert.ok(src.includes('aria-live="polite"'), "Missing live region for reason count / status");

  // Keyboard navigation
  assert.ok(src.includes("onKeyDown"), "Missing onKeyDown handler on conflict cards");
  assert.ok(src.includes("ArrowRight") && src.includes("ArrowLeft"));
  assert.ok(src.includes("ArrowDown") && src.includes("ArrowUp"));
});

test("Task 3: CalculationSheetView & EvidenceDrawer expose keyboard and screen-reader semantics", () => {
  const calcSrc = fs.readFileSync(
    path.join(WEB_ROOT, "components", "CalculationSheetView.tsx"),
    "utf8",
  );
  assert.ok(calcSrc.includes('role="group"'));
  assert.ok(calcSrc.includes('aria-label="Price basis switch"'));
  assert.ok(calcSrc.includes("aria-pressed={priceBasis === basis}"));
  assert.ok(calcSrc.includes("handleBasisKeyDown"));
  assert.ok(calcSrc.includes("ArrowRight") && calcSrc.includes("ArrowLeft"));
  assert.ok(calcSrc.includes('aria-label={`Open evidence drawer for'));
  assert.ok(calcSrc.includes('aria-label={`Inspect operand'));
  assert.ok(calcSrc.includes('scope="col"'));
  assert.ok(calcSrc.includes('aria-live="polite"'));

  const drawerSrc = fs.readFileSync(
    path.join(WEB_ROOT, "components", "EvidenceDrawer.tsx"),
    "utf8",
  );
  assert.ok(drawerSrc.includes('e.key === "Escape"'), "EvidenceDrawer must close on Escape");
  assert.ok(drawerSrc.includes('aria-label="Evidence drawer"'));
  assert.ok(drawerSrc.includes('aria-label="Close evidence drawer"'));
});

test("Task 4: API base URL and fixture toggle are configurable with zero hardcoded host", async () => {
  const settings = await import("../lib/runtime-settings.ts");

  assert.equal(settings.getDefaultApiBaseUrl(), "");
  assert.equal(settings.normalizeApiBaseUrl("   "), "");
  assert.equal(settings.normalizeApiBaseUrl("/api-proxy/"), "/api-proxy");
  assert.equal(settings.normalizeApiBaseUrl("javascript:alert(1)"), "");
  assert.equal(settings.isValidApiBaseInput(""), true);
  assert.equal(settings.isValidApiBaseInput("/v1"), true);
  assert.equal(settings.isValidApiBaseInput("not a url"), false);
  assert.equal(settings.isFixturesAllowedByEnv(), true);

  const apiSrc = fs.readFileSync(path.join(WEB_ROOT, "lib", "api.ts"), "utf8");
  assert.ok(apiSrc.includes("readStoredApiBaseUrl"));
  assert.equal(/https?:\/\//.test(apiSrc), false, "api.ts must have no hardcoded host URLs");

  const settingsSrc = fs.readFileSync(
    path.join(WEB_ROOT, "lib", "runtime-settings.ts"),
    "utf8",
  );
  assert.equal(/https?:\/\//.test(settingsSrc), false, "runtime-settings.ts must have no hardcoded host URLs");
});
