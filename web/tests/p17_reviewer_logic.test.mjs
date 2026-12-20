import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { fieldProvenance, blockProvenance, PROVENANCE_LABEL } from "../lib/provenance.ts";
import { marketFreshness, FRESHNESS_LABEL } from "../lib/market-freshness.ts";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("P17 item 5: each value gets exactly one of the four labels", () => {
  assert.deepEqual(Object.values(PROVENANCE_LABEL), [
    "verified fact",
    "system calculation",
    "AI narrative",
    "reviewer judgement",
  ]);
  const accepted = (version, candidateId, notAvailable = false) => ({
    state: notAvailable ? "NOT_AVAILABLE" : "ACCEPTED",
    accepted: { version, candidate_id: candidateId, not_available: notAvailable, reason: null },
  });
  assert.equal(fieldProvenance(accepted(1, "cand-1")), "VERIFIED_FACT");
  assert.equal(fieldProvenance(accepted(2, "human-1")), "REVIEWER_JUDGEMENT");
  assert.equal(fieldProvenance(accepted(1, null, true)), "REVIEWER_JUDGEMENT");
  assert.equal(fieldProvenance({ state: "OPEN", accepted: null }), null);
  assert.equal(blockProvenance("metric"), "SYSTEM_CALCULATION");
  assert.equal(blockProvenance("policy_result"), "SYSTEM_CALCULATION");
  assert.equal(blockProvenance("narrative"), "AI_NARRATIVE");
  assert.equal(blockProvenance("override"), "REVIEWER_JUDGEMENT");
});

test("P17 item 6: market data access time, stale badge and time missing", () => {
  const now = new Date("2030-01-02T12:00:00Z");
  assert.equal(marketFreshness(null, now), "TIME_MISSING");
  assert.equal(marketFreshness("   ", now), "TIME_MISSING");
  assert.equal(marketFreshness("not a time", now), "TIME_MISSING");
  assert.equal(marketFreshness("2030-01-02T06:00:00Z", now), "FRESH");
  assert.equal(marketFreshness("2029-12-31T06:00:00Z", now), "STALE");
  assert.equal(marketFreshness("2030-01-02T06:00:00Z", now, 1), "STALE");
  assert.equal(FRESHNESS_LABEL.TIME_MISSING, "time missing");
  assert.equal(FRESHNESS_LABEL.STALE, "stale");
});

test("P17 items 5 and 6: the evidence screen uses the helpers, not fixed text", () => {
  const src = fs.readFileSync(path.join(WEB_ROOT, "components", "EvidenceMapView.tsx"), "utf8");
  assert.ok(src.includes("fieldProvenance("), "labels come from fieldProvenance");
  const panel = fs.readFileSync(path.join(WEB_ROOT, "components", "MarketSnapshotsPanel.tsx"), "utf8");
  assert.ok(panel.includes("snapshotFreshness("), "freshness comes from the recorded snapshot");
  assert.ok(!src.includes("stale check enabled"), "no fixed freshness text");
  const calc = fs.readFileSync(path.join(WEB_ROOT, "components", "CalculationSheetView.tsx"), "utf8");
  assert.ok(calc.includes("blockProvenance("), "metric and policy rows are labelled");
});
