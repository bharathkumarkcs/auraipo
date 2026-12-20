/**
 * Policy quote verification status helper (Target 4, web only).
 * Kept dependency-free so it can be unit-tested directly in Node.
 */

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

const QUOTE_NEEDS_PERSON_STATUSES = new Set([
  "NOT_FOUND",
  "AMBIGUOUS",
  "TEXT_NOT_LOADED",
  "TEXT NOT LOADED",
  "TO_BE_MAPPED",
]);

/** Returns "quote needs a person to check" (or server message) when quote_status is NOT_FOUND/AMBIGUOUS/not loaded; null for LOCATED or absent fields. */
export function quoteReviewNotice(row: CheckRow | null | undefined): string | null {
  if (!row) return null;
  const status = (row.quote_status ?? row.source?.quote_status ?? "").trim().toUpperCase();
  const needsPerson = row.quote_needs_person ?? row.source?.quote_needs_person;
  const msg = (row.quote_review_message ?? row.source?.quote_review_message ?? "").trim();
  if (status === "LOCATED" && needsPerson !== true) return null;
  if (needsPerson === true || QUOTE_NEEDS_PERSON_STATUSES.has(status)) {
    return msg || "quote needs a person to check";
  }
  return null;
}

/** Returns "pack: not approved by bank" until a bank person has signed off an APPROVED pack. */
export function packApprovalNotice(
  status?: string | null,
  approvedBy?: string | null,
): string | null {
  if ((status ?? "").trim().toUpperCase() === "APPROVED" && (approvedBy ?? "").trim() !== "") {
    return null;
  }
  return "pack: not approved by bank";
}
