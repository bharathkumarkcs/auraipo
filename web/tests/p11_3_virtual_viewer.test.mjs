import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

test("P11.3: virtual page window renders only nearby pages around currentPage for 554-page RHP", async () => {
  const mod = await import("../lib/virtual-pages.ts");

  assert.equal(mod.DEFAULT_TOTAL_PAGES, 554);
  assert.equal(mod.clampPageNumber(0, 554), 1);
  assert.equal(mod.clampPageNumber(999, 554), 554);

  const start = mod.computeVisiblePageWindow(1, 554, 3);
  assert.deepEqual(start, [1, 2, 3, 4]);
  assert.ok(start.length <= 7);

  const middle = mod.computeVisiblePageWindow(277, 554, 3);
  assert.deepEqual(middle, [274, 275, 276, 277, 278, 279, 280]);
  assert.equal(middle.length, 7);

  const end = mod.computeVisiblePageWindow(554, 554, 3);
  assert.deepEqual(end, [551, 552, 553, 554]);
  assert.ok(end.length <= 7);
});

test("P11.3: VirtualizedPageViewer and EvidenceMapView wire virtual windowing", () => {
  const viewerPath = path.join(WEB_ROOT, "components", "VirtualizedPageViewer.tsx");
  assert.equal(fs.existsSync(viewerPath), true, "VirtualizedPageViewer.tsx must exist");
  const viewerSrc = fs.readFileSync(viewerPath, "utf8");
  assert.ok(viewerSrc.includes("computeVisiblePageWindow"));
  assert.equal(viewerSrc.includes("length: totalPages"), false);

  const evidenceSrc = fs.readFileSync(
    path.join(WEB_ROOT, "components", "EvidenceMapView.tsx"),
    "utf8",
  );
  assert.ok(evidenceSrc.includes("VirtualizedPageViewer"));
  assert.ok(evidenceSrc.includes("554"));
});
