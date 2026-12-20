/**
 * Dependency graph for formula recomputation and policy-rule diffing (Target 7).
 * Keeps recompute scoped to affected formulas and surfaces which rules changed.
 */
import type { CheckRow } from "../components/checks/words";

/** Direct field_key -> formula_ids mapping (matches backend/app/api/routes_calculations.py). */
export const FIELD_TO_FORMULAS: Record<string, readonly string[]> = {
  "fin.revenue_from_operations": ["FM-01", "FM-03", "FM-04", "FM-12"],
  "fin.pbt": ["FM-02", "FM-06"],
  "fin.finance_costs": ["FM-02", "FM-06", "FM-07"],
  "fin.depreciation_amortisation": ["FM-02"],
  "fin.other_income": ["FM-02"],
  "fin.ebitda": ["FM-03", "FM-20"],
  "fin.ebit": ["FM-07", "FM-09"],
  "fin.pat": ["FM-04", "FM-05", "FM-08"],
  "bs.total_equity": ["FM-08", "FM-09", "FM-10", "FM-15"],
  "bs.long_term_borrowings": ["FM-09", "FM-10", "FM-19"],
  "bs.total_current_assets": ["FM-11"],
  "bs.total_current_liabilities": ["FM-11"],
  "bs.trade_receivables": ["FM-12"],
  "bs.inventories": ["FM-13"],
  "bs.trade_payables": ["FM-14"],
  "fin.cost_of_materials": ["FM-13", "FM-14"],
  "bs.cash_and_bank": ["FM-19"],
  "issue.post_offer_shares": ["FM-15", "FM-16", "FM-24", "FM-25", "FM-26"],
  "cap.post_issue_shares": ["FM-15", "FM-16", "FM-24", "FM-25", "FM-26"],
  "issue.pre_offer_shares": ["FM-15"],
  "cap.pre_issue_shares": ["FM-15"],
  "fin.eps_diluted": ["FM-17"],
  "valuation.eps_diluted_weighted_avg": ["FM-17"],
  "valuation.nav_per_share": ["FM-18"],
  "ratio.nav_per_share_disclosed": ["FM-18"],
  "issue.fresh_shares": ["FM-21"],
  "issue.ofs_shares": ["FM-21"],
  "issue.fresh_issue_amount": ["FM-22"],
  "issue.ofs_value": ["FM-22"],
  "issue.total_size_gross": ["FM-23"],
  "issue.employee_reservation_shares": ["FM-23"],
  "issue.employee_discount_per_share": ["FM-23", "FM-38"],
  "cap.public_post_shares": ["FM-24"],
  "issue.price_floor": ["FM-16", "FM-17", "FM-18", "FM-21", "FM-27", "FM-38"],
  "issue.price_band_floor": ["FM-16", "FM-17", "FM-18", "FM-21", "FM-27", "FM-38"],
  "issue.price_cap": ["FM-16", "FM-17", "FM-18", "FM-21", "FM-27", "FM-38"],
  "issue.price_band_cap": ["FM-16", "FM-17", "FM-18", "FM-21", "FM-27", "FM-38"],
  "issue.price_final": ["FM-16", "FM-17", "FM-18", "FM-21", "FM-27", "FM-38"],
  "issue.final_price": ["FM-16", "FM-17", "FM-18", "FM-21", "FM-27", "FM-38"],
};

/** Formula -> downstream formula edges (e.g., FM-16 Market Cap feeds FM-19 EV, which feeds FM-20 EV/EBITDA). */
const FORMULA_TO_DOWNSTREAM: Record<string, readonly string[]> = {
  "FM-02": ["FM-03", "FM-20"],
  "FM-16": ["FM-19", "FM-20"],
  "FM-19": ["FM-20"],
  "FM-26": ["FM-27"],
};

/** Returns the unique sorted list of formulas that depend on `fieldKey` (transitively), plus any `staleFormulas`. */
export function dependentFormulasForField(fieldKey: string, staleFormulas: readonly string[] = []): string[] {
  const out = new Set<string>(staleFormulas);
  const queue: string[] = [...(FIELD_TO_FORMULAS[fieldKey] ?? [])];
  while (queue.length > 0) {
    const fid = queue.shift()!;
    if (out.has(fid)) continue;
    out.add(fid);
    for (const next of FORMULA_TO_DOWNSTREAM[fid] ?? []) {
      if (!out.has(next)) queue.push(next);
    }
  }
  return Array.from(out).sort();
}

export interface RuleChange {
  rule_key: string;
  kind: "changed" | "added" | "removed";
  fromVerdict: string | null;
  toVerdict: string | null;
  fromReason: string | null;
  toReason: string | null;
}

/** Compares two compliance runs and returns only rules whose verdict or reason_code changed. */
export function diffComplianceRules(prevRows: readonly CheckRow[], nextRows: readonly CheckRow[]): RuleChange[] {
  const prevByKey = new Map(prevRows.map((r) => [r.rule_key, r]));
  const nextByKey = new Map(nextRows.map((r) => [r.rule_key, r]));
  const changes: RuleChange[] = [];

  for (const next of nextRows) {
    const prev = prevByKey.get(next.rule_key);
    if (!prev) {
      changes.push({
        rule_key: next.rule_key,
        kind: "added",
        fromVerdict: null,
        toVerdict: next.verdict,
        fromReason: null,
        toReason: next.reason_code ?? next.reason ?? null,
      });
      continue;
    }
    const prevReason = prev.reason_code ?? prev.reason ?? null;
    const nextReason = next.reason_code ?? next.reason ?? null;
    if (prev.verdict !== next.verdict || prevReason !== nextReason) {
      changes.push({
        rule_key: next.rule_key,
        kind: "changed",
        fromVerdict: prev.verdict,
        toVerdict: next.verdict,
        fromReason: prevReason,
        toReason: nextReason,
      });
    }
  }

  for (const prev of prevRows) {
    if (!nextByKey.has(prev.rule_key)) {
      changes.push({
        rule_key: prev.rule_key,
        kind: "removed",
        fromVerdict: prev.verdict,
        toVerdict: null,
        fromReason: prev.reason_code ?? prev.reason ?? null,
        toReason: null,
      });
    }
  }
  return changes;
}
