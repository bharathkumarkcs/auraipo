import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("Wave 3 routes (PATCH /deals/{id} and GET /fields/{key}/lineage) are wired in api.ts and views", () => {
  const apiSource = fs.readFileSync(path.join(WEB_ROOT, "lib", "api.ts"), "utf8");
  assert.match(apiSource, /export function updateDeal\(/);
  assert.match(apiSource, /method:\s*"PATCH"/);
  assert.match(apiSource, /export function getFieldLineage\(/);
  assert.match(apiSource, /\/api\/v1\/fields\/\$\{encodeURIComponent\(fieldKey\)\}\/lineage/);

  const dealListSource = fs.readFileSync(
    path.join(WEB_ROOT, "components", "DealListView.tsx"),
    "utf8",
  );
  assert.match(dealListSource, /\bupdateDeal\b/);

  const evidenceSource = fs.readFileSync(
    path.join(WEB_ROOT, "components", "EvidenceMapView.tsx"),
    "utf8",
  );
  assert.match(evidenceSource, /\bgetFieldLineage\b/);
});
