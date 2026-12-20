export interface SyntheticGateSummary {
  name: string;
  status: "CLOSED" | "OPEN" | "PENDING";
  detail: string;
}

export interface SyntheticDocumentTile {
  id: string;
  origin: "SYNTHETIC";
  docType: string;
  title: string;
  checksumShort: string;
  version: string;
  docDate: string;
  receivedAt: string;
  confidentiality: "PUBLIC" | "INTERNAL" | "CONFIDENTIAL";
  licenceNote: string;
  ocrStatus: "DIGITAL" | "OCR" | "MISSING";
  tier: string;
  missingMandatory: boolean;
}

export interface SyntheticBBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface SyntheticFieldCandidate {
  id: string;
  reader: string;
  sourceLabel: string;
  tier: string;
  printedValue: string;
  canonicalValue: string;
  unit: string;
  pageNumber: number;
  confidence: string;
}

export interface SyntheticFieldItem {
  id: string;
  origin: "SYNTHETIC";
  key: string;
  group: string;
  label: string;
  status: "AGREED" | "NEEDS_REVIEW" | "CONFLICT" | "MISSING" | "STALE";
  badge: "FACT" | "CONFLICT" | "STALE" | "N/A";
  printedValue: string;
  canonicalValue: string;
  unit: string;
  period: string;
  basis: string;
  scope: string;
  confidence: string;
  pageNumber: number;
  bbox: SyntheticBBox;
  candidates: SyntheticFieldCandidate[];
}

export interface SyntheticConflictCard {
  id: string;
  origin: "SYNTHETIC";
  fieldKey: string;
  fieldLabel: string;
  causes: string[];
  status: "OPEN" | "DECIDED";
  chosenCandidateId: string | null;
  decisionReason: string;
  cards: Array<{
    candidateId: string;
    source: string;
    tier: string;
    pageNumber: number;
    retrievedAt: string;
    basis: string;
    valueDisplay: string;
    canonicalValue: string;
  }>;
}

export interface SyntheticMetricItem {
  id: string;
  origin: "SYNTHETIC";
  code: string;
  name: string;
  formulaExpr: string;
  basis: "floor" | "cap" | "final";
  version: number;
  valueCanonical: string;
  unit: string;
  status: "OK" | "BLOCKED";
  blockedReason?: string;
  operands: Array<{
    fieldKey: string;
    label: string;
    valueCanonical: string;
    pageNumber: number;
  }>;
}

export interface SyntheticExceptionItem {
  id: string;
  origin: "SYNTHETIC";
  category:
    | "MISSING_DOC"
    | "OCR_UNREADABLE"
    | "CONFLICT_OPEN"
    | "CALC_BLOCKED"
    | "POLICY_FAIL"
    | "STALE_INPUT";
  severity: "HIGH" | "MEDIUM" | "LOW";
  item: string;
  targetRoute: string;
  owner: string;
  status: "OPEN" | "RESOLVED";
  ageLabel: string;
}

export interface SyntheticOutputItem {
  id: string;
  origin: "SYNTHETIC";
  kind: "excel" | "note_docx" | "exceptions" | "audit";
  title: string;
  version: string;
  builtAt: string;
  sha256Short: string;
  crossCheckStatus: "PASS" | "TWIN_MISMATCH" | "PENDING";
}

export const SYNTHETIC_DEAL = {
  id: "deal-synthetic-001",
  origin: "SYNTHETIC" as const,
  name: "SYNTHETIC Sample IPO Deal",
  issuer: "SYNTHETIC Issuer Ltd",
  board: "MAINBOARD" as const,
  state: "IN_REVIEW",
  gates: [
    { name: "Evidence", status: "OPEN", detail: "1 mandatory document missing" },
    { name: "Conflicts", status: "OPEN", detail: "1 open conflict" },
    { name: "Calculations", status: "OPEN", detail: "1 blocked metric" },
    { name: "Policy", status: "PENDING", detail: "Awaiting final calc run" },
    { name: "Exceptions", status: "OPEN", detail: "6 open exceptions" },
    { name: "Review", status: "PENDING", detail: "Maker sign-off pending" },
  ] satisfies SyntheticGateSummary[],
};

export const SYNTHETIC_DOCUMENTS: SyntheticDocumentTile[] = [
  {
    id: "doc-syn-rhp",
    origin: "SYNTHETIC",
    docType: "RHP",
    title: "Red Herring Prospectus (SYNTHETIC)",
    checksumShort: "a1b2c3d4e5f6",
    version: "v1.0",
    docDate: "2026-10-15",
    receivedAt: "2026-10-16T09:15:00Z",
    confidentiality: "PUBLIC",
    licenceNote: "Public SEBI filing (SYNTHETIC placeholder)",
    ocrStatus: "DIGITAL",
    tier: "TIER_1_OFFER_DOC",
    missingMandatory: false,
  },
  {
    id: "doc-syn-anchor",
    origin: "SYNTHETIC",
    docType: "ANCHOR_LETTER",
    title: "Anchor Allocation Letter (SYNTHETIC)",
    checksumShort: "f9e8d7c6b5a4",
    version: "v1.0",
    docDate: "2026-10-17",
    receivedAt: "2026-10-17T18:00:00Z",
    confidentiality: "PUBLIC",
    licenceNote: "Exchange notice (SYNTHETIC placeholder)",
    ocrStatus: "DIGITAL",
    tier: "TIER_2_EXCHANGE",
    missingMandatory: false,
  },
  {
    id: "doc-syn-price-ad",
    origin: "SYNTHETIC",
    docType: "PRICE_BAND_AD",
    title: "Price Band Advertisement Scan (SYNTHETIC)",
    checksumShort: "112233445566",
    version: "v1.0",
    docDate: "2026-10-14",
    receivedAt: "2026-10-15T11:30:00Z",
    confidentiality: "PUBLIC",
    licenceNote: "Scanned ad fixture (SYNTHETIC)",
    ocrStatus: "OCR",
    tier: "TIER_3_PRESS",
    missingMandatory: false,
  },
  {
    id: "doc-syn-rating",
    origin: "SYNTHETIC",
    docType: "RATING_RATIONALE",
    title: "Credit Rating Rationale (SYNTHETIC)",
    checksumShort: "—",
    version: "—",
    docDate: "—",
    receivedAt: "—",
    confidentiality: "CONFIDENTIAL",
    licenceNote: "Pending upload",
    ocrStatus: "MISSING",
    tier: "TIER_2_AGENCY",
    missingMandatory: true,
  },
];

export const SYNTHETIC_FIELDS: SyntheticFieldItem[] = [
  {
    id: "fld-syn-rev",
    origin: "SYNTHETIC",
    key: "financials.revenue_from_operations",
    group: "Restated Financials",
    label: "Revenue from operations (FY25)",
    status: "AGREED",
    badge: "FACT",
    printedValue: "3,626.48 (₹ mn)",
    canonicalValue: "3626480000",
    unit: "INR",
    period: "FY25",
    basis: "restated",
    scope: "consolidated",
    confidence: "0.98",
    pageNumber: 93,
    bbox: { x: 160, y: 310, w: 680, h: 95 },
    candidates: [
      {
        id: "cand-rev-a",
        reader: "Reader A (pdfplumber)",
        sourceLabel: "RHP p.93 Restated P&L",
        tier: "TIER_1_OFFER_DOC",
        printedValue: "3,626.48 (₹ mn)",
        canonicalValue: "3626480000",
        unit: "INR",
        pageNumber: 93,
        confidence: "0.98",
      },
      {
        id: "cand-rev-b",
        reader: "Reader B (Docling)",
        sourceLabel: "RHP p.93 Restated P&L",
        tier: "TIER_1_OFFER_DOC",
        printedValue: "3,626.48 (₹ mn)",
        canonicalValue: "3626480000",
        unit: "INR",
        pageNumber: 93,
        confidence: "0.96",
      },
    ],
  },
  {
    id: "fld-syn-pat",
    origin: "SYNTHETIC",
    key: "financials.pat",
    group: "Restated Financials",
    label: "Profit After Tax (FY25)",
    status: "CONFLICT",
    badge: "CONFLICT",
    printedValue: "420.15 vs 418.90 (₹ mn)",
    canonicalValue: "420150000",
    unit: "INR",
    period: "FY25",
    basis: "restated",
    scope: "consolidated",
    confidence: "0.84",
    pageNumber: 333,
    bbox: { x: 160, y: 520, w: 680, h: 90 },
    candidates: [
      {
        id: "cand-pat-1",
        reader: "Reader A (RHP Restated)",
        sourceLabel: "RHP p.333 Consolidated P&L",
        tier: "TIER_1_OFFER_DOC",
        printedValue: "420.15 (₹ mn)",
        canonicalValue: "420150000",
        unit: "INR",
        pageNumber: 333,
        confidence: "0.95",
      },
      {
        id: "cand-pat-2",
        reader: "Reader A (Summary Table)",
        sourceLabel: "RHP p.48 Summary Financials",
        tier: "TIER_1_OFFER_DOC",
        printedValue: "418.90 (₹ mn)",
        canonicalValue: "418900000",
        unit: "INR",
        pageNumber: 48,
        confidence: "0.89",
      },
    ],
  },
  {
    id: "fld-syn-cap",
    origin: "SYNTHETIC",
    key: "offer.price_band_cap",
    group: "Offer Structure",
    label: "Price Band Cap (per equity share)",
    status: "NEEDS_REVIEW",
    badge: "FACT",
    printedValue: "₹500",
    canonicalValue: "500",
    unit: "INR",
    period: "OFFER",
    basis: "offer",
    scope: "issue",
    confidence: "0.91",
    pageNumber: 1,
    bbox: { x: 200, y: 210, w: 580, h: 110 },
    candidates: [
      {
        id: "cand-cap-1",
        reader: "OCR (RapidOCR)",
        sourceLabel: "Price Band Ad p.1",
        tier: "TIER_3_PRESS",
        printedValue: "₹500",
        canonicalValue: "500",
        unit: "INR",
        pageNumber: 1,
        confidence: "0.91",
      },
    ],
  },
  {
    id: "fld-syn-netdebt",
    origin: "SYNTHETIC",
    key: "financials.net_debt",
    group: "Balance Sheet",
    label: "Net Debt (FY25)",
    status: "STALE",
    badge: "STALE",
    printedValue: "150.00 (₹ mn)",
    canonicalValue: "150000000",
    unit: "INR",
    period: "FY25",
    basis: "restated",
    scope: "consolidated",
    confidence: "0.87",
    pageNumber: 340,
    bbox: { x: 160, y: 690, w: 680, h: 80 },
    candidates: [],
  },
];

export const SYNTHETIC_CONFLICTS: SyntheticConflictCard[] = [
  {
    id: "cnf-syn-01",
    origin: "SYNTHETIC",
    fieldKey: "financials.pat",
    fieldLabel: "Profit After Tax (FY25) — SYNTHETIC Conflict",
    causes: ["VALUE_MISMATCH", "ROUNDING_DIFFERENCE"],
    status: "OPEN",
    chosenCandidateId: null,
    decisionReason: "",
    cards: [
      {
        candidateId: "cand-pat-1",
        source: "RHP p.333 Restated Consolidated Statement of Profit & Loss",
        tier: "TIER_1_OFFER_DOC",
        pageNumber: 333,
        retrievedAt: "2026-10-16T09:16:00Z",
        basis: "restated / consolidated",
        valueDisplay: "420.15 ₹ mn",
        canonicalValue: "420150000",
      },
      {
        candidateId: "cand-pat-2",
        source: "RHP p.48 Summary Financial Information",
        tier: "TIER_1_OFFER_DOC",
        pageNumber: 48,
        retrievedAt: "2026-10-16T09:16:00Z",
        basis: "restated / consolidated",
        valueDisplay: "418.90 ₹ mn",
        canonicalValue: "418900000",
      },
    ],
  },
];

export const SYNTHETIC_METRICS: SyntheticMetricItem[] = [
  {
    id: "met-syn-01",
    origin: "SYNTHETIC",
    code: "FM-01",
    name: "Post-Issue Market Cap (SYNTHETIC)",
    formulaExpr: "post_issue_shares * offer_price",
    basis: "cap",
    version: 1,
    valueCanonical: "25000000000",
    unit: "INR",
    status: "OK",
    operands: [
      {
        fieldKey: "offer.price_band_cap",
        label: "Price Band Cap",
        valueCanonical: "500",
        pageNumber: 1,
      },
      {
        fieldKey: "offer.post_issue_shares",
        label: "Post-issue Shares (SYNTHETIC)",
        valueCanonical: "50000000",
        pageNumber: 12,
      },
    ],
  },
  {
    id: "met-syn-02",
    origin: "SYNTHETIC",
    code: "FM-12",
    name: "P/E Multiple on FY25 PAT (SYNTHETIC)",
    formulaExpr: "post_issue_market_cap / pat_fy25",
    basis: "cap",
    version: 1,
    valueCanonical: "TO_BE_MAPPED",
    unit: "RATIO",
    status: "BLOCKED",
    blockedReason: "CONFLICT_OPEN on financials.pat (resolve in Conflict Court)",
    operands: [
      {
        fieldKey: "financials.pat",
        label: "PAT (FY25)",
        valueCanonical: "CONFLICT",
        pageNumber: 333,
      },
    ],
  },
];

export const SYNTHETIC_EXCEPTIONS: SyntheticExceptionItem[] = [
  {
    id: "exc-syn-1",
    origin: "SYNTHETIC",
    category: "MISSING_DOC",
    severity: "HIGH",
    item: "Credit Rating Rationale missing (SYNTHETIC)",
    targetRoute: "/deal-room/",
    owner: "u-maker",
    status: "OPEN",
    ageLabel: "2h",
  },
  {
    id: "exc-syn-2",
    origin: "SYNTHETIC",
    category: "OCR_UNREADABLE",
    severity: "MEDIUM",
    item: "Price Band Ad footnote requires verification (SYNTHETIC)",
    targetRoute: "/evidence-map/",
    owner: "u-maker",
    status: "OPEN",
    ageLabel: "2h",
  },
  {
    id: "exc-syn-3",
    origin: "SYNTHETIC",
    category: "CONFLICT_OPEN",
    severity: "HIGH",
    item: "financials.pat differs between p.333 and p.48 (SYNTHETIC)",
    targetRoute: "/conflict-court/",
    owner: "u-checker",
    status: "OPEN",
    ageLabel: "1h",
  },
  {
    id: "exc-syn-4",
    origin: "SYNTHETIC",
    category: "CALC_BLOCKED",
    severity: "HIGH",
    item: "FM-12 P/E Multiple blocked by open PAT conflict (SYNTHETIC)",
    targetRoute: "/calculations/",
    owner: "u-maker",
    status: "OPEN",
    ageLabel: "1h",
  },
  {
    id: "exc-syn-5",
    origin: "SYNTHETIC",
    category: "POLICY_FAIL",
    severity: "MEDIUM",
    item: "Policy run pending resolved calculations (SYNTHETIC)",
    targetRoute: "/calculations/",
    owner: "u-policy",
    status: "OPEN",
    ageLabel: "1h",
  },
  {
    id: "exc-syn-6",
    origin: "SYNTHETIC",
    category: "STALE_INPUT",
    severity: "LOW",
    item: "financials.net_debt marked STALE after schedule update (SYNTHETIC)",
    targetRoute: "/evidence-map/",
    owner: "u-maker",
    status: "OPEN",
    ageLabel: "45m",
  },
];

export const SYNTHETIC_OUTPUTS: SyntheticOutputItem[] = [
  {
    id: "out-syn-excel",
    origin: "SYNTHETIC",
    kind: "excel",
    title: "Excel Working Pack (SYNTHETIC)",
    version: "v0.1-draft",
    builtAt: "2026-10-17T18:30:00Z",
    sha256Short: "88aa77bb66cc",
    crossCheckStatus: "PENDING",
  },
  {
    id: "out-syn-note",
    origin: "SYNTHETIC",
    kind: "note_docx",
    title: "IC Appraisal Note DOCX/PDF (SYNTHETIC)",
    version: "v0.1-draft",
    builtAt: "2026-10-17T18:31:00Z",
    sha256Short: "55ee44dd33cc",
    crossCheckStatus: "PENDING",
  },
  {
    id: "out-syn-exc",
    origin: "SYNTHETIC",
    kind: "exceptions",
    title: "Exception Report (SYNTHETIC)",
    version: "v0.1-draft",
    builtAt: "2026-10-17T18:31:30Z",
    sha256Short: "22ff11ee00aa",
    crossCheckStatus: "PASS",
  },
  {
    id: "out-syn-audit",
    origin: "SYNTHETIC",
    kind: "audit",
    title: "Audit Pack Export (SYNTHETIC)",
    version: "v0.1-draft",
    builtAt: "2026-10-17T18:32:00Z",
    sha256Short: "99cc88bb77aa",
    crossCheckStatus: "PASS",
  },
];
