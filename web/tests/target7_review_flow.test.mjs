import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { dependentFormulasForField, diffComplianceRules } from "../lib/dependents.ts";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(WEB_ROOT, ...parts), "utf8");

test("dependentFormulasForField returns only affected formulas and transitive dependents", () => {
  assert.deepEqual(dependentFormulasForField("fin.pat"), ["FM-04", "FM-05", "FM-08"]);
  assert.deepEqual(dependentFormulasForField("bs.total_current_assets"), ["FM-11"]);
  const priceDeps = dependentFormulasForField("issue.price_cap");
  assert.ok(priceDeps.includes("FM-16"));
  assert.ok(priceDeps.includes("FM-19"));
  assert.ok(priceDeps.includes("FM-20"));
  assert.ok(!priceDeps.includes("FM-11"));
});

test("diffComplianceRules identifies changed, added, and removed rules", () => {
  const prev = [
    { rule_key: "R1", verdict: "PASS", reason_code: null },
    { rule_key: "R2", verdict: "PASS", reason_code: null },
    { rule_key: "R3", verdict: "FAIL", reason_code: "BREACH" },
  ];
  const next = [
    { rule_key: "R1", verdict: "FAIL", reason_code: "BREACH" },
    { rule_key: "R2", verdict: "PASS", reason_code: null },
    { rule_key: "R4", verdict: "MANUAL_REVIEW", reason_code: "NO_INPUT" },
  ];
  const diff = diffComplianceRules(prev, next);
  assert.equal(diff.length, 3);
  assert.deepEqual(diff[0], {
    rule_key: "R1",
    kind: "changed",
    fromVerdict: "PASS",
    toVerdict: "FAIL",
    fromReason: null,
    toReason: "BREACH",
  });
  assert.equal(diff[1].rule_key, "R4");
  assert.equal(diff[1].kind, "added");
  assert.equal(diff[2].rule_key, "R3");
  assert.equal(diff[2].kind, "removed");
});

test("Review screen shows printed value with unit beside stored value, dependents re-review, and rule diffs", () => {
  const ev = read("components", "EvidenceMapView.tsx");
  assert.match(ev, /As printed \(with unit\)/);
  assert.match(ev, /Stored value/);
  assert.match(ev, /needs re-review/);
  assert.match(ev, /Recompute dependents only/);
  assert.match(ev, /Rules changed after recompute/);
  assert.match(ev, /draft for review, not investment advice/);
  assert.match(ev, /isReadOnlyAi/);

  const calc = read("components", "CalculationSheetView.tsx");
  assert.match(calc, /Needs re-review/);
  assert.match(calc, /Recompute dependents only/);
  assert.match(calc, /Rules changed since previous run/);
  assert.match(calc, /not investment advice/);
});
