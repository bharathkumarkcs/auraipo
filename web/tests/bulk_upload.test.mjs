import test from "node:test";
import assert from "node:assert/strict";

const load = () => import("../lib/bulk-upload.ts");

test("the Tonbo kit files get the type their reader needs, from the file name", async () => {
  const { guessDocType } = await load();
  const cases = [
    ["Tonbo imaging India limited RHP.pdf", "RHP"],
    ["Tonbo_RHP_2026-10_BSE.pdf", "RHP"],
    ["Tonbo_DRHP_2025-12_NSE.pdf", "DRHP"],
    ["Anchor Intimation Letter.pdf", "ANCHOR_ALLOCATION"],
    ["POSTANCHOR_PARAMETERS_TONBO.pdf", "POST_ANCHOR_PARAMETERS"],
    ["Issue Information - NSE India.pdf", "EXCHANGE_ISSUE_INFO"],
    ["Rating Rationale.pdf", "RATING_RATIONALE"],
    ["TIIL_Price Band Ad_FE_12.10.2026.pdf", "PRICE_BAND_AD"],
    ["TIIL_Price Band Ad_Jansatta_12.10.2026.pdf", "PRICE_BAND_AD"],
    ["Tonbo_Price_Band_Ad_JM.pdf", "PRICE_BAND_AD"],
    ["Tonbo_Abridged_Prospectus_2026-10_SEBI.pdf", "EXCHANGE_FILING"],
    ["Tonbo_Reg30_Intimation_2026-11-18_NSE.pdf", "EXCHANGE_FILING"],
    ["Tonbo_Public_Announcement_2026-10-22_NSE.pdf", "EXCHANGE_FILING"],
  ];
  for (const [name, expected] of cases) assert.equal(guessDocType(name), expected, name);
});

test("an unknown name is left for the server to work out from the content", async () => {
  const { guessDocType } = await load();
  assert.equal(guessDocType("scan_0001.pdf"), "");
  assert.equal(guessDocType("ChandraniPearls_DRHP_NSE_Emerge.pdf"), "DRHP");
});

test("a DRHP is never taken for an RHP, and a post-anchor file never for an anchor letter", async () => {
  const { guessDocType } = await load();
  assert.equal(guessDocType("company-drhp.pdf"), "DRHP");
  assert.equal(guessDocType("post anchor parameters.pdf"), "POST_ANCHOR_PARAMETERS");
});

test("bulk selection keeps PDFs, skips other files and repeats, and puts the main offer document first", async () => {
  const { planBulkUpload } = await load();
  const files = [
    { name: "Rating Rationale.pdf", size: 10 },
    { name: "Chittorgarh links.docx", size: 10 },
    { name: "Tonbo imaging India limited RHP.pdf", size: 10 },
    { name: "Rating Rationale.pdf", size: 10 },
    { name: "huge.pdf", size: 60 * 1024 * 1024 },
  ];
  const plan = planBulkUpload(files, 50);
  assert.deepEqual(plan.accepted.map((p) => p.file.name), ["Tonbo imaging India limited RHP.pdf", "Rating Rationale.pdf"]);
  assert.deepEqual(plan.accepted.map((p) => p.docType), ["RHP", "RATING_RATIONALE"]);
  assert.deepEqual(plan.skipped.map((s) => s.name).sort(), ["Chittorgarh links.docx", "Rating Rationale.pdf", "huge.pdf"]);
});

test("scanned price-band adverts go last, so the quick files finish first", async () => {
  const { planBulkUpload } = await load();
  const plan = planBulkUpload(
    [{ name: "TIIL_Price Band Ad_FE.pdf", size: 1 }, { name: "Anchor Intimation Letter.pdf", size: 1 }, { name: "x RHP.pdf", size: 1 }],
    50,
  );
  assert.deepEqual(plan.accepted.map((p) => p.docType), ["RHP", "ANCHOR_ALLOCATION", "PRICE_BAND_AD"]);
});
