import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("T3: api.ts exports all typed upload, extract, evidence, calc, policy, and output calls", async () => {
  const apiSrc = fs.readFileSync(path.join(WEB_ROOT, "lib", "api.ts"), "utf8");
  const requiredFns = [
    "listDeals",
    "createDeal",
    "getDeal",
    "uploadDealDocument",
    "listDealDocuments",
    "extractDocument",
    "getDocumentExtraction",
    "getDealCandidates",
    "getEvidenceFieldTree",
    "getFieldCandidates",
    "acceptEvidenceCandidate",
    "correctEvidenceValue",
    "markEvidenceNotAvailable",
    "runDealCalculations",
    "getDealMetrics",
    "listPolicyPacks",
    "runDealCompliance",
    "getDealReadiness",
    "buildDealOutput",
    "getOutputMetadata",
    "formatRouteError",
  ];
  for (const fn of requiredFns) {
    assert.ok(
      apiSrc.includes(`function ${fn}`) || apiSrc.includes(`export {`) && apiSrc.includes(fn),
      `Missing export in web/lib/api.ts: ${fn}`,
    );
  }

  const util = await import("../lib/upload-validation.ts");
  assert.equal(util.formatRouteError(404, "HTTP 404"), "route not available (404)");
  assert.equal(util.formatRouteError(501, "HTTP 501"), "route not available (501)");
  assert.equal(util.formatRouteError(422, "VALIDATION_ERROR"), "VALIDATION_ERROR");
});

test("T3: client-side upload validation rejects wrong type, double extension, empty, and oversize", async () => {
  const mod = await import("../lib/upload-validation.ts");
  assert.equal(mod.validateUploadFile({ name: "tonbo_rhp.pdf", size: 1024 }).ok, true);
  assert.equal(mod.validateUploadFile({ name: "empty.pdf", size: 0 }).ok, false);
  assert.equal(
    mod.validateUploadFile({ name: "huge.pdf", size: 51 * 1024 * 1024 }).ok,
    false,
  );
  assert.equal(mod.validateUploadFile({ name: "notes.txt", size: 120 }).ok, false);
  assert.equal(mod.validateUploadFile({ name: "payload.pdf.exe", size: 120 }).ok, false);
  assert.equal(mod.validateUploadFile({ name: "../escape.pdf", size: 120 }).ok, false);
});

test("T3: screens wire typed APIs with fixture toggle, 404/501 handling, ARIA, and loading/empty/error", () => {
  const checks = [
    {
      file: "DealListView.tsx",
      tokens: ["listDeals", "createDeal", "formatRouteError", "aria-label", "syntheticEnabled"],
    },
    {
      file: "DealRoomView.tsx",
      tokens: [
        "uploadDealDocument",
        "listDealDocuments",
        "extractDocument",
        "validateUploadFile",
        "formatRouteError",
        "aria-label",
        "syntheticEnabled",
      ],
    },
    {
      file: "EvidenceMapView.tsx",
      tokens: [
        "getEvidenceFieldTree",
        "getFieldCandidates",
        "acceptEvidenceCandidate",
        "correctEvidenceValue",
        "markEvidenceNotAvailable",
        "formatRouteError",
        "aria-label",
      ],
    },
    {
      file: "CalculationSheetView.tsx",
      tokens: [
        "runDealCalculations",
        "getDealMetrics",
        "listPolicyPacks",
        "runDealCompliance",
        "formatRouteError",
        "aria-label",
      ],
    },
    {
      file: "OutputsView.tsx",
      tokens: [
        "getDealReadiness",
        "buildDealOutput",
        "getOutputMetadata",
        "formatRouteError",
        "aria-label",
      ],
    },
  ];

  for (const item of checks) {
    const src = fs.readFileSync(path.join(WEB_ROOT, "components", item.file), "utf8");
    for (const token of item.tokens) {
      assert.ok(src.includes(token), `${item.file} missing expected wiring token: ${token}`);
    }
  }
});

test("T3: API_NEEDS.md documents mismatches against real backend code", () => {
  const md = fs.readFileSync(path.join(WEB_ROOT, "docs", "API_NEEDS.md"), "utf8");
  assert.match(md, /^##\s+Mismatches between API_NEEDS\.md and Backend Code/m);
  assert.ok(md.includes("/documents/{doc_id}/extract"));
  assert.ok(md.includes("/evidence/fields"));
  assert.ok(md.includes("/policy-packs"));
});
