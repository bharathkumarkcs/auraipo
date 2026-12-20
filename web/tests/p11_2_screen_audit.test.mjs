import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("Task 2: every real-API screen defines loading, empty, and error UI states", () => {
  const realApiScreens = [
    { file: "DealListView.tsx", loading: "auditLoading", empty: "No deal audit chain queried yet", error: "auditError" },
    { file: "DealRoomView.tsx", loading: "jobLoading", empty: "No job queried yet", error: "jobError" },
    { file: "HealthMetricsView.tsx", loading: "state.loading", empty: "No readiness payload available", error: "state.errors.length" },
    { file: "RoleSwitchView.tsx", loading: "loadingConfig", empty: "No configuration items returned", error: "configError" },
    { file: "AuditView.tsx", loading: "loading", empty: "No deal audit chain queried yet", error: "error" },
    { file: "ConflictCourtView.tsx", loading: "liveLoading", empty: "No conflict decision submitted yet", error: "liveError" },
    { file: "EvidenceMapView.tsx", loading: "liveLoading", empty: "No page queried yet", error: "liveError" },
  ];

  for (const s of realApiScreens) {
    const src = fs.readFileSync(path.join(WEB_ROOT, "components", s.file), "utf8");
    assert.ok(src.includes(s.loading), `${s.file} missing loading state (${s.loading})`);
    assert.ok(src.includes(s.empty), `${s.file} missing empty state (${s.empty})`);
    assert.ok(src.includes(s.error), `${s.file} missing error state (${s.error})`);
  }
});

test("Task 5: ConflictCourtView and EvidenceMapView point to real mounted routes when fixture toggle is off", () => {
  const conflictSrc = fs.readFileSync(
    path.join(WEB_ROOT, "components", "ConflictCourtView.tsx"),
    "utf8",
  );
  assert.ok(conflictSrc.includes("/api/v1/conflicts/"));
  assert.ok(conflictSrc.includes("/decision"));

  const evidenceSrc = fs.readFileSync(
    path.join(WEB_ROOT, "components", "EvidenceMapView.tsx"),
    "utf8",
  );
  assert.ok(evidenceSrc.includes("/api/v1/documents/"));
  assert.ok(evidenceSrc.includes("/boxes"));
  assert.ok(evidenceSrc.includes("/image"));
});

test("Task 2: every synthetic fixture screen marks fixtures SYNTHETIC on screen", () => {
  const fixtureScreens = [
    "components/DealListView.tsx",
    "components/DealRoomView.tsx",
    "components/EvidenceMapView.tsx",
    "components/ConflictCourtView.tsx",
    "components/CalculationSheetView.tsx",
    "components/ExceptionsView.tsx",
    "components/OutputsView.tsx",
    "app/sample-deal/page.tsx",
  ];
  for (const rel of fixtureScreens) {
    const src = fs.readFileSync(path.join(WEB_ROOT, rel), "utf8");
    assert.ok(src.includes("SYNTHETIC"), `${rel} must display SYNTHETIC badge`);
  }
});
