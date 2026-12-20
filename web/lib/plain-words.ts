/** Plain words for the codes the backend returns. The codes stay unchanged in the API; only the screen text is simpler. */

export type Tone = "ok" | "attn" | "crit" | "info" | "neutral" | "brand";

export interface PlainStatus {
  tone: Tone;
  word: string;
  hint: string;
}

const VERDICTS: Record<string, PlainStatus> = {
  PASS: { tone: "ok", word: "Pass", hint: "Meets the bank rule." },
  FAIL: { tone: "crit", word: "Fail", hint: "Breaks the bank rule." },
  CONDITIONAL: { tone: "attn", word: "Pass with conditions", hint: "Meets the rule only if the listed conditions hold." },
  "MANUAL REVIEW": { tone: "attn", word: "Needs review", hint: "A person must look at this." },
  MANUAL_REVIEW: { tone: "attn", word: "Needs review", hint: "A person must look at this." },
  NOT_YET_TESTABLE: { tone: "neutral", word: "Waiting for input", hint: "This check needs a bank limit, a bank figure or an accepted fact first." },
};

export function plainVerdict(code?: string | null): PlainStatus {
  const key = (code || "").trim().toUpperCase();
  return VERDICTS[key] ?? { tone: "neutral", word: key ? titleCase(key) : "Not run", hint: "" };
}

const EXCEPTION_KINDS: Record<string, string> = {
  MISSING_DOC: "A document is missing",
  OCR_UNREADABLE: "A page can't be read",
  CONFLICT_OPEN: "Facts disagree",
  CALC_BLOCKED: "A number can't be worked out",
  POLICY_FAIL: "A bank check failed",
  STALE_INPUT: "Data is out of date",
};

export function plainExceptionKind(code?: string | null): string {
  const key = (code || "").trim().toUpperCase();
  return EXCEPTION_KINDS[key] ?? titleCase(key || "Other");
}

export function severityTone(severity?: string | null): Tone {
  const s = (severity || "").toUpperCase();
  if (s === "CRITICAL" || s === "HIGH" || s === "BLOCKER") return "crit";
  if (s === "MEDIUM" || s === "WARN" || s === "WARNING") return "attn";
  return "neutral";
}

const GATES: Record<string, string> = {
  Evidence: "Facts checked",
  Conflicts: "No facts disagree",
  Calculations: "Numbers worked out",
  Policy: "Bank checks run",
  Exceptions: "Nothing left to fix",
  Review: "Signed off",
};

export function plainGate(name: string): string {
  const hit = Object.keys(GATES).find((k) => k.toLowerCase() === name.trim().toLowerCase());
  return hit ? GATES[hit] : titleCase(name);
}

const FIELD_STATES: Record<string, PlainStatus> = {
  ACCEPTED: { tone: "ok", word: "Accepted", hint: "A person accepted this value." },
  OPEN: { tone: "attn", word: "To review", hint: "Nobody has accepted a value yet." },
  NOT_AVAILABLE: { tone: "neutral", word: "Not in document", hint: "Marked as not available." },
};

export function plainFieldState(state?: string | null): PlainStatus {
  const key = (state || "").trim().toUpperCase();
  return FIELD_STATES[key] ?? { tone: "neutral", word: titleCase(key || "Unknown"), hint: "" };
}

export function plainJobStatus(status?: string | null): PlainStatus {
  const s = (status || "").toUpperCase();
  if (s === "DONE" || s === "SUCCEEDED" || s === "COMPLETED") return { tone: "ok", word: "Done", hint: "" };
  if (s === "FAILED" || s === "ERROR") return { tone: "crit", word: "Failed", hint: "" };
  if (s === "PROCESSING" || s === "RUNNING") return { tone: "info", word: "Reading", hint: "" };
  if (s === "PENDING" || s === "QUEUED") return { tone: "attn", word: "Waiting", hint: "" };
  return { tone: "neutral", word: titleCase(s || "Not started"), hint: "" };
}

/** "issue.price_band_upper" -> "Price band upper"; the group goes in its own column. */
export function plainFieldName(fieldKey: string): string {
  const known = knownFieldName(fieldKey);
  if (known) return known;
  const last = fieldKey.split(".").pop() || fieldKey;
  return titleCase(last.replace(/[_-]+/g, " "));
}

export function plainGroupName(group: string): string {
  return titleCase(group.replace(/[_.-]+/g, " "));
}

export function titleCase(text: string): string {
  const lower = text.replace(/[_]+/g, " ").trim().toLowerCase();
  return lower ? lower.charAt(0).toUpperCase() + lower.slice(1) : "";
}

/** Readable text for a confidence that the API sends as a decimal string between 0 and 1. */
export function plainConfidence(confidence?: string | number | null): { word: string; tone: Tone } {
  if (confidence === null || confidence === undefined || confidence === "") return { word: "Unknown", tone: "neutral" };
  const text = String(confidence).trim();
  const match = /^(0(?:\.\d+)?|1(?:\.0+)?)$/.exec(text);
  if (!match) return { word: text, tone: "neutral" };
  // Compare as text-derived integers (hundredths) so no floating point is used for the decision.
  const [whole, frac = ""] = text.split(".");
  const hundredths = Number(whole) * 100 + Number((frac + "00").slice(0, 2));
  const word = `${hundredths}%`;
  if (hundredths >= 90) return { word, tone: "ok" };
  if (hundredths >= 70) return { word, tone: "attn" };
  return { word, tone: "crit" };
}

/** Plain names for the facts people look at most. The field keys stay unchanged in the API.
 *  Both the reader's names (for example cf.net_cash_operating) and the field dictionary's names
 *  (for example fin.cfo) are listed, because both reach the screen. */
export const FIELD_NAMES: Readonly<Record<string, string>> = {
  // The offer
  "issue.price_floor": "Price band: lowest price",
  "issue.price_band_floor": "Price band: lowest price",
  "issue.price_cap": "Price band: highest price",
  "issue.price_band_cap": "Price band: highest price",
  "issue.price_final": "Final issue price",
  "issue.final_price": "Final issue price",
  "issue.lot_size": "Lot size (smallest bid, in shares)",
  "issue.min_application_amount": "Smallest bid amount",
  "issue.face_value": "Face value per share",
  "issue.open_date": "Offer opens on",
  "issue.bid_open_date": "Offer opens on",
  "issue.close_date": "Offer closes on",
  "issue.bid_close_date": "Offer closes on",
  "issue.anchor_bid_date": "Anchor investor bidding date",
  "issue.anchor_bidding_date": "Anchor investor bidding date",
  "issue.employee_discount_per_share": "Employee discount per share",
  "issue.fresh_issue_amount": "New shares: money raised",
  "issue.fresh_shares": "New shares issued",
  "issue.ofs_shares": "Shares sold by existing owners (offer for sale)",
  "issue.ofs_value": "Offer for sale: amount",
  "issue.ofs_amount": "Offer for sale: amount",
  "issue.total_size_gross": "Total offer size",
  "issue.pre_offer_shares": "Shares before the offer",
  "issue.post_offer_shares": "Shares after the offer",
  "issue.qib_pct": "Share for big institutions (QIB)",
  "issue.nii_pct": "Share for high-value investors (NII)",
  "issue.retail_pct": "Share for retail investors",
  "issue.anchor_portion_shares": "Shares kept for anchor investors",
  "issue.offer_expenses": "Offer expenses",
  "issue.type": "Type of offer",
  // Capital
  "cap.pre_issue_shares": "Shares before the offer",
  "cap.post_issue_shares": "Shares after the offer",
  "cap.promoter_pre_pct": "Promoters' share before the offer",
  "cap.promoter_post_pct": "Promoters' share after the offer",
  "cap.public_post_pct": "Public share after the offer",
  "holding.pre_offer_shares": "Shares held before the offer",
  "holding.pre_offer_pct": "Holding before the offer (%)",
  "offer.selling_shareholder_shares": "Shares this owner sells",
  "offer.weighted_avg_cost": "Average cost per share paid by this owner",
  // The company
  "issuer.legal_name": "Company name",
  "issuer.industry": "Industry",
  "issuer.cin": "Company registration number (CIN)",
  "issuer.promoters": "Promoters (founders and owners)",
  "issuer.brlm": "Lead managers (banks running the offer)",
  "issuer.registrar": "Registrar",
  "issuer.listing_exchanges": "Stock exchanges",
  "issuer.statutory_auditor": "Auditor",
  "issuer.registered_office": "Registered office",
  // Balance sheet
  "bs.cash_and_bank": "Cash and bank balances",
  "fin.cash_equivalents": "Cash and bank balances",
  "bs.cwip": "Capital work in progress (CWIP)",
  "bs.ppe": "Property, plant and equipment",
  "bs.total_assets": "Total assets",
  "fin.total_assets": "Total assets",
  "bs.total_equity": "Net worth (total equity)",
  "fin.total_equity": "Net worth (total equity)",
  "fin.net_worth": "Net worth",
  "bs.long_term_borrowings": "Long-term loans",
  "fin.borrowings_noncurrent": "Long-term loans",
  "bs.short_term_borrowings": "Short-term loans",
  "fin.borrowings_current": "Short-term loans",
  "bs.trade_receivables": "Money owed by customers",
  "bs.inventories": "Stock (inventories)",
  "bs.total_current_assets": "Current assets",
  "bs.total_current_liabilities": "Current liabilities",
  "bs.equity_share_capital": "Share capital",
  "bs.other_equity": "Other equity (reserves)",
  // Profit and loss
  "fin.revenue_from_operations": "Revenue from operations (sales)",
  "fin.pat": "Profit after tax",
  "fin.pbt": "Profit before tax",
  "fin.ebitda": "Operating profit (EBITDA)",
  "fin.finance_costs": "Interest costs",
  "fin.depreciation_amortisation": "Depreciation",
  "fin.other_income": "Other income",
  // Cash flow
  "cf.net_cash_operating": "Cash from operations (CFO)",
  "fin.cfo": "Cash from operations (CFO)",
  "cf.net_cash_investing": "Cash used in investing (CFI)",
  "fin.cfi": "Cash used in investing (CFI)",
  "cf.net_cash_financing": "Cash from financing (CFF)",
  "fin.cff": "Cash from financing (CFF)",
  "cf.profit_before_tax": "Profit before tax (cash flow page)",
  // Valuation and ratios
  "val.pe_at_floor_disclosed": "Price to earnings at the lowest price (P/E)",
  "val.pe_at_cap_disclosed": "Price to earnings at the highest price (P/E)",
  "valuation.pe_at_cap_price": "Price to earnings at the highest price (P/E)",
  "valuation.peer_pe_average": "Similar companies: average P/E",
  "valuation.eps_diluted_weighted_avg": "Earnings per share (diluted)",
  "valuation.ronw_weighted_avg": "Return on net worth (average)",
  "ratio.ronw_disclosed": "Return on net worth",
  "ratio.nav_per_share_disclosed": "Net asset value per share",
  "objects.purpose": "What the money will be used for",
};

/** Plain name for a field key. A part in square brackets (a person, date or row) is kept. */
export function knownFieldName(fieldKey: string): string | null {
  const bracket = fieldKey.indexOf("[");
  const base = bracket >= 0 ? fieldKey.slice(0, bracket) : fieldKey;
  const name = FIELD_NAMES[base];
  if (!name) return null;
  if (bracket < 0) return name;
  const detail = fieldKey.slice(bracket + 1).replace(/\]$/, "").trim();
  return detail ? `${name}: ${detail}` : name;
}
