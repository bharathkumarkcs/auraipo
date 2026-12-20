/**
 * Note field label model for the web preview of the IC / appraisal note (Target 5).
 * Matches the Word note's four labels: Fact, Calculated, Reviewer, AI-draft.
 */

export type NoteFieldLabel = "Fact" | "Calculated" | "Reviewer" | "AI-draft";

export const NOTE_LABEL_LEGEND: ReadonlyArray<{
  label: NoteFieldLabel;
  pillClass: string;
  meaning: string;
}> = [
  { label: "Fact", pillClass: "pill pill-ok", meaning: "Accepted directly from a cited page of the offer document." },
  { label: "Calculated", pillClass: "pill pill-accent", meaning: "Computed deterministically in Decimal from accepted facts." },
  { label: "Reviewer", pillClass: "pill pill-neutral", meaning: "Entered, corrected, or decided by a human reviewer." },
  { label: "AI-draft", pillClass: "pill pill-warn", meaning: "Drafted by AI for human review; never a fact or decision." },
];

export interface NotePreviewRow {
  section: string;
  field: string;
  value: string;
  label: NoteFieldLabel;
  citation?: string;
}

export const SYNTHETIC_NOTE_PREVIEW: readonly NotePreviewRow[] = [
  { section: "Offer overview", field: "Issuer legal name", value: "TONBO SYNTHETIC IMAGING LIMITED", label: "Fact", citation: "RHP p. 1" },
  { section: "Key financials", field: "Revenue from operations (FY25)", value: "3,626.48 INR mn", label: "Fact", citation: "RHP p. 93" },
  { section: "Valuation & ratios", field: "Price to earnings (P/E, cap)", value: "31.42 times", label: "Calculated", citation: "FM-17" },
  { section: "Business overview", field: "Key strengths & risks summary", value: "Draft narrative pending reviewer edit.", label: "AI-draft", citation: "RHP pp. 112–118" },
  { section: "Recommendation", field: "Investment recommendation", value: "To be filled by the reviewer", label: "Reviewer" },
  { section: "Recommendation", field: "Proposed allotment / verdict", value: "To be filled by the reviewer", label: "Reviewer" },
];
