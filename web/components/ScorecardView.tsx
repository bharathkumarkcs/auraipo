"use client";

/** Quality scorecard: how often the readers agree with a draft answer key. Counts only, never a
 *  percentage, and never called accuracy: the answer key is not checked by a person yet. */
import {
  BLIND_BASELINE_COUNTS,
  BLIND_GENERALISED_COUNTS,
  SCORECARD_BANNER,
  SCORECARD_SOURCES,
  TONBO_DRAFT_SCORE,
  type BlindBaselineRow,
  type BlindGeneralisedRow,
  type DimensionBreakdownRow,
  type ScorecardSourceRef,
} from "../lib/scorecard-data";
import { DataTable, type Column } from "./table";
import { Alert, Badge, Card, Facts, PageHead, Tiles } from "./x";

const DIMENSION_WORDS: Record<DimensionBreakdownRow["dimension"], string> = {
  value: "Value",
  unit: "Unit",
  period: "Period",
  basis: "Basis",
  page: "Page cited",
};

const show = (n: number | null): string => (n === null ? "Not measured" : String(n));

const DIMENSION_COLUMNS: Column<DimensionBreakdownRow>[] = [
  { key: "dimension", label: "What was compared", render: (r) => DIMENSION_WORDS[r.dimension], sortValue: (r) => r.dimension },
  { key: "match", label: "Same as draft", render: (r) => show(r.match), sortValue: (r) => r.match ?? -1, num: true },
  { key: "mismatch", label: "Different", render: (r) => show(r.mismatch), sortValue: (r) => r.mismatch ?? -1, num: true },
  { key: "nd", label: "Correctly not in document", render: (r) => show(r.notDisclosedMatch), num: true },
  { key: "noMapping", label: "No rule yet", render: (r) => r.noMapping, sortValue: (r) => r.noMapping, num: true },
  { key: "noPrediction", label: "Nothing read", render: (r) => r.noPrediction, sortValue: (r) => r.noPrediction, num: true },
];

const BASELINE_COLUMNS: Column<BlindBaselineRow>[] = [
  { key: "doc", label: "Document", render: (r) => <span className="u-strong">{r.document}</span>, sortValue: (r) => r.document },
  { key: "pages", label: "Pages read", render: (r) => r.pagesRead, sortValue: (r) => r.pagesRead, num: true },
  { key: "facts", label: "Facts found", render: (r) => r.factsReturned, sortValue: (r) => r.factsReturned, num: true },
  { key: "fin", label: "Financial values", render: (r) => r.financialCandidates, sortValue: (r) => r.financialCandidates, num: true },
  { key: "crashes", label: "Crashes", render: (r) => r.crashes, sortValue: (r) => r.crashes, num: true },
  { key: "secs", label: "Seconds", render: (r) => r.seconds, num: true },
];

const GENERALISED_COLUMNS: Column<BlindGeneralisedRow>[] = [
  { key: "doc", label: "Document", render: (r) => <span className="u-strong">{r.document}</span>, sortValue: (r) => r.document },
  { key: "pages", label: "Statement pages found", render: (r) => `${r.recognisedByDetector} of ${r.pagesChosen}`, num: true },
  { key: "cands", label: "Financial values", render: (r) => r.candidatesTotal, sortValue: (r) => r.candidatesTotal, num: true },
  { key: "keys", label: "Fields filled", render: (r) => r.keys, sortValue: (r) => r.keys, num: true },
  { key: "unmapped", label: "Rows with no rule", render: (r) => r.unmappedRows, sortValue: (r) => r.unmappedRows, num: true },
  { key: "secs", label: "Seconds", render: (r) => r.seconds, num: true },
];

const SOURCE_COLUMNS: Column<ScorecardSourceRef>[] = [
  { key: "label", label: "Data", render: (r) => r.label, sortValue: (r) => r.label },
  { key: "path", label: "Source file", render: (r) => <code>{r.sourcePath}</code>, sortValue: (r) => r.sourcePath },
];

function BaselineDetail({ row }: { row: BlindBaselineRow }) {
  return (
    <Facts
      items={[
        ["Digital pages", row.digital],
        ["Scanned pages (OCR)", row.ocr],
        ["Unreadable pages", row.unreadable],
        ["Blank pages", row.blank],
        ["Title page candidates", row.titlePageCandidates],
        ["Statement pages found", row.statementPagesRecognised],
        ["Facts marked not in document", row.notDisclosed],
        ["Financial fields filled", row.financialKeys],
        ["Rows with no rule", row.unmappedRows],
      ]}
    />
  );
}

function GeneralisedDetail({ row }: { row: BlindGeneralisedRow }) {
  return (
    <Facts
      items={[
        ["Profit and loss values", row.candidatesPnl],
        ["Balance sheet values", row.candidatesBs],
        ["Cash flow values", row.candidatesCf],
        ["Values without a period", row.candidatesWithoutPeriod],
        ["Balance sheet adds up", row.bsFooting],
        ["Income statement adds up", row.incomeFooting],
      ]}
    />
  );
}

export function ScorecardView() {
  const t = TONBO_DRAFT_SCORE;
  return (
    <>
      <PageHead
        crumb="Advanced"
        title="Quality scorecard"
        sub="How often the readers agree with a draft answer key. These counts are a hit rate against a draft, not a measure of correctness."
      />
      <Alert tone="warn" title="Draft answer key">
        {SCORECARD_BANNER}
      </Alert>

      <Tiles
        label="Tonbo sample counts"
        items={[
          { label: "Same as draft", value: `${t.disclosed.match} of ${t.disclosedSubtotal}`, hint: "Values found in the document", icon: "check", hue: "teal" },
          { label: "Different from draft", value: `${t.disclosed.mismatch} of ${t.disclosedSubtotal}`, hint: "A person should look", icon: "alert", hue: "amber" },
          { label: "No rule yet", value: `${t.disclosed.noMapping} of ${t.disclosedSubtotal}`, hint: "Fields the readers do not cover", icon: "layers", hue: "violet" },
          { label: "Correctly not in document", value: `${t.notDisclosed.match} of ${t.notDisclosedSubtotal}`, hint: "Marked as not disclosed", icon: "eye", hue: "sky" },
        ]}
      />

      <Card
        title="Tonbo sample: hit rate against a draft"
        icon="award"
        hue="purple"
        extra={<Badge tone="attn">{t.goldStatus === "DRAFT_UNVERIFIED" ? "Draft, not checked by a person" : t.goldStatus}</Badge>}
      >
        <DataTable rows={t.dimensions} columns={DIMENSION_COLUMNS} rowKey={(r) => r.dimension} label="Counts per compared part" searchPlaceholder="Search parts" />
      </Card>

      <Card title="Other offer documents: counts only, no answer key" icon="file" hue="sky">
        <DataTable
          rows={BLIND_BASELINE_COUNTS}
          columns={BASELINE_COLUMNS}
          rowKey={(r) => r.document}
          label="Blind run counts"
          searchPlaceholder="Search documents"
          renderDetail={(r) => <BaselineDetail row={r} />}
        />
      </Card>

      <Card title="Other offer documents: after the general page fixes" icon="refresh" hue="teal">
        <DataTable
          rows={BLIND_GENERALISED_COUNTS}
          columns={GENERALISED_COLUMNS}
          rowKey={(r) => r.document}
          label="Counts after general fixes"
          searchPlaceholder="Search documents"
          renderDetail={(r) => <GeneralisedDetail row={r} />}
        />
      </Card>

      <Card title="Where these numbers come from" icon="book">
        <DataTable
          rows={SCORECARD_SOURCES}
          columns={SOURCE_COLUMNS}
          rowKey={(r) => r.id}
          label="Score sources"
          searchPlaceholder="Search sources"
          renderDetail={(r) => (
            <Facts
              items={[
                ["Checksum (SHA-256)", <code key="sha">{r.sha256}</code>],
                ["Note", r.statusNote],
              ]}
            />
          )}
        />
      </Card>
    </>
  );
}
