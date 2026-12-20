import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the pager shows on every list, even one with ten rows or fewer", () => {
  const pager = read("components/pager.tsx");
  assert.ok(!/total <= PAGE_SIZES\[0\]\) return null/.test(pager), "the pager must not hide itself on short lists");
  assert.ok(pager.includes("DEFAULT_PAGE_SIZE = 10"), "ten rows by default");
  assert.ok(pager.includes("Rows per page"), "a rows-per-page drop-down");
});

test("opened rows use one three-column panel: progress, key facts, what to do next", () => {
  const ui = read("components/ui.tsx");
  for (const name of ["export function PanelCols", "export function PanelCol", "export function Journey", "export function pageWords"]) {
    assert.ok(ui.includes(name), `ui.tsx must export ${name}`);
  }
  for (const file of ["components/DealListView.tsx", "components/EvidenceMapView.tsx", "components/facts/SyntheticFacts.tsx", "components/ConflictCourtView.tsx"]) {
    const src = read(file);
    assert.ok(src.includes("<PanelCols"), `${file} must use the three-column panel`);
    assert.ok(src.includes("What to do next"), `${file} must say what to do next`);
  }
  assert.ok(read("components/DealListView.tsx").includes("<Journey"), "a deal shows its progress");
});

test("pages are named in words, never as p. 93", () => {
  for (const file of ["components/DealListView.tsx", "components/EvidenceMapView.tsx", "components/facts/SyntheticFacts.tsx", "components/ConflictCourtView.tsx"]) {
    const src = read(file);
    assert.ok(!src.includes("`p. ${"), `${file} must not print p. N`);
  }
  const ui = read("components/ui.tsx");
  assert.ok(ui.includes('`Page ${'), "pageWords writes Page N");
});

test("live data is the default and example data is never remembered", () => {
  const ctx = read("lib/role-context.tsx");
  assert.ok(!ctx.includes("readStoredFixturesEnabled()"), "example mode must not be restored from the browser");
  const shell = read("components/AppShell.tsx");
  assert.ok(shell.includes("Back to live data"), "a bar to leave example mode on every page");
});

test("after Use this value, Reject and correct or Not in document the fact keeps the three-column layout", () => {
  const src = read("components/EvidenceMapView.tsx");
  assert.ok(!src.includes('className="act-box"'), "forms sit inside the What to do next column, not below it");
  assert.ok(src.includes('className="pc-form"'), "the correct and not-in-document forms live in a column");
  for (const title of ["What just happened", "Numbers and rules", "After your change", "All readings Aura found", "History of this fact"]) {
    assert.ok(src.includes(title), `the panel has a ${title} column`);
  }
  assert.ok(src.includes("from_candidate_id: best?.candidate_id"), "a correction keeps the page and file it was read from");
  assert.ok(!src.includes('useState("INR")') || src.includes("setEditUnit(best?.unit_canonical"), "the unit starts as the unit Aura read");
  assert.ok(src.includes('"You"'), "history names the visitor as You, not a guest id");
});

test("Download warns when the files would be built from too few accepted facts", () => {
  const src = read("components/OutputsView.tsx");
  assert.ok(src.includes("facts are accepted"), "Download says how many facts are accepted");
  assert.ok(src.includes("built from accepted facts only"), "Download says the files use accepted facts only");
});
