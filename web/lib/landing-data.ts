import fs from "node:fs";
import path from "node:path";

const reports = path.resolve(process.cwd(), "..", "reports");
const read = (name: string) => fs.readFileSync(path.join(reports, name), "utf8");
const requireMatch = (body: string, pattern: RegExp, label: string) => {
  const match = body.match(pattern);
  if (!match) throw new Error(`Missing landing evidence: ${label}`);
  return match;
};

export function landingResults() {
  const unseen = read("accuracy_unseen_rounds.md");
  const unseenDetail = read("accuracy_unseen_w6.md");
  const baseline = read("baseline_comparison.md");
  const scorecard = read("scorecard.md");
  const noteFill = read("note_fill_samples.md");
  const trace = read("traceability_by_doc.md");
  const w6 = requireMatch(unseen, /^\| W6 \|[^\n]*?\| (\d+) \| (\d+) \/ (\d+) \| \*\*(\d+\.\d+%)\*\* \|[^\n]*?\| (\d+\.\d+%) \|/m, "W6 accuracy");
  const w6Totals = requireMatch(unseenDetail, /^\| \*\*All \(\d+ documents\)\*\* \| \d+ \| \d+ \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|/m, "W6 shown values");
  const comparison = requireMatch(baseline, /^\| W6 fresh unseen[^\n]*?\| (\d+) \| (\d+) \| (\d+) \((\d+\.\d+%)\) \| \*\*(\d+) \((\d+\.\d+%)\)\*\*/m, "baseline comparison");
  const tonbo = requireMatch(scorecard, /^\| `tonbo` \| `dev` \| (\d+) \| (\d+) \|[^\n]*?\| (\d+)\/(\d+) \((\d+\.\d+%)\) \|/m, "Tonbo scorer");
  const formulas = requireMatch(scorecard, /Formula accuracy[^\n]*?\| (\d+)\/(\d+) \((\d+\.\d+%)\)/, "formula tests");
  const note = requireMatch(noteFill, /^\| Tonbo RHP \(train\) \| (\d+) \| (\d+) \| (\d+\.\d+%) \|/m, "Tonbo note fill");
  const tonboTrace = requireMatch(trace, /^\| Tonbo_RHP_2026-10_BSE\.pdf \|[^\n]*?\| (\d+) \| (\d+) \| (\d+\.\d+%) \|/m, "Tonbo traceability");
  return {
    unseen: { documents: w6[1], correct: w6[2], rows: w6[3], recall: w6[4], precision: w6[5], shown: String(Number(w6[2]) + Number(w6Totals[1]) + Number(w6Totals[2]) + Number(w6Totals[3]) + Number(w6Totals[4])) },
    baseline: { documents: comparison[1], rows: comparison[2], naiveCorrect: comparison[3], naive: comparison[4], auraCorrect: comparison[5], aura: comparison[6] },
    tonbo: { rows: tonbo[1], matched: tonbo[2], cited: tonbo[3], citations: tonbo[4], citationRate: tonbo[5], formulasCorrect: formulas[1], formulasTotal: formulas[2], formulaRate: formulas[3], noteFilled: note[1], noteTotal: note[2], noteRate: note[3], found: tonboTrace[1], onPage: tonboTrace[2], traceRate: tonboTrace[3] },
  };
}
