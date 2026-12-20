/**
 * Static Scorecard data imported strictly from measured repository reports.
 *
 * Source 1: eval\scoring\tonbo_real_scores.md (repo: eval/scoring/tonbo_real_scores.md)
 * SHA-256: f1a7d5d8425b8ba9a495d4987181e72113eac2577fa4f30dabe64c8573ecdc88
 *
 * Source 2: D:\aura-ipo-w\p2\reports\bench\blind_report.md (repo: reports/bench/blind_report.md)
 * SHA-256: 8ac88ad608536e414617f36ed038e726b6578faa8bb886d088d158653f9dd6fd
 *
 * Every figure below is a raw count or measured runtime from those two files.
 * Neither file contains computed percentages; none are invented here.
 */

export const SCORECARD_BANNER =
  "Gold set is an UNVERIFIED DRAFT. Blind results are counts only, not accuracy.";

export interface ScorecardSourceRef {
  id: string;
  label: string;
  sourcePath: string;
  sha256: string;
  statusNote: string;
}

export const SCORECARD_SOURCES: ScorecardSourceRef[] = [
  {
    id: "tonbo-draft-score",
    label: "Tonbo RHP Draft Score",
    sourcePath: "eval/scoring/tonbo_real_scores.md",
    sha256: "f1a7d5d8425b8ba9a495d4987181e72113eac2577fa4f30dabe64c8573ecdc88",
    statusNote: "Measured against DRAFT_UNVERIFIED Tonbo gold CSV (281 rows); rules written with sight of Tonbo text.",
  },
  {
    id: "blind-drhp-counts",
    label: "Blind Run Counts (HDB, Harit, Encube)",
    sourcePath: "reports/bench/blind_report.md",
    sha256: "8ac88ad608536e414617f36ed038e726b6578faa8bb886d088d158653f9dd6fd",
    statusNote: "Counts only; zero gold labels exist for these three DRHPs, so accuracy is UNSURE.",
  },
];

export interface DimensionBreakdownRow {
  dimension: "value" | "unit" | "period" | "basis" | "page";
  match: number | null;
  mismatch: number | null;
  notDisclosedMatch: number | null;
  noMapping: number;
  noPrediction: number;
}

export const TONBO_DRAFT_SCORE = {
  sourcePath: "eval/scoring/tonbo_real_scores.md",
  sourceSha256: "f1a7d5d8425b8ba9a495d4987181e72113eac2577fa4f30dabe64c8573ecdc88",
  goldStatus: "DRAFT_UNVERIFIED",
  totalDraftGoldRows: 281,
  inputs: {
    extractJsonReported: "176/176",
    extractJsonSha256: "2e4c0f099d5d70ec5ab97a58fe56eb3a98589a007158af4dcdadd9ce4d2892db",
    extractFactsJsonReported: "68/105",
    extractFactsJsonSha256: "e3807b770e08b37e6de2fd86db6c7431de9ef6d170cfe1befc5c3246b756ec17",
    goldKeyMapSha256: "4a81f459a40b28a387acd3b48ab0eb622c163195ec66ef4eaf3a590b7728c2ba",
  },
  disclosedSubtotal: 276,
  disclosed: {
    match: 116,
    mismatch: 2,
    noPrediction: 13,
    noMapping: 145,
  },
  notDisclosedSubtotal: 5,
  notDisclosed: {
    match: 5,
    mismatch: 0,
    noPrediction: 0,
    noMapping: 0,
  },
  dimensions: [
    {
      dimension: "value",
      match: 116,
      mismatch: 2,
      notDisclosedMatch: 5,
      noMapping: 145,
      noPrediction: 13,
    },
    {
      dimension: "unit",
      match: null,
      mismatch: null,
      notDisclosedMatch: null,
      noMapping: 145,
      noPrediction: 136,
    },
    {
      dimension: "period",
      match: null,
      mismatch: null,
      notDisclosedMatch: null,
      noMapping: 145,
      noPrediction: 136,
    },
    {
      dimension: "basis",
      match: null,
      mismatch: null,
      notDisclosedMatch: null,
      noMapping: 145,
      noPrediction: 136,
    },
    {
      dimension: "page",
      match: 19,
      mismatch: 12,
      notDisclosedMatch: null,
      noMapping: 145,
      noPrediction: 105,
    },
  ] satisfies DimensionBreakdownRow[],
};

export interface BlindBaselineRow {
  document: string;
  pagesRead: number;
  digital: number;
  ocr: number;
  unreadable: number;
  blank: number;
  titlePageCandidates: number;
  statementPagesRecognised: number;
  factsReturned: number;
  notDisclosed: number;
  financialCandidates: number;
  financialKeys: number;
  unmappedRows: number;
  crashes: number;
  seconds: string;
}

export const BLIND_BASELINE_COUNTS: BlindBaselineRow[] = [
  {
    document: "Encube_Ethicals_DRHP_2026-08_SEBI.pdf",
    pagesRead: 503,
    digital: 502,
    ocr: 1,
    unreadable: 0,
    blank: 0,
    titlePageCandidates: 8,
    statementPagesRecognised: 0,
    factsReturned: 14,
    notDisclosed: 3,
    financialCandidates: 0,
    financialKeys: 0,
    unmappedRows: 45,
    crashes: 0,
    seconds: "19.9",
  },
  {
    document: "HDB_DRHP_2024-10_SEBI.pdf",
    pagesRead: 713,
    digital: 712,
    ocr: 1,
    unreadable: 0,
    blank: 0,
    titlePageCandidates: 6,
    statementPagesRecognised: 1,
    factsReturned: 12,
    notDisclosed: 2,
    financialCandidates: 25,
    financialKeys: 5,
    unmappedRows: 36,
    crashes: 0,
    seconds: "12.3",
  },
  {
    document: "Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf",
    pagesRead: 546,
    digital: 522,
    ocr: 24,
    unreadable: 0,
    blank: 0,
    titlePageCandidates: 11,
    statementPagesRecognised: 2,
    factsReturned: 8,
    notDisclosed: 0,
    financialCandidates: 65,
    financialKeys: 10,
    unmappedRows: 120,
    crashes: 0,
    seconds: "7.4",
  },
];

export interface BlindGeneralisedRow {
  document: string;
  pagesChosen: number;
  recognisedByDetector: number;
  candidatesTotal: number;
  candidatesPnl: number;
  candidatesBs: number;
  candidatesCf: number;
  keys: number;
  unmappedRows: number;
  candidatesWithoutPeriod: number;
  bsFooting: string;
  incomeFooting: string;
  seconds: string;
}

export const BLIND_GENERALISED_COUNTS: BlindGeneralisedRow[] = [
  {
    document: "HDB",
    pagesChosen: 6,
    recognisedByDetector: 6,
    candidatesTotal: 250,
    candidatesPnl: 115,
    candidatesBs: 95,
    candidatesCf: 40,
    keys: 26,
    unmappedRows: 155,
    candidatesWithoutPeriod: 0,
    bsFooting: "PASS 10, FAIL 0",
    incomeFooting: "NOT_CHECKED 10",
    seconds: "29.9",
  },
  {
    document: "Harit",
    pagesChosen: 8,
    recognisedByDetector: 7,
    candidatesTotal: 275,
    candidatesPnl: 116,
    candidatesBs: 120,
    candidatesCf: 39,
    keys: 35,
    unmappedRows: 129,
    candidatesWithoutPeriod: 0,
    bsFooting: "PASS 8, FAIL 0",
    incomeFooting: "PASS 8, FAIL 0",
    seconds: "14.3",
  },
  {
    document: "Encube",
    pagesChosen: 7,
    recognisedByDetector: 7,
    candidatesTotal: 234,
    candidatesPnl: 102,
    candidatesBs: 102,
    candidatesCf: 30,
    keys: 39,
    unmappedRows: 195,
    candidatesWithoutPeriod: 0,
    bsFooting: "PASS 6, FAIL 0",
    incomeFooting: "PASS 6, FAIL 0",
    seconds: "46.1",
  },
];
