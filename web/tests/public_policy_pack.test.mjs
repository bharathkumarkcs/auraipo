import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(WEB_ROOT, ...parts), "utf8");

test("check rows show the public rule source: document, clause, exact words and a link", () => {
  const words = read("components", "checks", "words.ts");
  assert.match(words, /export interface CheckSource/);
  assert.match(words, /source\?: CheckSource \| null/);
  assert.match(words, /BANK_FIGURE_REQUIRED/);
  assert.match(words, /PUBLIC_REFERENCE/);
  const view = read("components", "CalculationSheetView.tsx");
  assert.match(view, /The rule's exact words/);
  assert.match(view, /r\.source\.clause/);
  assert.match(view, /r\.source\.quote/);
  assert.match(view, /href=\{r\.source\.url\}/);
  assert.match(view, /rel="noopener noreferrer"/);
});

test("a public regulation pack is never shown as the bank's approval", () => {
  const words = read("components", "checks", "words.ts");
  assert.match(words, /Public regulation reference, not bank-approved/);
  const view = read("components", "CalculationSheetView.tsx");
  assert.match(view, /isPublicReference\(/);
  assert.match(view, /Not the bank: public regulation/);
  assert.match(view, /has not approved them as its own policy/);
});

test("public rule keys have plain names", () => {
  const words = read("components", "checks", "words.ts");
  for (const key of [
    "PRICE_BAND_CAP",
    "PRICE_BAND_SPREAD",
    "MIN_APPLICATION",
    "ANCHOR_BID_DAY",
    "CME_AGGREGATE",
    "STATUTORY_HOLDING",
    "PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR",
  ]) {
    assert.ok(words.includes(key), key);
  }
});

test("the bank's own figures are typed by a person, saved with a date, and never pre-filled", () => {
  const api = read("lib", "api.ts");
  assert.match(api, /export function getBankFigures/);
  assert.match(api, /export function saveBankFigures/);
  assert.match(api, /method: "PUT"/);
  const panel = read("components", "checks", "BankFiguresPanel.tsx");
  assert.match(panel, /as_on_date: asOn/);
  assert.match(panel, /f\.value \?\? ""/);
  assert.match(panel, /isReadOnlyAi/);
  assert.match(panel, /audit trail/);
  assert.doesNotMatch(panel, /defaultValue/);
  const view = read("components", "CalculationSheetView.tsx");
  assert.match(view, /<BankFiguresPanel /);
});
