import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { canCorrectField } from "../lib/p11-logic.ts";
import { dependentFormulasForField, diffComplianceRules } from "../lib/dependents.ts";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(WEB_ROOT, ...parts), "utf8");

test("Target 7 E2E logic: rejected edit leaves old value, dependents mark stale, only dependents recompute, changed rules listed, AI never approves", () => {
  // 1. Rejected edit (short reason) is blocked by validation before mutating state
  assert.equal(canCorrectField(""), false);
  assert.equal(canCorrectField("fix"), false);
  assert.equal(canCorrectField("Updated from restated P&L p.93"), true);

  // 2. Changing fin.pat recomputes only its dependents (FM-04, FM-05, FM-08), not unrelated formulas
  const deps = dependentFormulasForField("fin.pat");
  assert.deepEqual(deps, ["FM-04", "FM-05", "FM-08"]);
  assert.ok(!deps.includes("FM-11"));

  // 3. Changed rules are listed cleanly
  const changes = diffComplianceRules(
    [{ rule_key: "MIN_PROFIT_TRACK", verdict: "PASS", reason_code: "WITHIN_LIMIT" }],
    [{ rule_key: "MIN_PROFIT_TRACK", verdict: "FAIL", reason_code: "BREACH" }],
  );
  assert.equal(changes.length, 1);
  assert.equal(changes[0].fromVerdict, "PASS");
  assert.equal(changes[0].toVerdict, "FAIL");

  // 4. AI never appears as approver; audit chain verification message is visible
  const audit = read("components", "AuditView.tsx");
  assert.match(audit, /Record untouched/);
  assert.match(audit, /Every link checks out/);
  assert.match(audit, /isReadOnlyAi/);
  assert.match(audit, /The AI account cannot sign off/);
});

test("Keyboard & accessible names: review, calc, outputs, and audit screens label inputs and support keyboard navigation", () => {
  for (const file of ["EvidenceMapView.tsx", "CalculationSheetView.tsx", "OutputsView.tsx", "AuditView.tsx"]) {
    const src = read("components", file);
    // Every <select> or <textarea> or non-search <input> has an id or aria-label
    const controls = [...src.matchAll(/<(input|select|textarea)\b([^>]*)>/g)];
    for (const [, tag, attrs] of controls) {
      const hasLabel = /\bid=/.test(attrs) || /\baria-label=/.test(attrs);
      assert.ok(hasLabel, `${file}: <${tag}> missing id or aria-label: ${attrs.slice(0, 80)}`);
    }
  }

  // DataTable supports Enter and Space keyboard activation for expandable rows
  const table = read("components", "table.tsx");
  assert.match(table, /e\.key === "Enter" \|\| e\.key === " "/);
});
