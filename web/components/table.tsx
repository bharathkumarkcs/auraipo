"use client";

/** One table for every list: search box, click-to-sort headers, paging, and details that open inline under the row. */
import { Fragment, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import { Icon } from "./icons";

export interface Column<T> {
  key: string;
  label: string;
  render: (row: T) => ReactNode;
  /** Text or number used for sorting and searching. Leave out to make the column not sortable. */
  sortValue?: (row: T) => string | number;
  num?: boolean;
}

interface TableProps<T> {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  label: string;
  searchPlaceholder?: string;
  pageSize?: number;
  /** When given, clicking a row opens this inline under it. */
  renderDetail?: (row: T, close: () => void) => ReactNode;
  emptyText?: ReactNode;
  toolbarExtra?: ReactNode;
  initialSort?: { key: string; dir: "asc" | "desc" };
}

function compare(a: string | number, b: string | number): number {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  label,
  searchPlaceholder = "Search",
  pageSize = 10,
  renderDetail,
  emptyText = "Nothing here yet.",
  toolbarExtra,
  initialSort,
}: TableProps<T>) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<{ key: string; dir: "asc" | "desc" } | null>(initialSort ?? null);
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    let out = rows;
    if (q) {
      out = rows.filter((r) =>
        columns.some((c) => c.sortValue && String(c.sortValue(r)).toLowerCase().includes(q)),
      );
    }
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      if (col?.sortValue) {
        const pick = col.sortValue;
        out = [...out].sort((a, b) => (sort.dir === "asc" ? 1 : -1) * compare(pick(a), pick(b)));
      }
    }
    return out;
  }, [rows, columns, query, sort]);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, pages - 1);
  const shown = filtered.slice(safePage * pageSize, safePage * pageSize + pageSize);

  const toggleSort = (key: string) => {
    setSort((s) => (s && s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
    setPage(0);
  };
  const toggleRow = (key: string) => setOpen((o) => (o === key ? null : key));
  const onRowKey = (e: KeyboardEvent<HTMLTableRowElement>, key: string) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      toggleRow(key);
    }
  };

  return (
    <div className="x-table-box">
      <div className="x-toolbar">
        <label className="x-search">
          <span className="sr-only">{searchPlaceholder}</span>
          <Icon name="search" size={15} />
          <input
            type="search"
            placeholder={searchPlaceholder}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
          />
        </label>
        <span className="muted">
          {filtered.length} of {rows.length}
        </span>
        <span className="grow" />
        {toolbarExtra}
      </div>
      <div className="table-wrap x-flush">
        <table className="data-table" aria-label={label}>
          <thead>
            <tr>
              {renderDetail && (
                <th scope="col" className="x-col-chev">
                  <span className="sr-only">Open</span>
                </th>
              )}
              {columns.map((c) => {
                const dir = sort?.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : undefined;
                return (
                  <th key={c.key} scope="col" aria-sort={dir} className={c.num ? "num" : undefined}>
                    {c.sortValue ? (
                      <button type="button" className="x-sort" onClick={() => toggleSort(c.key)}>
                        {c.label}
                        <Icon name="sort" size={13} />
                      </button>
                    ) : (
                      c.label
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {shown.length === 0 && (
              <tr>
                <td colSpan={columns.length + (renderDetail ? 1 : 0)} className="muted">
                  {query ? "No rows match your search." : emptyText}
                </td>
              </tr>
            )}
            {shown.map((r) => {
              const key = rowKey(r);
              const isOpen = open === key;
              return (
                <Fragment key={key}>
                  <tr
                    className={`${renderDetail ? "clickable" : ""} ${isOpen ? "row-open" : ""}`}
                    tabIndex={renderDetail ? 0 : undefined}
                    aria-expanded={renderDetail ? isOpen : undefined}
                    onClick={renderDetail ? () => toggleRow(key) : undefined}
                    onKeyDown={renderDetail ? (e) => onRowKey(e, key) : undefined}
                  >
                    {renderDetail && (
                      <td className="x-col-chev">
                        <Icon name="chevronRight" size={15} className="x-chev" />
                      </td>
                    )}
                    {columns.map((c) => (
                      <td key={c.key} className={c.num ? "num" : undefined}>
                        {c.render(r)}
                      </td>
                    ))}
                  </tr>
                  {renderDetail && isOpen && (
                    <tr className="detail-row">
                      <td colSpan={columns.length + 1}>{renderDetail(r, () => setOpen(null))}</td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="x-pager">
          <span>
            Page {safePage + 1} of {pages}
          </span>
          <span className="grow" />
          <button type="button" className="btn btn-sm" disabled={safePage === 0} onClick={() => setPage(safePage - 1)}>
            Previous
          </button>
          <button type="button" className="btn btn-sm" disabled={safePage >= pages - 1} onClick={() => setPage(safePage + 1)}>
            Next
          </button>
        </div>
      )}
    </div>
  );
}
