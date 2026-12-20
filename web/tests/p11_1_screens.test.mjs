import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("P11.1: all remaining Annex G screen routes exist in web/app", () => {
  const requiredRoutes = [
    "deal-room",
    "evidence-map",
    "conflict-court",
    "calculations",
    "exceptions",
    "outputs",
    "audit",
  ];
  for (const route of requiredRoutes) {
    const pagePath = path.join(WEB_ROOT, "app", route, "page.tsx");
    assert.equal(fs.existsSync(pagePath), true, `Missing Annex G route: ${pagePath}`);
  }
});

test("P11.1: synthetic fixtures are explicitly marked SYNTHETIC", async () => {
  const fixtures = await import("../lib/synthetic-fixtures.ts");
  assert.equal(fixtures.SYNTHETIC_DEAL.origin, "SYNTHETIC");
  assert.ok(fixtures.SYNTHETIC_DEAL.name.includes("SYNTHETIC"));
  assert.ok(fixtures.SYNTHETIC_DOCUMENTS.length >= 4);
  for (const doc of fixtures.SYNTHETIC_DOCUMENTS) {
    assert.equal(doc.origin, "SYNTHETIC");
  }
  assert.ok(fixtures.SYNTHETIC_FIELDS.length >= 3);
  for (const fld of fixtures.SYNTHETIC_FIELDS) {
    assert.equal(fld.origin, "SYNTHETIC");
    assert.ok(fld.bbox && typeof fld.bbox.x === "number");
  }
  assert.ok(fixtures.SYNTHETIC_CONFLICTS.length >= 1);
  assert.ok(fixtures.SYNTHETIC_METRICS.length >= 2);
  assert.ok(fixtures.SYNTHETIC_EXCEPTIONS.length >= 6);
  assert.equal(fixtures.SYNTHETIC_OUTPUTS.length, 4);
});

test("P11.1: conflict court requires selected candidate and >=10 char reason", async () => {
  const logic = await import("../lib/p11-logic.ts");
  assert.equal(logic.canDecideConflict(null, "Valid reason text"), false);
  assert.equal(logic.canDecideConflict("cand-1", "short"), false);
  assert.equal(logic.canDecideConflict("cand-1", "   123456789  "), false);
  assert.equal(
    logic.canDecideConflict("cand-1", "RHP table takes priority over summary"),
    true,
  );
});

test("P11.1: final output download is locked whenever any readiness gate is open", async () => {
  const logic = await import("../lib/p11-logic.ts");
  assert.equal(
    logic.isFinalDownloadAllowed([
      { name: "Evidence", status: "CLOSED" },
      { name: "Conflicts", status: "OPEN" },
    ]),
    false,
  );
  assert.equal(
    logic.isFinalDownloadAllowed([
      { name: "Evidence", status: "CLOSED" },
      { name: "Conflicts", status: "CLOSED" },
    ]),
    true,
  );
});

test("P11.1: Indian digit grouping helper preserves canonical Decimal string", async () => {
  const logic = await import("../lib/p11-logic.ts");
  assert.equal(logic.formatIndianNumber("3626480000"), "3,62,64,80,000");
  assert.equal(logic.formatIndianNumber("362.65"), "362.65");
  assert.equal(logic.formatIndianNumber("123456.78"), "1,23,456.78");
  assert.equal(logic.formatIndianNumber("-40097470.50"), "-4,00,97,470.50");
});
