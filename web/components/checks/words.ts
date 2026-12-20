/** Plain words and small helpers for the Numbers and checks, Things to fix and Download screens. */
import { fetchBinaryAsset, type ComplianceRunResult, type ReadinessResult } from "../../lib/api";
import { titleCase } from "../../lib/plain-words";

// ------------------------------------------------------------------ bank checks
const RULE_NAMES: Record<string, string> = {
  BANK_HOLDING: "Bank's holding stays under the limit",
  CONFLICT_OF_INTEREST: "No conflict of interest",
  DEFAULTER_LIST: "Company is not on a defaulter list",
  DEFAULT_LOOKBACK: "No recent loan defaults",
  FREE_FLOAT: "Enough shares trade freely",
  GROUP_CONCENTRATION: "Group exposure stays under the limit",
  "INTERNAL_LIMIT.SINGLE_ISSUE": "Amount for one issue stays under the limit",
  SINGLE_ISSUE: "Amount for one issue stays under the limit",
  MIN_PROFIT_TRACK: "Profit track record is long enough",
  NET_WORTH: "Net worth meets the minimum",
  // Public regulation reference pack (SEBI, SCRR, RBI). Each row also shows its source.
  ELIGIBILITY: "Company meets SEBI's entry tests for an IPO (person confirms)",
  PRICE_BAND_CAP: "Top of the price band is at most 120% of the bottom",
  PRICE_BAND_SPREAD: "Top of the price band is at least 105% of the bottom",
  MIN_APPLICATION: "Smallest application is between ₹10,000 and ₹15,000",
  "PUB.ICDR.SME.MIN_APPLICATION": "Smallest SME application (two lots) is above ₹2 lakh",
  EMPLOYEE_DISCOUNT: "Employee discount is at most 10% of the price",
  EMPLOYEE_RESERVATION: "Employee quota is at most 5% of shares after the issue",
  ANCHOR_SHARE: "Anchor investors get at most 60% of the QIB part",
  ANCHOR_BID_DAY: "Anchor bidding opens one day before the issue",
  OPERATING_PROFIT: "Operating profit of at least ₹1 crore in 2 of the last 3 years",
  "PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR": "Enough shares offered to the public (at the lowest price)",
  "PUB.SCRR.MIN_PUBLIC_OFFER.CAP": "Enough shares offered to the public (at the highest price)",
  STATUTORY_HOLDING: "Bank's shareholding stays within the 30% legal limit",
  CME_AGGREGATE: "All stock-market exposure is at most 40% of Tier 1 capital",
  CME_DIRECT: "Direct share investments are at most 20% of Tier 1 capital",
  SINGLE_COUNTERPARTY: "Exposure to this company is at most 20% of Tier 1 capital",
  GROUP_COUNTERPARTY: "Exposure to its group is at most 25% of Tier 1 capital",
};

/** Pack status for rules taken from public law and regulation, not from the bank. */
export const PUBLIC_REFERENCE = "PUBLIC_REFERENCE";
export const PUBLIC_REFERENCE_BADGE = "Public regulation reference, not bank-approved";

export function isPublicReference(status?: string | null): boolean {
  return (status || "").toUpperCase() === PUBLIC_REFERENCE;
}

/** "IPO.FREE_FLOAT.001" -> "Enough shares trade freely"; unknown rules get readable words from the key. */
export function plainRuleName(ruleKey: string): string {
  const core = ruleKey.replace(/^IPO\./i, "").replace(/\.\d+$/, "");
  return RULE_NAMES[core] ?? RULE_NAMES[core.split(".").pop() || ""] ?? titleCase(core.replace(/[._]+/g, " "));
}

const REASONS: Record<string, string> = {
  MISSING_INPUT: "A fact this check needs has not been accepted yet.",
  BANK_POLICY_INPUT_REQUIRED: "The bank has not given its own limit for this check yet.",
  BANK_FIGURE_REQUIRED: "Needs the bank's own figures (for example Tier 1 capital and current exposure). A person must enter them.",
  ATTESTATION_REQUIRED: "A person must read the document and confirm this.",
  MISSING_CHECK: "This check has no test set yet.",
  WITHIN_LIMIT: "The value is inside the bank limit.",
  BREACH: "The value is outside the bank limit.",
  LIMIT_BREACH: "The value is outside the bank limit.",
  CONFLICT_OPEN: "Two pages give different values; choose one first.",
  STALE_INPUT: "An input is out of date.",
};

/** What a person should do about one check result, in one line, with a tone for the colour. */
export function checkNextStep(verdict?: string | null, reasonCode?: string | null): ["ok" | "info" | "warn" | "bad", string] {
  const v = (verdict || "").trim().toUpperCase().replace(/\s+/g, "_");
  const r = (reasonCode || "").trim().toUpperCase();
  if (v === "PASS") return ["ok", "Nothing to do. The deal meets this rule."];
  if (v === "FAIL") return ["bad", "The deal breaks this rule. A person must review it before any decision."];
  if (r === "BANK_FIGURE_REQUIRED") return ["info", "Enter the bank's own figures in the box above this table, then run the checks again."];
  if (r === "BANK_POLICY_INPUT_REQUIRED") return ["info", "The bank's own limit for this rule is not set yet. The policy owner adds it to the bank rule set."];
  if (r === "MISSING_INPUT") return ["info", "Accept the fact this check needs on Review facts, then run the checks again."];
  if (r === "CONFLICT_OPEN") return ["warn", "Choose one value on Facts that disagree, then run the checks again."];
  if (r === "STALE_INPUT") return ["warn", "An input changed. Run the checks again."];
  if (r === "ATTESTATION_REQUIRED") return ["warn", "A person must read the document and confirm this rule."];
  return ["warn", "A person must look at this result and decide."];
}

export function plainReason(code?: string | null, text?: string | null): string {
  if (text && text.trim()) return text.trim();
  const key = (code || "").trim().toUpperCase();
  if (!key) return "No reason given.";
  return REASONS[key] ?? titleCase(key.replace(/[._:]+/g, " ")) + ".";
}

import { quoteReviewNotice } from "../../lib/quote-status";

export { quoteReviewNotice };

export interface CheckSource {
  id: string;
  title: string;
  number?: string;
  version?: string;
  url: string;
  clause: string;
  quote: string;
  in_force_note?: string;
  encoding_note?: string;
  quote_status?: string | null;
  quote_needs_person?: boolean | null;
  quote_review_message?: string | null;
}

export interface CheckRow {
  rule_key: string;
  verdict: string;
  clause_ref?: string | null;
  threshold?: string | null;
  actual?: string | null;
  reason_code?: string | null;
  reason?: string | null;
  policy_pack_name?: string | null;
  policy_pack_status?: string | null;
  quote_status?: string | null;
  quote_needs_person?: boolean | null;
  quote_review_message?: string | null;
  source?: CheckSource | null;
}

/** The run result as the server sends it: older code calls the overall result overall_verdict, the server sends status. */
export type CheckRun = ComplianceRunResult & {
  run_id?: string;
  policy_pack_id?: string;
  status?: string;
  status_reason?: string;
  policy_pack_name?: string;
  policy_pack_status?: string;
  results?: CheckRow[];
};

export function countVerdicts(rows: CheckRow[]): { pass: number; fail: number; review: number; later: number } {
  const out = { pass: 0, fail: 0, review: 0, later: 0 };
  for (const r of rows) {
    const v = r.verdict.toUpperCase().replace(/_/g, " ");
    if (v === "PASS") out.pass += 1;
    else if (v === "FAIL") out.fail += 1;
    else if (v === "NOT YET TESTABLE") out.later += 1;
    else out.review += 1;
  }
  return out;
}

// ------------------------------------------------------------------ numbers
const FORMULAS: Record<string, string> = {
  "FM-01": "Revenue growth %", "FM-02": "EBITDA", "FM-03": "EBITDA margin %", "FM-04": "Profit margin (PAT) %",
  "FM-05": "Profit growth (PAT) %", "FM-06": "EBIT", "FM-07": "Interest cover", "FM-08": "Return on equity %",
  "FM-09": "Return on capital %", "FM-10": "Debt to equity", "FM-11": "Current ratio", "FM-12": "Days to collect payment",
  "FM-13": "Days of stock", "FM-14": "Days to pay suppliers", "FM-15": "Book value per share", "FM-16": "Market value after the issue",
  "FM-17": "Price to earnings (P/E)", "FM-18": "Price to book (P/B)", "FM-19": "Enterprise value", "FM-20": "EV to EBITDA",
  "FM-21": "Issue size (check)", "FM-22": "Share of the issue sold by existing owners %", "FM-23": "Net issue after discount",
  "FM-24": "Shares that trade freely after the issue %", "FM-25": "Bank holding %", "FM-26": "Most shares the bank can hold",
  "FM-27": "Most money for a share cap", "FM-28": "Room left under group or industry limit", "FM-29": "Limit used %",
  "FM-30": "Most the bank may put in", "FM-31": "Stop-loss price", "FM-32": "Top anchor investors' share %",
  "FM-33": "Anchor share by investor type %", "FM-34": "Anchor lock-in ends (first)", "FM-35": "Anchor lock-in ends (second)",
  "FM-36": "Shares freed on a date", "FM-37": "Applications per investor", "FM-38": "Employee discount %", "FM-39": "Unit conversion",
};

export function plainMetricName(formulaId: string): string {
  return FORMULAS[formulaId] ?? formulaId;
}

/** "MISSING_INPUT:pat" -> "Needs the fact: Pat". */
export function plainBlocked(reason?: string | null): string {
  const text = (reason || "").trim();
  if (!text) return "";
  const [code, input] = text.split(":");
  if (code.toUpperCase() === "MISSING_INPUT" && input) return `Needs the fact "${titleCase(input.replace(/_/g, " "))}" to be accepted first.`;
  if (code.toUpperCase() === "CONFLICT_OPEN" && input) return `"${titleCase(input.replace(/_/g, " "))}" has values that disagree.`;
  return plainReason(code) + (input ? ` (${input})` : "");
}

// ------------------------------------------------------------------ readiness
export interface GateRow {
  name: string;
  closed: boolean;
  blockers: string[];
}

const GATE_WORDS: Record<string, string> = {
  MANDATORY_FIELDS: "Key facts accepted",
  CONFLICTS: "No facts disagree",
  RULES_RUN: "Bank checks run",
  POLICY_APPROVED: "Bank policy approved",
  CLAIMS_CITED: "Every claim has a page",
  MAKER_CHECKER: "Maker and checker signed",
  EVIDENCE: "Facts checked",
  CALCULATIONS: "Numbers worked out",
  POLICY: "Bank checks run",
  EXCEPTIONS: "Nothing left to fix",
  REVIEW: "Signed off",
};

const BLOCKER_WORDS: Record<string, string> = {
  NO_ACCEPTED_FIELDS: "No facts accepted yet.",
  POLICY_NOT_APPROVED: "The bank's policy pack is not approved yet.",
  MAKER_CHECKER_REQUIRED: "Needs a maker and a checker sign-off.",
  CONFLICT_OPEN: "Some facts still disagree.",
  RULES_NOT_RUN: "Bank checks have not been run.",
};

export function plainGateName(name: string): string {
  return GATE_WORDS[name.toUpperCase()] ?? titleCase(name.replace(/_/g, " "));
}

export function plainBlocker(code: string): string {
  const key = code.split(":")[0].toUpperCase();
  return BLOCKER_WORDS[key] ?? titleCase(code.replace(/[_:]+/g, " ")) + ".";
}

/** The server sends gates as a list of {name, closed, blockers}; older code expected a name -> status map. Accept both. */
export function readGates(result: ReadinessResult | null | undefined): GateRow[] {
  const raw: unknown = result?.gates;
  if (Array.isArray(raw)) {
    return raw
      .filter((g): g is Record<string, unknown> => !!g && typeof g === "object")
      .map((g) => ({
        name: String(g.name ?? ""),
        closed: g.closed === true || String(g.status ?? "").toUpperCase() === "CLOSED",
        blockers: Array.isArray(g.blockers) ? g.blockers.map(String) : [],
      }));
  }
  if (raw && typeof raw === "object") {
    return Object.entries(raw as Record<string, unknown>).map(([name, status]) => ({
      name,
      closed: String(status).toUpperCase() === "CLOSED",
      blockers: [],
    }));
  }
  return [];
}

// ------------------------------------------------------------------ files
/** Draft download. The route treats a missing `final` as a final export, so drafts must say final=false. */
export function downloadDraftAsset(actingUser: string, outputId: string) {
  return fetchBinaryAsset(`/api/v1/outputs/${encodeURIComponent(outputId)}/download?final=false`, { actingUser });
}

const EXT_BY_TYPE: Array<[RegExp, string]> = [
  [/spreadsheetml/, "xlsx"],
  [/wordprocessingml/, "docx"],
  [/pdf/, "pdf"],
  [/json/, "json"],
  [/csv/, "csv"],
];

export function saveBlob(blob: Blob, baseName: string): void {
  const ext = EXT_BY_TYPE.find(([re]) => re.test(blob.type))?.[1] ?? "bin";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${baseName.replace(/[^\w.-]+/g, "_")}.${ext}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function shortDate(iso?: string | null): string {
  if (!iso) return "Not available";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
