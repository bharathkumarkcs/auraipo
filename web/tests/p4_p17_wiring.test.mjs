import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("P4: api.ts exports auth, conflicts, exceptions, workflow, replay, and download helpers", () => {
  const apiSrc = fs.readFileSync(path.join(WEB_ROOT, "lib", "api.ts"), "utf8");
  for (const fn of [
    "loginUser",
    "logoutUser",
    "getCurrentUser",
    "listDealConflicts",
    "decideConflict",
    "listDealExceptions",
    "resolveDealException",
    "replayDealAsOf",
    "transitionDeal",
    "listDealVersions",
    "diffDealVersions",
    "getMetricLineage",
    "recordDealReview",
    "downloadOutputAsset",
    "getSystemAlerts",
  ]) {
    assert.ok(apiSrc.includes(`function ${fn}`), `Missing export in web/lib/api.ts: ${fn}`);
  }
  assert.ok(apiSrc.includes('credentials: "include"'), "fetch calls must send HttpOnly cookies");
});

test("P4 & P17: RoleSwitchView provides password login and demo header notice", () => {
  const roleSrc = fs.readFileSync(
    path.join(WEB_ROOT, "components", "RoleSwitchView.tsx"),
    "utf8",
  );
  assert.ok(roleSrc.includes("loginUser"), "RoleSwitchView must wire loginUser");
  assert.ok(roleSrc.includes("logoutUser") || roleSrc.includes("signOut"), "RoleSwitchView must wire signOut");
  assert.ok(roleSrc.includes('type="password"'), "RoleSwitchView must render a password input");
  assert.ok(roleSrc.includes("ALLOW_ACTING_USER_HEADER"), "RoleSwitchView must explain demo header mode");
});

test("P17: Reviewer screens implement items 1 through 8", () => {
  const excSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "ExceptionsView.tsx"), "utf8");
  assert.ok(excSrc.includes("listDealExceptions"), "Item 1: ExceptionsView uses real list route");
  assert.ok(excSrc.includes("resolveDealException"), "Item 1: ExceptionsView resolves exceptions");
  assert.ok(excSrc.includes("severity"), "Item 1: ExceptionsView filters by severity");
  assert.ok(excSrc.includes("downloadOutputAsset"), "Item 1: ExceptionsView has download buttons");

  const calcSrc = fs.readFileSync(
    path.join(WEB_ROOT, "components", "CalculationSheetView.tsx"),
    "utf8",
  );
  assert.ok(calcSrc.includes("unapproved pack, all manual review"), "Item 2: unapproved pack banner");
  assert.ok(calcSrc.includes("clause_ref"), "Item 2: clause reference shown");
  assert.ok(calcSrc.includes("approved_by"), "Item 2: approved_by state shown");

  const evSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "EvidenceMapView.tsx"), "utf8");
  assert.ok(evSrc.includes("Regenerate"), "Item 3: override form has regenerate button");
  assert.ok(evSrc.includes("buildDealOutput"), "Item 3: regenerate triggers outputs build");
  assert.ok(evSrc.includes("Not applicable"), "Item 7: Not applicable display");
  // Item 6 behaviour is tested in p17_reviewer_logic.test.mjs; here: the screen uses the helper.
  const snapSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "MarketSnapshotsPanel.tsx"), "utf8");
  assert.ok(snapSrc.includes("snapshotFreshness("), "Item 6: market data freshness from the helper");
  assert.ok(snapSrc.includes("FRESHNESS_LABEL"), "Item 6: stale and time missing labels shown");

  const dealSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "DealListView.tsx"), "utf8");
  assert.ok(dealSrc.includes("Template"), "Item 4: Mainboard/SME template choice at deal creation");

  const shellSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "AppShell.tsx"), "utf8");
  for (const label of [
    "verified fact",
    "system calculation",
    "AI narrative",
    "reviewer judgement",
  ]) {
    assert.ok(
      evSrc.toLowerCase().includes(label.toLowerCase()) ||
        calcSrc.toLowerCase().includes(label.toLowerCase()) ||
        shellSrc.toLowerCase().includes(label.toLowerCase()),
      `Item 5: missing four-way provenance label '${label}'`,
    );
  }

  for (const file of [
    "EvidenceMapView.tsx",
    "ConflictCourtView.tsx",
    "ExceptionsView.tsx",
    "OutputsView.tsx",
    "AuditView.tsx",
  ]) {
    const src = fs.readFileSync(path.join(WEB_ROOT, "components", file), "utf8");
    assert.ok(src.includes("isReadOnlyAi"), `Item 8: ${file} must disable/hide edits for AI role`);
  }
});
