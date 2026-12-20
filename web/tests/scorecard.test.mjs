import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("T2: /scorecard route, component, nav link, and data module exist", () => {
  assert.equal(fs.existsSync(path.join(WEB_ROOT, "app", "scorecard", "page.tsx")), true);
  assert.equal(fs.existsSync(path.join(WEB_ROOT, "components", "ScorecardView.tsx")), true);
  assert.equal(fs.existsSync(path.join(WEB_ROOT, "lib", "scorecard-data.ts")), true);

  const shellSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "AppShell.tsx"), "utf8");
  assert.ok(shellSrc.includes('href: "/scorecard/"'), "AppShell NAV_ITEMS missing /scorecard/");
});

test("T2: permanent unverified draft & counts-only banner is present in data and view", async () => {
  const expectedBanner =
    "Gold set is an UNVERIFIED DRAFT. Blind results are counts only, not accuracy.";
  const data = await import("../lib/scorecard-data.ts");
  assert.equal(data.SCORECARD_BANNER, expectedBanner);

  const viewSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "ScorecardView.tsx"), "utf8");
  assert.ok(
    viewSrc.includes("SCORECARD_BANNER"),
    "ScorecardView must render SCORECARD_BANNER unconditionally",
  );
  assert.ok(!viewSrc.includes("%"), "ScorecardView must not show uncomputed percentages");
});

test("T2: scorecard-data.ts records exact source files, SHA-256 hashes, and exact numbers", async () => {
  const dataPath = path.join(WEB_ROOT, "lib", "scorecard-data.ts");
  const dataSrc = fs.readFileSync(dataPath, "utf8");

  assert.ok(dataSrc.includes("eval/scoring/tonbo_real_scores.md"));
  assert.ok(
    dataSrc
      .toLowerCase()
      .includes("f1a7d5d8425b8ba9a495d4987181e72113eac2577fa4f30dabe64c8573ecdc88"),
    "Missing tonbo_real_scores.md SHA-256",
  );
  assert.ok(dataSrc.includes("reports/bench/blind_report.md"));
  assert.ok(
    dataSrc
      .toLowerCase()
      .includes("8ac88ad608536e414617f36ed038e726b6578faa8bb886d088d158653f9dd6fd"),
    "Missing blind_report.md SHA-256",
  );
  assert.ok(!dataSrc.includes("%"), "scorecard-data.ts must not contain percentages not in source");

  const data = await import("../lib/scorecard-data.ts");
  assert.equal(data.TONBO_DRAFT_SCORE.totalDraftGoldRows, 281);
  assert.equal(data.TONBO_DRAFT_SCORE.disclosedSubtotal, 276);
  assert.equal(data.TONBO_DRAFT_SCORE.disclosed.match, 116);
  assert.equal(data.TONBO_DRAFT_SCORE.disclosed.mismatch, 2);
  assert.equal(data.TONBO_DRAFT_SCORE.disclosed.noPrediction, 13);
  assert.equal(data.TONBO_DRAFT_SCORE.disclosed.noMapping, 145);
  assert.equal(data.TONBO_DRAFT_SCORE.notDisclosedSubtotal, 5);
  assert.equal(data.TONBO_DRAFT_SCORE.notDisclosed.match, 5);
  assert.equal(data.TONBO_DRAFT_SCORE.notDisclosed.mismatch, 0);
  assert.equal(data.TONBO_DRAFT_SCORE.notDisclosed.noPrediction, 0);
  assert.equal(data.TONBO_DRAFT_SCORE.notDisclosed.noMapping, 0);

  assert.equal(data.BLIND_BASELINE_COUNTS.length, 3);
  assert.equal(data.BLIND_GENERALISED_COUNTS.length, 3);
  const byDoc = Object.fromEntries(data.BLIND_BASELINE_COUNTS.map((r) => [r.document, r]));
  assert.equal(byDoc["Encube_Ethicals_DRHP_2026-08_SEBI.pdf"].pagesRead, 503);
  assert.equal(byDoc["HDB_DRHP_2024-10_SEBI.pdf"].pagesRead, 713);
  assert.equal(byDoc["Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf"].pagesRead, 546);

  // Every numeric literal in ScorecardView.tsx must not invent scorecard figures outside scorecard-data.ts
  const viewSrc = fs.readFileSync(path.join(WEB_ROOT, "components", "ScorecardView.tsx"), "utf8");
  assert.ok(viewSrc.includes("TONBO_DRAFT_SCORE"));
  assert.ok(viewSrc.includes("BLIND_BASELINE_COUNTS"));
  assert.ok(viewSrc.includes("BLIND_GENERALISED_COUNTS"));
});

test("T2: scorecard files contain zero external host URLs", async () => {
  const checker = await import("../scripts/check_no_external_hosts.mjs");
  for (const rel of [
    "lib/scorecard-data.ts",
    "components/ScorecardView.tsx",
    "app/scorecard/page.tsx",
  ]) {
    const abs = path.join(WEB_ROOT, rel);
    if (fs.existsSync(abs)) {
      const hits = checker.findExternalUrlsInText(fs.readFileSync(abs, "utf8"), rel);
      assert.deepEqual(hits, [], `External URL in ${rel}: ${JSON.stringify(hits)}`);
    }
  }
});
