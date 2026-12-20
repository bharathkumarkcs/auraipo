"use client";

/** Paging for every list: 10 rows by default, a rows-per-page choice (10, 20, 50 or a custom number),
 *  numbered pages with first, previous, next and last, and "Showing 1–10 of 446". */
import { useState } from "react";
import { Icon } from "./icons";

export const PAGE_SIZES = [10, 20, 50] as const;
export const DEFAULT_PAGE_SIZE = 10;
const MAX_CUSTOM_SIZE = 1000;

export interface Paging {
  page: number;
  pages: number;
  size: number;
  total: number;
  start: number;
  end: number;
  setPage: (page: number) => void;
  setSize: (size: number) => void;
}

/** Clamp a wished-for page size to a whole number from 1 to MAX_CUSTOM_SIZE. */
export function cleanPageSize(raw: number): number {
  if (!Number.isFinite(raw)) return DEFAULT_PAGE_SIZE;
  return Math.min(MAX_CUSTOM_SIZE, Math.max(1, Math.round(raw)));
}

/** Page numbers to show, with "…" gaps: 1 … 4 5 6 … 30. */
export function pageWindow(page: number, pages: number): Array<number | "gap"> {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i);
  const keep = new Set([0, pages - 1, page - 1, page, page + 1].filter((p) => p >= 0 && p < pages));
  const sorted = [...keep].sort((a, b) => a - b);
  const out: Array<number | "gap"> = [];
  sorted.forEach((p, i) => {
    if (i > 0 && p - sorted[i - 1] > 1) out.push("gap");
    out.push(p);
  });
  return out;
}

export function usePaging(total: number, initialSize: number = DEFAULT_PAGE_SIZE): Paging {
  const [page, setPageState] = useState(0);
  const [size, setSizeState] = useState(cleanPageSize(initialSize));
  const pages = Math.max(1, Math.ceil(total / size));
  const safePage = Math.min(page, pages - 1);
  const start = safePage * size;
  return {
    page: safePage,
    pages,
    size,
    total,
    start,
    end: Math.min(total, start + size),
    setPage: (p) => setPageState(Math.max(0, p)),
    setSize: (s) => {
      setSizeState(cleanPageSize(s));
      setPageState(0);
    },
  };
}

/** Shown under every list, short or long, so people always see how many rows there are and can change the page size. */
export function Pager({ paging, noun = "rows" }: { paging: Paging; noun?: string }) {
  const { page, pages, size, total, start, end, setPage, setSize } = paging;
  const isPreset = (PAGE_SIZES as readonly number[]).includes(size);
  const [custom, setCustom] = useState(!isPreset);
  const [draft, setDraft] = useState(String(size));

  const applyDraft = () => setSize(Number(draft));

  return (
    <nav className="pg" aria-label={`Pages of ${noun}`}>
      <span className="pg-info">
        {total === 0 ? (
          <>No {noun}</>
        ) : (
          <>
            Showing <b>{start + 1}</b>–<b>{end}</b> of <b>{total}</b> {noun}
          </>
        )}
      </span>
      <label className="pg-size">
        <span>Rows per page</span>
        <select
          value={custom ? "custom" : String(size)}
          onChange={(e) => {
            if (e.target.value === "custom") {
              setCustom(true);
              setDraft(String(size));
              return;
            }
            setCustom(false);
            setSize(Number(e.target.value));
          }}
          aria-label="Rows per page"
        >
          {PAGE_SIZES.map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
          <option value="custom">Custom</option>
        </select>
        {custom && (
          <input
            type="number"
            min={1}
            max={MAX_CUSTOM_SIZE}
            className="pg-custom"
            value={draft}
            aria-label="Custom rows per page"
            onChange={(e) => setDraft(e.target.value)}
            onBlur={applyDraft}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                applyDraft();
              }
            }}
          />
        )}
      </label>
      <span className="grow" />
      <div className="pg-btns">
        <button type="button" className="pg-btn" disabled={page === 0} onClick={() => setPage(0)} aria-label="First page">
          «
        </button>
        <button type="button" className="pg-btn" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label="Previous page">
          <Icon name="chevronRight" size={14} className="flip" />
        </button>
        {pageWindow(page, pages).map((p, i) =>
          p === "gap" ? (
            <span key={`gap-${i}`} className="pg-gap" aria-hidden="true">
              …
            </span>
          ) : (
            <button
              key={p}
              type="button"
              className={`pg-btn ${p === page ? "on" : ""}`}
              aria-current={p === page ? "page" : undefined}
              aria-label={`Page ${p + 1}`}
              onClick={() => setPage(p)}
            >
              {p + 1}
            </button>
          ),
        )}
        <button type="button" className="pg-btn" disabled={page >= pages - 1} onClick={() => setPage(page + 1)} aria-label="Next page">
          <Icon name="chevronRight" size={14} />
        </button>
        <button type="button" className="pg-btn" disabled={page >= pages - 1} onClick={() => setPage(pages - 1)} aria-label="Last page">
          »
        </button>
      </div>
    </nav>
  );
}
