"use client";

import { useState, type FormEvent } from "react";
import type { SyntheticFieldItem } from "../lib/synthetic-fixtures";
import {
  clampPageNumber,
  computeVisiblePageWindow,
  DEFAULT_OVERSCAN,
  DEFAULT_TOTAL_PAGES,
} from "../lib/virtual-pages";

export function VirtualizedPageViewer({
  currentPage,
  totalPages = DEFAULT_TOTAL_PAGES,
  onPageChange,
  fields,
  selectedField,
}: {
  currentPage: number;
  totalPages?: number;
  onPageChange: (page: number) => void;
  fields: SyntheticFieldItem[];
  selectedField: SyntheticFieldItem;
}) {
  const [zoomPct, setZoomPct] = useState<number>(100);
  const [jumpValue, setJumpValue] = useState<string>(String(currentPage));

  const safePage = clampPageNumber(currentPage, totalPages);
  const visibleWindow = computeVisiblePageWindow(safePage, totalPages, DEFAULT_OVERSCAN);
  const pageFields = fields.filter((f) => f.pageNumber === safePage);

  function goToPage(target: number) {
    const clamped = clampPageNumber(target, totalPages);
    setJumpValue(String(clamped));
    onPageChange(clamped);
  }

  function handleJumpSubmit(e: FormEvent) {
    e.preventDefault();
    const parsed = Number.parseInt(jumpValue, 10);
    if (!Number.isNaN(parsed)) {
      goToPage(parsed);
    }
  }

  return (
    <div
      className="pane-card"
      aria-label="Virtualised 554-page viewer with SVG overlay"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft" || e.key === "PageUp") {
          e.preventDefault();
          goToPage(safePage - 1);
        } else if (e.key === "ArrowRight" || e.key === "PageDown") {
          e.preventDefault();
          goToPage(safePage + 1);
        }
      }}
    >
      <div className="card-header-row">
        <div>
          <strong>
            Page {safePage} / {totalPages}
          </strong>{" "}
          <span className="pill pill-neutral">
            Showing {visibleWindow.length} of {totalPages} pages nearby
          </span>{" "}
          <span className="pill pill-warn">SYNTHETIC</span>
        </div>

        <div className="button-row">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => goToPage(safePage - 1)}
            disabled={safePage <= 1}
          >
            Previous
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => goToPage(safePage + 1)}
            disabled={safePage >= totalPages}
          >
            Next
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setZoomPct((z) => Math.max(75, z - 25))}
            aria-label="Zoom out"
          >
            Smaller
          </button>
          <span className="pill pill-neutral">{zoomPct}%</span>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setZoomPct((z) => Math.min(150, z + 25))}
            aria-label="Zoom in"
          >
            Bigger
          </button>
        </div>
      </div>

      <form onSubmit={handleJumpSubmit} className="inline-form u-mt">
        <label htmlFor="page-jump-input" className="role-label">
          Go to page (1–{totalPages})
        </label>
        <input
          id="page-jump-input"
          type="number"
          min={1}
          max={totalPages}
          className="role-select"
          value={jumpValue}
          onChange={(e) => setJumpValue(e.target.value)}
        />
        <button type="submit" className="btn btn-secondary">
          Go
        </button>
      </form>

      {/* Virtualised thumbnail strip: renders ONLY visibleWindow (<= 7 pages) */}
      <div
        className="thumb-strip"
        role="listbox"
        aria-label="Nearby page thumbnails"
      >
        {visibleWindow.map((p) => {
          const active = p === safePage;
          const hasBox = fields.some((f) => f.pageNumber === p);
          return (
            <button
              key={p}
              type="button"
              role="option"
              aria-selected={active}
              className={`thumb-btn ${active ? "thumb-btn-active" : ""}`}
              onClick={() => goToPage(p)}
            >
              <span>p.{p}</span>
              {hasBox && <span className="pill pill-accent">fact</span>}
            </button>
          );
        })}
      </div>

      <div className="svg-viewer-scroll">
        <svg
          viewBox="0 0 1000 1414"
          className={`svg-page-canvas pv-z-${zoomPct}`}
          role="img"
          aria-label={`SYNTHETIC page ${safePage} of ${totalPages} with SVG overlay`}
        >
          <rect x="0" y="0" width="1000" height="1414" fill="#ffffff" stroke="#cbd5e1" />
          <text x="60" y="90" fontSize="28" fill="#1e293b" fontWeight="bold">
            SYNTHETIC RHP PAGE {safePage} / {totalPages}
          </text>
          <text x="60" y="140" fontSize="20" fill="#475569">
            Virtualised window: pages {visibleWindow[0]}–
            {visibleWindow[visibleWindow.length - 1]} mounted
          </text>
          <line x1="60" y1="170" x2="940" y2="170" stroke="#e2e8f0" strokeWidth="3" />
          {pageFields.length === 0 ? (
            <text x="60" y="240" fontSize="22" fill="#475569">
              No SYNTHETIC field bounding boxes mapped on page {safePage}. Try pages 1, 93, 333, or
              340.
            </text>
          ) : (
            pageFields.map((f) => {
              const isSelected = f.id === selectedField.id;
              return (
                <g key={f.id}>
                  <rect
                    x={f.bbox.x}
                    y={f.bbox.y}
                    width={f.bbox.w}
                    height={f.bbox.h}
                    fill={
                      isSelected
                        ? "rgba(29, 78, 216, 0.16)"
                        : "rgba(148, 163, 184, 0.12)"
                    }
                    stroke={isSelected ? "#1d4ed8" : "#64748b"}
                    strokeWidth={isSelected ? 6 : 3}
                  />
                  <text
                    x={f.bbox.x + 16}
                    y={f.bbox.y + 42}
                    fontSize="24"
                    fill="#0f172a"
                    fontWeight="bold"
                  >
                    {f.label}: {f.printedValue}
                  </text>
                  <text x={f.bbox.x + 16} y={f.bbox.y + 74} fontSize="18" fill="#334155">
                    [SYNTHETIC BOX ({f.bbox.x},{f.bbox.y}) · {f.badge}]
                  </text>
                </g>
              );
            })
          )}
        </svg>
      </div>
    </div>
  );
}
