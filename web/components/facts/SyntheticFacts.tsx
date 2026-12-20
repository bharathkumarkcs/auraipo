"use client";

/** SYNTHETIC preview of the Review facts screen: made-up facts on a made-up 554-page document. Nothing is saved. */
import { useState } from "react";
import { canCorrectField, formatIndianNumber } from "../../lib/p11-logic";
import { SYNTHETIC_FIELDS, type SyntheticFieldItem } from "../../lib/synthetic-fixtures";
import { EvidenceDrawer, type EvidenceDrawerItem } from "../EvidenceDrawer";
import { DataTable, type Column } from "../table";
import { VirtualizedPageViewer } from "../VirtualizedPageViewer";
import { Alert, Badge, Card, Facts } from "../x";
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
    { key: "page", label: "Page", num: true, render: (f) => `p. ${f.pageNumber}`, sortValue: (f) => f.pageNumber },
    { key: "status", label: "Status", render: (f) => <Badge tone={statusOf(f.status).tone}>{statusOf(f.status).word}</Badge>, sortValue: (f) => f.status },
  ];

  return (
    <>
      <div className="synthetic-banner" role="note">
        <b>SYNTHETIC example.</b> Made-up facts on a made-up {totalPages}-page document, to show the layout. Nothing here is saved.
      </div>
      {message && <Alert tone="ok">{message}</Alert>}
      <Card title="Facts found (SYNTHETIC)" icon="list" hue="purple" total={fields.length} className="u-mt">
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
      <Card title="Page (SYNTHETIC)" icon="file" hue="sky" pad>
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
  return (
    <div className="row-detail">
      <Facts
        items={[
          ["As printed", field.printedValue],
          ["Exact value", <code key="v">{field.canonicalValue}</code>],
          ["In Indian format", formatIndianNumber(field.canonicalValue)],
          ["Period", field.period],
          ["Basis and scope", `${field.basis} · ${field.scope}`],
          ["Page", `p. ${field.pageNumber}`],
        ]}
      />
      <div className="u-gap u-mt">
        <button type="button" className="btn btn-sm btn-primary" disabled={readOnly} onClick={() => onDecide(field.id, "AGREED", `Accepted ${field.label}`)}>
          Accept
        </button>
        <button type="button" className="btn btn-sm" disabled={readOnly} onClick={() => onDecide(field.id, "MISSING", `Marked ${field.label} not in document`)}>
          Not in document
        </button>
        <button type="button" className="btn btn-sm btn-ghost" onClick={onView}>
          Show on page
        </button>
        <button type="button" className="btn btn-sm btn-ghost" onClick={onOpen}>
          Open details
        </button>
      </div>
      <div className="inline-form u-mt">
        <label htmlFor={`syn-reason-${field.id}`} className="sr-only">
          Reason for change
        </label>
        <input
          id={`syn-reason-${field.id}`}
          type="text"
          className="text-input"
          placeholder="Why change it? (at least 5 letters)"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
        <button
          type="button"
          className="btn btn-sm"
          disabled={readOnly || !canCorrectField(reason)}
          onClick={() => onDecide(field.id, "AGREED", `Changed ${field.label}: ${reason.trim()}`)}
        >
          Save change
        </button>
      </div>
    </div>
  );
}
