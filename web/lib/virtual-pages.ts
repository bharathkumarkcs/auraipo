export const DEFAULT_TOTAL_PAGES = 554;
export const DEFAULT_OVERSCAN = 3;

export function clampPageNumber(page: number, totalPages: number = DEFAULT_TOTAL_PAGES): number {
  const safeTotal = Math.max(1, Math.floor(totalPages));
  if (!Number.isFinite(page)) {
    return 1;
  }
  return Math.min(safeTotal, Math.max(1, Math.floor(page)));
}

export function computeVisiblePageWindow(
  currentPage: number,
  totalPages: number = DEFAULT_TOTAL_PAGES,
  overscan: number = DEFAULT_OVERSCAN,
): number[] {
  const safeTotal = Math.max(1, Math.floor(totalPages));
  const safeOverscan = Math.max(0, Math.floor(overscan));
  const clamped = clampPageNumber(currentPage, safeTotal);
  const start = Math.max(1, clamped - safeOverscan);
  const end = Math.min(safeTotal, clamped + safeOverscan);

  const pages: number[] = [];
  for (let p = start; p <= end; p += 1) {
    pages.push(p);
  }
  return pages;
}
