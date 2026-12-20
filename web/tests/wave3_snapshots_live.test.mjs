import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

import { FRESHNESS_LABEL, snapshotFreshness } from "../lib/market-freshness.ts";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(WEB_ROOT, ...parts), "utf8");

test("snapshotFreshness_reports_time_missing_when_the_server_flags_a_missing_time", () => {
  const item = { captured_at: null, stale: false, flags: ["TIMESTAMP_MISSING"] };
  assert.equal(snapshotFreshness(item), "TIME_MISSING");
});

test("snapshotFreshness_reports_stale_when_the_server_marks_it_stale", () => {
  const item = { captured_at: "2030-01-01T00:00:00Z", stale: true, flags: ["STALE_INPUT"] };
  assert.equal(snapshotFreshness(item), "STALE");
});

test("snapshotFreshness_reports_fresh_when_the_server_raises_no_flag", () => {
  const item = { captured_at: "2030-01-01T00:00:00Z", stale: false, flags: [] };
  assert.equal(snapshotFreshness(item), "FRESH");
});

test("snapshotFreshness_never_invents_a_time_for_an_item_without_one", () => {
  const item = { captured_at: null, stale: false, flags: [] };
  assert.equal(snapshotFreshness(item), "TIME_MISSING");
  assert.equal(FRESHNESS_LABEL.TIME_MISSING, "time missing");
});

test("api_client_calls_the_live_snapshots_routes", () => {
  const api = read("lib", "api.ts");
  assert.match(api, /export function listDealSnapshots\(/);
  assert.match(api, /export function recordDealSnapshot\(/);
  assert.match(api, /\/api\/v1\/deals\/\$\{encodeURIComponent\(dealId\)\}\/snapshots/);
});

test("snapshots_panel_reads_and_writes_through_the_api_not_a_fixture", () => {
  const panel = read("components", "MarketSnapshotsPanel.tsx");
  assert.match(panel, /\blistDealSnapshots\b/);
  assert.match(panel, /\brecordDealSnapshot\b/);
  assert.match(panel, /snapshotFreshness\(/);
  assert.ok(!/synthetic-fixtures/.test(panel), "the panel must not import a fixture");
  const view = read("components", "EvidenceMapView.tsx");
  assert.match(view, /<MarketSnapshotsPanel\b/);
  assert.ok(!view.includes("market-access-time"), "the free-text access time box is gone");
});
