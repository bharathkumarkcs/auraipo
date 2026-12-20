/**
 * P17 item 5: the four provenance labels. Every number and paragraph on a review screen
 * carries exactly one of them, so a reader always knows who stands behind it.
 */

export type Provenance =
  | "VERIFIED_FACT"
  | "SYSTEM_CALCULATION"
  | "AI_NARRATIVE"
  | "REVIEWER_JUDGEMENT";

export const PROVENANCE_LABEL: Record<Provenance, string> = {
  VERIFIED_FACT: "verified fact",
  SYSTEM_CALCULATION: "system calculation",
  AI_NARRATIVE: "AI narrative",
  REVIEWER_JUDGEMENT: "reviewer judgement",
};

/** CSS pill class per label; the text is always shown too, so colour is never the only signal. */
export const PROVENANCE_PILL: Record<Provenance, string> = {
  VERIFIED_FACT: "pill pill-ok",
  SYSTEM_CALCULATION: "pill pill-accent",
  AI_NARRATIVE: "pill pill-warn",
  REVIEWER_JUDGEMENT: "pill pill-neutral",
};

export interface AcceptedFieldState {
  state: string;
  accepted: {
    version: number;
    candidate_id: string | null;
    not_available: boolean;
    reason: string | null;
  } | null;
}

/**
 * Label for an evidence field. A value accepted as read from the document is a verified fact.
 * A correction, a later version or a "Not available" decision is the reviewer's judgement.
 * A field nobody has decided yet has no label: it is shown as awaiting review.
 */
export function fieldProvenance(field: AcceptedFieldState): Provenance | null {
  const accepted = field.accepted;
  if (field.state === "NOT_AVAILABLE" || accepted?.not_available) return "REVIEWER_JUDGEMENT";
  if (!accepted) return null;
  if (accepted.version > 1 || accepted.candidate_id === null) return "REVIEWER_JUDGEMENT";
  return "VERIFIED_FACT";
}

/** Label for any other block on a review screen. */
export function blockProvenance(kind: "metric" | "policy_result" | "narrative" | "override"): Provenance {
  switch (kind) {
    case "metric":
    case "policy_result":
      return "SYSTEM_CALCULATION";
    case "narrative":
      return "AI_NARRATIVE";
    case "override":
      return "REVIEWER_JUDGEMENT";
  }
}
