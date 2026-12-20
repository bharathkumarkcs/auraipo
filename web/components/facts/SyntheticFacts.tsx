"use client";

/** SYNTHETIC preview of the Review facts screen: made-up facts on a made-up 554-page document. Nothing is saved. */
import { useState, type ReactNode } from "react";
import { canCorrectField, formatIndianNumber } from "../../lib/p11-logic";
import { SYNTHETIC_FIELDS, type SyntheticFieldItem } from "../../lib/synthetic-fixtures";
import { EvidenceDrawer, type EvidenceDrawerItem } from "../EvidenceDrawer";
import { DataTable, type Column } from "../table";
import { VirtualizedPageViewer } from "../VirtualizedPageViewer";
import { Icon } from "../icons";
import { DetailPanel, FactTiles, NextList, PanelCol, PanelCols, pageWords, type NextTone } from "../ui";
import { Alert, Badge, Card } from "../x";
import { titleCase } from "../../lib/plain-words";
import type { Tone } from "../../lib/plain-words";

const STATUS: Record<string, { word: string; tone: Tone }> = {
  AGREED: { word: "Accepted", tone: "ok" },
  CONFLICT: { word: "Disagree", tone: "crit" },
  MISSING: { word: "Not in document", tone: "neutral" },
};
const statusOf = (s: string) => STATUS[s] ?? { word: "To review", tone: "attn" as Tone };

export function SyntheticFacts({ readOnly, totalPages }: { readOnly: boolean; totalPages: number }) {
  const [fields, setFields] = useState<SyntheticFieldItem[]>(SYNTHETIC_FIELDS);
  const [selectedId, setSelectedId] = useState<string>(SYNTHETIC_FIELDS[0].id);
  const [currentPage, setCurrentPage] = useState<number>(SYNTHETIC_FIELDS[0].pageNumber);
  const [message, setMessage] = useState<string | null>(null);
  const [drawerItem, setDrawerItem] = useState<EvidenceDrawerItem | null>(null);
  const selected = fields.find((f) => f.id === selectedId) ?? fields[0];

  function decide(id: string, status: SyntheticFieldItem["status"], note: string) {
    setFields((prev) => prev.map((f) => (f.id === id ? { ...f, status } : f)));
    setMessage(`${note} (SYNTHETIC, nothing saved).`);
  }

  const columns: Column<SyntheticFieldItem>[] = [
    { key: "label", label: "Fact", render: (f) => <span className="u-strong">{f.label}</span>, sortValue: (f) => f.label },
    { key: "group", label: "Section", render: (f) => f.group, sortValue: (f) => f.group },
    { key: "value", label: "Value", num: true, render: (f) => f.printedValue, sortValue: (f) => f.printedValue },
    { key: "page", label: "Found on", render: (f) => pageWords(f.pageNumber), sortValue: (f) => f.pageNumber },
    { key: "status", label: "Status", render: (f) => <Badge tone={statusOf(f.status).tone}>{statusOf(f.status).word}</Badge>, sortValue: (f) => f.status },
  ];

  return (
    <>
      {message && <Alert tone="ok">{message}</Alert>}
      <Card title="Facts found (example data)" icon="list" hue="purple" total={fields.length}>
        <DataTable
          rows={fields}
          columns={columns}
          rowKey={(f) => f.id}
          label="SYNTHETIC facts"
          searchPlaceholder="Search facts"
          renderDetail={(f) => (
            <SyntheticDetail
              field={f}
              readOnly={readOnly}
              onDecide={decide}
              onView={() => {
                setSelectedId(f.id);
                setCurrentPage(f.pageNumber);
              }}
              onOpen={() =>
                setDrawerItem({
                  title: f.label,
                  origin: "SYNTHETIC",
                  printedValue: f.printedValue,
                  canonicalValue: f.canonicalValue,
                  unit: f.unit,
                  basis: f.basis,
                  scope: f.scope,
                  confidence: f.confidence,
                  badge: f.badge,
                  pageNumber: f.pageNumber,
                  bbox: f.bbox,
                })
              }
            />
          )}
        />
      </Card>
      <Card title={`Page viewer (example ${totalPages}-page document)`} icon="file" hue="sky" pad>
        <VirtualizedPageViewer currentPage={currentPage} totalPages={totalPages} onPageChange={setCurrentPage} fields={fields} selectedField={selected} />
      </Card>
      <EvidenceDrawer item={drawerItem} onClose={() => setDrawerItem(null)} />
    </>
  );
}

function SyntheticDetail({
  field,
  readOnly,
  onDecide,
  onView,
  onOpen,
}: {
  field: SyntheticFieldItem;
  readOnly: boolean;
  onDecide: (id: string, status: SyntheticFieldItem["status"], note: string) => void;
  onView: () => void;
  onOpen: () => void;
}) {
  const [reason, setReason] = useState("");
  const st = statusOf(field.status);
  const next: Array<[NextTone, ReactNode]> =
    field.status === "AGREED"
      ? [["ok", "Checked. The numbers and the note use this value."]]
      : field.status === "CONFLICT"
        ? [["bad", "Two readings disagree. Settle it in Facts that disagree."]]
        : field.status === "MISSING"
          ? [["info", "Marked as not in the document."]]
          : [["warn", `Compare the value with page ${field.pageNumber}. If it matches, press Use this value.`]];
  return (
    <DetailPanel
      actions={
        <>
          <button type="button" className="btn btn-sm btn-ghost" onClick={onOpen}>
            <Icon name="info" size={14} />
            More details
          </button>
          <span className="grow" />
          <button type="button" className="btn btn-primary btn-sm" onClick={onView}>
            <Icon name="eye" size={14} />
            Show page {field.pageNumber}
            <Icon name="arrowRight" size={14} />
          </button>
        </>
      }
    >
      <PanelCols wide>
        <PanelCol title="The value">
          <div className="bigv">
            <span className="bigv-n">{field.printedValue}</span>
            <span className="bigv-m">As printed on page {field.pageNumber}</span>
            <span className="bigv-m">In rupees: ₹{formatIndianNumber(field.canonicalValue)}</span>
          </div>
          <Badge tone={st.tone}>{st.word}</Badge>
        </PanelCol>
        <PanelCol title="Key facts">
          <FactTiles
            items={[
              { icon: "clock", hue: "sky", label: "Period", value: field.period },
              { icon: "layers", hue: "violet", label: "Section", value: field.group },
              { icon: "file", hue: "purple", label: "Where it came from", value: pageWords(field.pageNumber, "the example RHP") },
              { icon: "book", hue: "teal", label: "Basis", value: `${titleCase(field.basis)}, ${field.scope.toLowerCase()}` },
            ]}
          />
        </PanelCol>
        <PanelCol title="What to do next">
          <NextList items={next} />
          <div className="pc-acts">
            <button type="button" className="btn btn-sm btn-primary" disabled={readOnly} onClick={() => onDecide(field.id, "AGREED", `Accepted ${field.label}`)}>
              <Icon name="check" size={14} />
              Use this value
            </button>
            <button type="button" className="btn btn-sm btn-ghost" disabled={readOnly} onClick={() => onDecide(field.id, "MISSING", `Marked ${field.label} not in document`)}>
              <Icon name="xCircle" size={14} />
              Not in document
            </button>
          </div>
        </PanelCol>
      </PanelCols>
      <form
        className="act-box"
        aria-label={`Correct ${field.label}`}
        onSubmit={(e) => {
          e.preventDefault();
          if (canCorrectField(reason)) onDecide(field.id, "AGREED", `Changed ${field.label}: ${reason.trim()}`);
        }}
      >
        <div className="x-field">
          <label htmlFor={`syn-reason-${field.id}`}>Want to change it? Say why</label>
          <input id={`syn-reason-${field.id}`} type="text" placeholder="e.g. The audited table on page 92 shows a different figure" value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
        <div className="act-row">
          <button type="submit" className="btn btn-sm" disabled={readOnly || !canCorrectField(reason)}>
            Save change
          </button>
        </div>
      </form>
    </DetailPanel>
  );
}
