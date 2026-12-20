"use client";

import { useEffect } from "react";
import type { SyntheticBBox } from "../lib/synthetic-fixtures";

export interface EvidenceDrawerItem {
  title: string;
  origin: "LIVE_API" | "SYNTHETIC";
  printedValue: string;
  canonicalValue: string;
  unit: string;
  basis?: string;
  scope?: string;
  confidence?: string;
  badge: string;
  pageNumber?: number;
  bbox?: SyntheticBBox;
  formulaExpr?: string;
  auditSummary?: string;
}

export function EvidenceDrawer({
  item,
  onClose,
}: {
  item: EvidenceDrawerItem | null;
  onClose: () => void;
}) {
  useEffect(() => {
    if (!item) {
      return;
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [item, onClose]);

  if (!item) {
    return null;
  }

  return (
    <aside
      className="evidence-drawer card"
      aria-label="Evidence drawer"
      role="region"
    >
      <div className="card-header-row">
        <div>
          <span className="pill pill-warn">{item.origin}</span>{" "}
          <span className="pill pill-accent">{item.badge}</span>
          <h3 className="ed-title">{item.title}</h3>
        </div>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={onClose}
          aria-label="Close evidence drawer"
        >
          Close
        </button>
      </div>

      <dl className="drawer-dl">
        <dt>As printed</dt>
        <dd>{item.printedValue}</dd>
        <dt>Exact value</dt>
        <dd>
          <code>{item.canonicalValue}</code> ({item.unit})
        </dd>
        {item.basis && (
          <>
            <dt>Basis and scope</dt>
            <dd>
              {item.basis} / {item.scope ?? "—"}
            </dd>
          </>
        )}
        {item.confidence && (
          <>
            <dt>Confidence</dt>
            <dd>
              <code>{item.confidence}</code>
            </dd>
          </>
        )}
        {item.pageNumber !== undefined && (
          <>
            <dt>Page in the PDF</dt>
            <dd>Page {item.pageNumber}</dd>
          </>
        )}
        {item.formulaExpr && (
          <>
            <dt>Formula</dt>
            <dd>
              <code>{item.formulaExpr}</code>
            </dd>
          </>
        )}
        {item.auditSummary && (
          <>
            <dt>History</dt>
            <dd>{item.auditSummary}</dd>
          </>
        )}
      </dl>

      {item.bbox && item.pageNumber !== undefined && (
        <div className="drawer-preview">
          <div className="muted ed-cap">
            Where it is on page {item.pageNumber} ({item.origin})
          </div>
          <svg
            viewBox="0 0 1000 1414"
            className="svg-mini-page"
            role="img"
            aria-label={`Highlighted cell box on page ${item.pageNumber}`}
          >
            <rect x="0" y="0" width="1000" height="1414" fill="#f8fafc" stroke="#cbd5e1" />
            <rect
              x={item.bbox.x}
              y={item.bbox.y}
              width={item.bbox.w}
              height={item.bbox.h}
              fill="rgba(29, 78, 216, 0.16)"
              stroke="#1d4ed8"
              strokeWidth="8"
            />
          </svg>
        </div>
      )}
    </aside>
  );
}
