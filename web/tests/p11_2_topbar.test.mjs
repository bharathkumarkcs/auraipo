import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("P11.2: six readiness gates include explicit text badges and symbols", async () => {
  const mod = await import("../lib/topbar-state.ts");
  const gates = mod.buildGateLights([
    { name: "Evidence", status: "CLOSED" },
    { name: "Conflicts", status: "OPEN" },
    { name: "Calculations", status: "PENDING" },
    { name: "Policy", status: "NOT_MEASURED" },
    { name: "Exceptions", status: "OPEN" },
    { name: "Review", status: "PENDING" },
  ]);
  assert.equal(gates.length, 6);
  for (const g of gates) {
    assert.ok(g.badgeText.length > 0, `Gate ${g.name} must have text badge`);
    assert.ok(g.symbol.length > 0, `Gate ${g.name} must have non-color symbol`);
    assert.ok(g.ariaLabel.includes(g.name) && g.ariaLabel.includes(g.badgeText));
  }
  assert.equal(gates[0].symbol, "[OK]");
  assert.equal(gates[1].symbol, "[!]");
  assert.equal(gates[2].symbol, "[..]");
});

test("P11.2: AI banner appears whenever AI is off or not on healthy primary", async () => {
  const mod = await import("../lib/topbar-state.ts");

  const off = mod.buildAiStatus("off");
  assert.equal(off.showBanner, true);
  assert.ok(off.chipText.includes("OFF"));
  assert.ok(off.bannerBadge.length > 0);

  const degraded = mod.buildAiStatus("quota_out");
  assert.equal(degraded.showBanner, true);
  assert.ok(degraded.bannerBadge.includes("QUOTA_OUT"));

  const primary = mod.buildAiStatus("primary_up");
  assert.equal(primary.showBanner, false);
  assert.ok(primary.chipText.includes("PRIMARY"));
});

test("P11.2: role switch badge marks AI_ACTOR read-only and never relies on colour alone", async () => {
  const mod = await import("../lib/topbar-state.ts");
  const ai = mod.getRoleBadge("AI_ACTOR");
  assert.equal(ai.readOnly, true);
  assert.ok(ai.badgeText.includes("READ-ONLY"));

  const maker = mod.getRoleBadge("MAKER");
  assert.equal(maker.readOnly, false);
  assert.ok(maker.badgeText.includes("MAKER"));
});

test("P11.2: AppShell keeps a simple top bar: no role switcher, no AI pill, readiness pill or AI banner", () => {
  const src = fs.readFileSync(path.join(WEB_ROOT, "components", "AppShell.tsx"), "utf8");
  assert.ok(!src.includes("<select"), "no role switcher: everyone works as one desk user");
  assert.ok(!src.includes("ai-banner"), "the AI banner is removed");
  assert.ok(!src.includes("buildGateLights"), "readiness lives on the Download page, not the top bar");
});
