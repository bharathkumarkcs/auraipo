"use client";

/** A read-only example deal to explore. Every row is SYNTHETIC example data, never a real filing. */
import Link from "next/link";
import { AppShell } from "../../components/AppShell";
import { DataTable, type Column } from "../../components/table";
import { Alert, Badge, Card, Facts, PageHead, Tiles } from "../../components/x";
import { plainGate } from "../../lib/plain-words";
import {
  SYNTHETIC_DEAL,
  SYNTHETIC_DOCUMENTS,
  SYNTHETIC_FIELDS,
  SYNTHETIC_METRICS,
  type SyntheticDocumentTile,
  type SyntheticFieldItem,
  type SyntheticGateSummary,
  type SyntheticMetricItem,
} from "../../lib/synthetic-fixtures";

const FIELD_STATUS: Record<SyntheticFieldItem["status"], { word: string; tone: "ok" | "attn" | "crit" | "neutral" }> = {
  AGREED: { word: "Sources agree", tone: "ok" },
  NEEDS_REVIEW: { word: "To review", tone: "attn" },
  CONFLICT: { word: "Facts disagree", tone: "crit" },
  MISSING: { word: "Missing", tone: "crit" },
  STALE: { word: "Out of date", tone: "attn" },
};

const DOC_COLUMNS: Column<SyntheticDocumentTile>[] = [
  { key: "title", label: "Document", render: (d) => <span className="u-strong">{d.title}</span>, sortValue: (d) => d.title },
  { key: "type", label: "Type", render: (d) => d.docType, sortValue: (d) => d.docType },
  {
    key: "status",
    label: "Status",
    render: (d) => (d.ocrStatus === "MISSING" ? <Badge tone="crit">Missing</Badge> : <Badge tone="ok">{d.ocrStatus === "OCR" ? "Read from scan" : "Read"}</Badge>),
    sortValue: (d) => d.ocrStatus,
  },
];

const FIELD_COLUMNS: Column<SyntheticFieldItem>[] = [
  { key: "label", label: "Fact", render: (f) => <span className="u-strong">{f.label}</span>, sortValue: (f) => f.label },
  { key: "value", label: "Value", render: (f) => `${f.printedValue} ${f.unit}`.trim(), sortValue: (f) => f.printedValue },
  { key: "page", label: "Page", render: (f) => f.pageNumber, sortValue: (f) => f.pageNumber, num: true },
  {
    key: "status",
    label: "Status",
    render: (f) => <Badge tone={FIELD_STATUS[f.status].tone}>{FIELD_STATUS[f.status].word}</Badge>,
    sortValue: (f) => f.status,
  },
];

const METRIC_COLUMNS: Column<SyntheticMetricItem>[] = [
  { key: "name", label: "Number", render: (m) => <span className="u-strong">{m.name}</span>, sortValue: (m) => m.name },
  { key: "value", label: "Result", render: (m) => (m.status === "OK" ? `${m.valueCanonical} ${m.unit}`.trim() : "Can't work out yet"), sortValue: (m) => m.valueCanonical },
  {
    key: "status",
    label: "Status",
    render: (m) => (m.status === "OK" ? <Badge tone="ok">Worked out</Badge> : <Badge tone="attn">Blocked</Badge>),
    sortValue: (m) => m.status,
  },
];

const GATE_COLUMNS: Column<SyntheticGateSummary>[] = [
  { key: "name", label: "Step", render: (g) => plainGate(g.name), sortValue: (g) => g.name },
  {
    key: "status",
    label: "Status",
    render: (g) => (g.status === "CLOSED" ? <Badge tone="ok">Done</Badge> : g.status === "OPEN" ? <Badge tone="attn">Open</Badge> : <Badge tone="neutral">Not yet</Badge>),
    sortValue: (g) => g.status,
  },
  { key: "detail", label: "Why", render: (g) => g.detail, sortValue: (g) => g.detail },
];

const GATES: SyntheticGateSummary[] = SYNTHETIC_DEAL.gates;

export default function SampleDealPage() {
  const blocked = SYNTHETIC_METRICS.filter((m) => m.status !== "OK").length;
  const openGates = GATES.filter((g) => g.status !== "CLOSED").length;
  return (
    <AppShell title="Sample deal">
      <PageHead
        title="Sample deal"
        sub="A read-only example that shows what a finished review looks like. Nothing here can be changed."
        actions={
          <Link href="/deals/" className="btn btn-primary">
            Start a real deal
          </Link>
        }
      />
      <Alert tone="info" title="SYNTHETIC example · Read-only">
        Every value on this page is made up for the demo. To try a real offer document, download the public Tonbo Imaging
        prospectus with python tools/fetch_samples.py, then upload it from Upload document.
      </Alert>

      <Tiles
        label="Sample deal summary"
        items={[
          { label: "Documents", value: SYNTHETIC_DOCUMENTS.length, hint: "One is missing on purpose", icon: "file", hue: "purple" },
          { label: "Facts", value: SYNTHETIC_FIELDS.length, hint: "Each with its page", icon: "list", hue: "teal" },
          { label: "Numbers", value: SYNTHETIC_METRICS.length, hint: `${blocked} blocked`, icon: "chart", hue: "sky" },
          { label: "Steps open", value: `${openGates} of ${GATES.length}`, hint: "Before final files unlock", icon: "clock", hue: "amber" },
        ]}
      />

      <Card title="Facts read from the documents" icon="list" hue="teal" total={SYNTHETIC_FIELDS.length}>
        <DataTable
          rows={SYNTHETIC_FIELDS}
          columns={FIELD_COLUMNS}
          rowKey={(f) => f.id}
          label="Sample facts"
          searchPlaceholder="Search facts"
          renderDetail={(f) => (
            <Facts
              items={[
                ["Exact value", `${f.canonicalValue} ${f.unit}`.trim()],
                ["Period", f.period],
                ["Basis", f.basis],
                ["Confidence", f.confidence],
                ["Sources found", f.candidates.length],
              ]}
            />
          )}
        />
      </Card>

      <Card title="Numbers worked out" icon="chart" hue="sky" total={SYNTHETIC_METRICS.length}>
        <DataTable
          rows={SYNTHETIC_METRICS}
          columns={METRIC_COLUMNS}
          rowKey={(m) => m.id}
          label="Sample numbers"
          searchPlaceholder="Search numbers"
          renderDetail={(m) => (
            <Facts
              items={[
                ["Formula", <code key="f">{m.formulaExpr}</code>],
                ["Uses", m.operands.map((o) => `${o.label} (page ${o.pageNumber})`).join(", ") || "None"],
                ["Why blocked", m.blockedReason ?? "Not blocked"],
              ]}
            />
          )}
        />
      </Card>

      <Card title="Documents" icon="file" hue="purple" total={SYNTHETIC_DOCUMENTS.length}>
        <DataTable rows={SYNTHETIC_DOCUMENTS} columns={DOC_COLUMNS} rowKey={(d) => d.id} label="Sample documents" searchPlaceholder="Search documents" />
      </Card>

      <Card title="Ready for final files?" icon="checks" hue="amber">
        <DataTable rows={GATES} columns={GATE_COLUMNS} rowKey={(g) => g.name} label="Sample readiness" searchPlaceholder="Search steps" />
      </Card>
    </AppShell>
  );
}
