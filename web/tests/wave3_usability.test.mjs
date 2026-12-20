import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "..");

test("P22 usability: readable table styles, actionable errors, and browser checklist", () => {
  const css = fs.readFileSync(path.join(WEB_ROOT, "app", "globals.css"), "utf8");
  assert.match(css, /\.table-wrap\s*\{[^}]*overflow-x:\s*auto/);
  assert.match(css, /\.data-table\s*\{[^}]*font-size:\s*0\.875rem/);

  const dealList = fs.readFileSync(
    path.join(WEB_ROOT, "components", "DealListView.tsx"),
    "utf8",
  );
  assert.match(dealList, /formatRouteError/);
  assert.match(dealList, /role="alert"/);

  const evidenceMap = fs.readFileSync(
    path.join(WEB_ROOT, "components", "EvidenceMapView.tsx"),
    "utf8",
  );
  assert.match(evidenceMap, /formatRouteError/);
  assert.match(evidenceMap, /aria-label="Field lineage versions"/);

  const checklist = fs.readFileSync(
    path.join(REPO_ROOT, "docs", "BROWSER_CHECKLIST.md"),
    "utf8",
  );
  for (const route of [
    "/role/",
    "/deals/",
    "/deal-room/",
    "/evidence-map/",
    "/conflict-court/",
    "/calculations/",
    "/exceptions/",
    "/outputs/",
    "/audit/",
    "/health/",
  ]) {
    assert.ok(checklist.includes(route), `Missing ${route} in docs/BROWSER_CHECKLIST.md`);
  }
});
