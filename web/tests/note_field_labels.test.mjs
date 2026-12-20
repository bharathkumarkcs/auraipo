import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { NOTE_LABEL_LEGEND, SYNTHETIC_NOTE_PREVIEW } from "../lib/note-preview.ts";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("note preview defines all four Word note labels (Fact, Calculated, Reviewer, AI-draft) with a legend", () => {
  const labels = NOTE_LABEL_LEGEND.map((x) => x.label);
  assert.deepEqual(labels, ["Fact", "Calculated", "Reviewer", "AI-draft"]);
  for (const l of labels) {
    assert.ok(SYNTHETIC_NOTE_PREVIEW.some((r) => r.label === l), `Missing preview row for ${l}`);
  }
});

test("recommendation fields stay blank and read 'To be filled by the reviewer'", () => {
  const recs = SYNTHETIC_NOTE_PREVIEW.filter((r) => r.section === "Recommendation");
  assert.ok(recs.length >= 1);
  for (const r of recs) {
    assert.equal(r.value, "To be filled by the reviewer");
    assert.equal(r.label, "Reviewer");
  }
});

test("OutputsView shows the made-up note preview only in the example view, labelled as an example", () => {
  const view = fs.readFileSync(path.join(WEB_ROOT, "components", "OutputsView.tsx"), "utf8");
  assert.match(view, /NotePreviewCard/);
  assert.match(view, /Note field label legend/);
  assert.match(view, /Note preview \(example\)/);
  const live = view.slice(view.indexOf("export function OutputsView"), view.indexOf("type MetaState"));
  assert.ok(!live.includes("<NotePreviewCard />"), "the live Download page must not show made-up note values");
});
