import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(WEB_ROOT, ...parts), "utf8");

test("plain_verdict_maps_every_policy_verdict_to_a_plain_word_and_tone", async () => {
  const { plainVerdict } = await import("../lib/plain-words.ts");
  assert.deepEqual([plainVerdict("PASS").word, plainVerdict("PASS").tone], ["Pass", "ok"]);
  assert.deepEqual([plainVerdict("FAIL").word, plainVerdict("FAIL").tone], ["Fail", "crit"]);
  assert.equal(plainVerdict("MANUAL REVIEW").word, "Needs review");
  assert.equal(plainVerdict("CONDITIONAL").tone, "attn");
  assert.equal(plainVerdict("NOT_YET_TESTABLE").word, "Can't check yet");
  assert.equal(plainVerdict(null).word, "Not run");
});

test("plain_confidence_reads_decimal_strings_without_floating_point_rounding", async () => {
  const { plainConfidence } = await import("../lib/plain-words.ts");
  assert.deepEqual(plainConfidence("0.95"), { word: "95%", tone: "ok" });
  assert.deepEqual(plainConfidence("0.7"), { word: "70%", tone: "attn" });
  assert.deepEqual(plainConfidence("0.12"), { word: "12%", tone: "crit" });
  assert.deepEqual(plainConfidence("1"), { word: "100%", tone: "ok" });
  assert.equal(plainConfidence("high").word, "high");
  assert.equal(plainConfidence(null).word, "Unknown");
});

test("plain_labels_replace_codes_on_screen", async () => {
  const words = await import("../lib/plain-words.ts");
  assert.equal(words.plainExceptionKind("CONFLICT_OPEN"), "Facts disagree");
  assert.equal(words.plainGate("Evidence"), "Facts checked");
  assert.equal(words.plainFieldName("issue.price_band_upper"), "Price band upper");
  assert.equal(words.plainFieldState("OPEN").word, "To review");
});

test("shell_has_a_work_group_an_advanced_group_and_the_profile_at_the_bottom", () => {
  const shell = read("components", "AppShell.tsx");
  for (const label of ["Facts that disagree", "Numbers and checks", "Things to fix", "Review facts", "Download"]) {
    assert.ok(shell.includes(label), `missing menu label ${label}`);
  }
  for (const href of ["/audit/", "/health/", "/scorecard/", "/licences/"]) {
    const advancedBlock = shell.slice(shell.indexOf("const ADVANCED"), shell.indexOf("const ROLE_WORDS"));
    assert.ok(advancedBlock.includes(href), `${href} must sit in the Advanced group`);
  }
  assert.ok(shell.includes("BrandLogo"));
  assert.ok(shell.includes("A draft for review, not investment advice."));
});

test("brand_files_exist_and_the_theme_never_uses_inline_scripts_or_styles", () => {
  for (const f of ["aura-logo.png", "aura-wordmark.png", "aura-icon-64.png", "aura-icon-192.png", "aura-icon-32.png"]) {
    assert.ok(fs.existsSync(path.join(WEB_ROOT, "public", "brand", f)), `missing brand file ${f}`);
  }
  const layout = read("app", "layout.tsx");
  assert.ok(layout.includes('src="/theme-boot.js"'));
  assert.ok(!layout.includes("dangerouslySetInnerHTML"));
  const tokens = read("app", "tokens.css");
  assert.match(tokens, /--brand:\s*#5b1a6e/i);
  assert.match(tokens, /--action:\s*#f28a2e/i);
  assert.match(tokens, /\[data-theme="dark"\]/);
});
test("screens_use_no_inline_style_attributes_because_the_csp_blocks_them", () => {
  const dirs = [path.join(WEB_ROOT, "components"), path.join(WEB_ROOT, "app")];
  const offenders = [];
  for (const dir of dirs) {
    for (const entry of fs.readdirSync(dir, { recursive: true })) {
      const file = String(entry);
      if (!file.endsWith(".tsx")) continue;
      const src = fs.readFileSync(path.join(dir, file), "utf8");
      if (/\sstyle=\{\{/.test(src)) offenders.push(file);
    }
  }
  assert.deepEqual(offenders, []);
});

test("common_facts_get_plain_names_and_keep_the_bracket_detail", async () => {
  const words = await import("../lib/plain-words.ts");
  assert.equal(words.plainFieldName("cf.net_cash_operating"), "Cash from operations (CFO)");
  assert.equal(words.plainFieldName("fin.cfo"), "Cash from operations (CFO)");
  assert.equal(words.plainFieldName("issue.price_band_floor"), "Price band: lowest price");
  assert.equal(words.plainFieldName("issue.lot_size"), "Lot size (smallest bid, in shares)");
  assert.equal(words.plainFieldName("holding.pre_offer_pct[Example Holder]"), "Holding before the offer (%): Example Holder");
});

test("every_working_page_has_a_plain_guide_with_purpose_steps_and_what_you_see", async () => {
  const { guideFor } = await import("../lib/page-guides.ts");
  for (const route of ["/", "/deals/", "/deal-room/", "/evidence-map/", "/conflict-court/", "/calculations/", "/exceptions/", "/outputs/", "/audit/", "/health/", "/scorecard/", "/role/", "/sample-deal/"]) {
    const guide = guideFor(route);
    assert.ok(guide, `missing guide for ${route}`);
    assert.ok(guide.purpose.length > 10 && guide.steps.length >= 2 && guide.see.length > 10, `thin guide for ${route}`);
  }
  assert.equal(guideFor("/licences/"), null);
  assert.ok(read("components", "x.tsx").includes("<PageGuide />"), "PageHead must show the guide");
  assert.ok(read("components", "home", "HomeView.tsx").includes("<PageGuide />"), "Home must show the guide");
});

test("sample_hint_shows_only_when_the_sample_deal_is_not_open", async () => {
  const { sampleHintFor, SAMPLE_DEAL_NAME } = await import("../lib/page-guides.ts");
  assert.match(sampleHintFor("With the sample deal: ...", null), /choose/);
  assert.equal(sampleHintFor("With the sample deal: ...", SAMPLE_DEAL_NAME), "");
  assert.equal(sampleHintFor("A plain page.", "Another deal"), "");
  const preload = fs.readFileSync(path.join(WEB_ROOT, "..", "tools", "demo_preload.py"), "utf8");
  assert.ok(preload.includes(SAMPLE_DEAL_NAME), "the preload script must create the deal the guide names");
});

test("checks_panels_read_back_the_latest_stored_run", () => {
  assert.ok(read("lib", "api.ts").includes("/compliance-runs/latest"));
  assert.ok(read("components", "CalculationSheetView.tsx").includes("getLatestComplianceRun"));
  assert.ok(read("components", "home", "useHomeSummary.ts").includes("getLatestComplianceRun"));
  assert.ok(read("components", "OutputsView.tsx").includes("listLatestDealOutputs"), "Download must read built drafts back");
});
