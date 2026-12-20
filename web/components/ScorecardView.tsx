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
import { Icon } from "./icons";
import { DetailPanel, FactTiles, HelpTip, Section, StatStrip } from "./ui";
import { Badge, Card, PageHead } from "./x";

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
    <DetailPanel title={row.document} sub={`${row.pagesRead} pages read in ${row.seconds} seconds`}>
      <Section title="Pages">
        <FactTiles
          label="Page types"
          items={[
            { icon: "file", hue: "sky", label: "Digital pages", value: row.digital },
            { icon: "eye", hue: "violet", label: "Scanned pages (OCR)", value: row.ocr },
            { icon: "alert", hue: "amber", label: "Unreadable pages", value: row.unreadable },
            { icon: "layers", hue: "teal", label: "Blank pages", value: row.blank },
          ]}
        />
      </Section>
      <Section title="What was found">
        <FactTiles
          label="Findings"
          items={[
            { icon: "book", hue: "purple", label: "Title page candidates", value: row.titlePageCandidates },
            { icon: "layers", hue: "sky", label: "Statement pages found", value: row.statementPagesRecognised },
            { icon: "check", hue: "teal", label: "Financial fields filled", value: row.financialKeys },
            { icon: "eye", hue: "violet", label: "Marked not in document", value: row.notDisclosed },
            { icon: "alert", hue: "amber", label: "Rows with no rule", value: row.unmappedRows },
          ]}
        />
      </Section>
    </DetailPanel>
  );
}

function GeneralisedDetail({ row }: { row: BlindGeneralisedRow }) {
  return (
    <DetailPanel title={row.document} sub={`${row.recognisedByDetector} of ${row.pagesChosen} statement pages found`}>
      <Section title="Values by statement">
        <FactTiles
          label="Values by statement"
          items={[
            { icon: "chart", hue: "purple", label: "Profit and loss", value: row.candidatesPnl },
            { icon: "layers", hue: "sky", label: "Balance sheet", value: row.candidatesBs },
            { icon: "refresh", hue: "teal", label: "Cash flow", value: row.candidatesCf },
            { icon: "alert", hue: "amber", label: "Without a period", value: row.candidatesWithoutPeriod },
          ]}
        />
      </Section>
      <Section title="Do the totals add up?">
        <FactTiles
          label="Footing checks"
          items={[
            { icon: "check", hue: "teal", label: "Balance sheet", value: row.bsFooting },
            { icon: "check", hue: "teal", label: "Income statement", value: row.incomeFooting },
          ]}
        />
      </Section>
    </DetailPanel>
  );
}

export function ScorecardView() {
  const t = TONBO_DRAFT_SCORE;
  return (
    <>
      <PageHead
        title="Quality scorecard"
        sub="How often the readers agree with a draft answer key. Counts only, not a measure of correctness."
      />
      <p className="sc-note" role="note">
        <Icon name="alert" size={15} />
        <span>{SCORECARD_BANNER}</span>
        <HelpTip title="Why only counts?">
          The Tonbo answer key was typed up as a draft and no person has checked it yet. So a match only
          means &ldquo;same as the draft&rdquo;. The other documents have no answer key at all, so they show
          what was read, not whether it was right.
        </HelpTip>
      </p>

      <StatStrip
        label="Tonbo sample counts"
        items={[
          { label: `same as draft (of ${t.disclosedSubtotal})`, value: t.disclosed.match, tone: "ok", icon: "check" },
          { label: `different (of ${t.disclosedSubtotal})`, value: t.disclosed.mismatch, tone: "attn", icon: "alert" },
          { label: `no rule yet (of ${t.disclosedSubtotal})`, value: t.disclosed.noMapping, tone: "neutral", icon: "layers" },
          { label: `correctly not in document (of ${t.notDisclosedSubtotal})`, value: t.notDisclosed.match, tone: "info", icon: "eye" },
        ]}
      />

      <Card
        title="Tonbo sample: compared with the draft key"
        icon="award"
        hue="purple"
        extra={<Badge tone="attn">{t.goldStatus === "DRAFT_UNVERIFIED" ? "Draft, not checked by a person" : t.goldStatus}</Badge>}
      >
        <DataTable rows={t.dimensions} columns={DIMENSION_COLUMNS} rowKey={(r) => r.dimension} label="Counts per compared part" searchPlaceholder="Search parts" />
      </Card>

      <Card title="Other offer documents: first blind run" icon="file" hue="sky" extra={<Badge tone="neutral">No answer key</Badge>}>
        <DataTable
          rows={BLIND_BASELINE_COUNTS}
          columns={BASELINE_COLUMNS}
          rowKey={(r) => r.document}
          label="Blind run counts"
          searchPlaceholder="Search documents"
          renderDetail={(r) => <BaselineDetail row={r} />}
        />
      </Card>

      <Card title="Other offer documents: after the general page fixes" icon="refresh" hue="teal" extra={<Badge tone="neutral">No answer key</Badge>}>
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
            <DetailPanel title={r.label} sub={<code>{r.sourcePath}</code>}>
              <FactTiles
                label="Source"
                items={[
                  { icon: "shield", hue: "teal", label: "Checksum (SHA-256)", value: <code className="sc-sha">{r.sha256}</code> },
                  { icon: "info", hue: "sky", label: "Note", value: r.statusNote },
                ]}
              />
            </DetailPanel>
          )}
        />
      </Card>
    </>
  );
}
