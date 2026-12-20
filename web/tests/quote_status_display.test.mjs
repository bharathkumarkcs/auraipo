import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { packApprovalNotice, quoteReviewNotice } from "../lib/quote-status.ts";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("quoteReviewNotice shows 'quote needs a person to check' for NOT_FOUND, AMBIGUOUS, and text not loaded", () => {
  assert.equal(
    quoteReviewNotice({ rule_key: "R1", verdict: "PASS", quote_status: "NOT_FOUND", quote_needs_person: true }),
    "quote needs a person to check",
  );
  assert.equal(
    quoteReviewNotice({ rule_key: "R2", verdict: "PASS", quote_status: "AMBIGUOUS", quote_needs_person: true, quote_review_message: "quote needs a person to check" }),
    "quote needs a person to check",
  );
  assert.equal(
    quoteReviewNotice({ rule_key: "R3", verdict: "PASS", quote_status: "TEXT_NOT_LOADED" }),
    "quote needs a person to check",
  );
});

test("quoteReviewNotice shows nothing extra for LOCATED and never crashes when fields are absent", () => {
  assert.equal(
    quoteReviewNotice({ rule_key: "R4", verdict: "PASS", quote_status: "LOCATED", quote_needs_person: false }),
    null,
  );
  assert.equal(quoteReviewNotice({ rule_key: "R5", verdict: "MANUAL_REVIEW" }), null);
  assert.equal(quoteReviewNotice(null), null);
});

test("CalculationSheetView renders quoteReviewNotice for policy rules", () => {
  const view = fs.readFileSync(path.join(WEB_ROOT, "components", "CalculationSheetView.tsx"), "utf8");
  assert.match(view, /quoteReviewNotice\(/);
  assert.match(view, /quote needs a person to check/);
  assert.match(view, /packApprovalNotice\(/);
});

test("packApprovalNotice shows 'pack: not approved by bank' until a bank person approves", () => {
  assert.equal(packApprovalNotice("PUBLIC_REFERENCE", null), "pack: not approved by bank");
  assert.equal(packApprovalNotice("DRAFT", "bank-checker"), "pack: not approved by bank");
  assert.equal(packApprovalNotice("APPROVED", ""), "pack: not approved by bank");
  assert.equal(packApprovalNotice("APPROVED", "bank-approver"), null);
});
