/** Builds the rows of the Review facts table from the field tree and the deal's candidates. Values stay text (Decimal strings). */
import { fetchApi, type CandidateRecord, type EvidenceTreeFieldItem, type EvidenceTreeGroup } from "../../lib/api";
import { plainConfidence, plainFieldName, type Tone } from "../../lib/plain-words";
import { groupLabel, periodLabel, valueText } from "./labels";

/** One item from GET /deals/{id}/candidates (the paged list carries more than CandidateRecord). */
export type DealCandidate = CandidateRecord & {
  unit_scale?: string | null;
  page_index0?: number | null;
  excerpt?: string | null;
  status?: string | null;
};

export interface FactRow {
  id: string;
  field: EvidenceTreeFieldItem;
  name: string;
  period: string;
  section: string;
  value: string;
  printedValue: string;
  storedValue: string;
  page: number | null;
  docId: string | null;
  confidence: string | null;
  excerpt: string | null;
}

const PAGE_SIZE = 500;
const MAX_PAGES = 20;

export function candidateValue(c: DealCandidate): string {
  return valueText(c.value_decimal ?? c.value ?? c.value_text ?? "", c.unit_scale, c.unit ?? null);
}

export function candidateStoredValue(c: DealCandidate): string {
  const raw = (c.value_decimal ?? c.value ?? c.value_text ?? "").trim();
  if (!raw) return "";
  const unit = (c.unit_canonical ?? c.unit ?? "").trim();
  return unit ? `${raw} ${unit}` : raw;
}

export function candidatePage(c: DealCandidate): number | null {
  if (typeof c.pdf_page_index === "number") return c.pdf_page_index;
  if (typeof c.page === "number") return c.page;
  return null;
}

/** Loads every candidate of a deal, page by page (the route returns at most 500 at a time). */
export async function loadAllCandidates(actingUser: string, dealId: string): Promise<{ items: DealCandidate[]; error: { status: number; message: string | null } | null }> {
  const items: DealCandidate[] = [];
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const resp = await fetchApi<{ items: DealCandidate[]; total: number }>(
      `/api/v1/deals/${encodeURIComponent(dealId)}/candidates?limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`,
      { actingUser },
    );
    if (resp.httpStatus !== 200 || !resp.envelope) {
      return { items, error: { status: resp.httpStatus, message: resp.errorMessage } };
    }
    const batch = resp.envelope.result.items ?? [];
    items.push(...batch);
    const total = resp.envelope.result.total ?? items.length;
    if (batch.length === 0 || items.length >= total) break;
  }
  return { items, error: null };
}

export function buildRows(groups: EvidenceTreeGroup[], candidates: DealCandidate[]): FactRow[] {
  const byKey = new Map<string, DealCandidate>();
  for (const c of candidates) {
    const key = `${c.field_key}|${c.period_key}`;
    const prev = byKey.get(key);
    // Prefer the accepted candidate, else the first one read.
    if (!prev || (c.status === "ACCEPTED" && prev.status !== "ACCEPTED")) byKey.set(key, c);
  }
  return groups.flatMap((g) =>
    g.fields.map((f) => {
      const c = byKey.get(`${f.field_key}|${f.period_key}`);
      const chosen = f.accepted?.candidate_id ? candidates.find((x) => x.candidate_id === f.accepted?.candidate_id) ?? c : c;
      const printed = chosen ? candidateValue(chosen) : "";
      const stored = chosen ? candidateStoredValue(chosen) : "";
      return {
        id: `${f.field_key}|${f.period_key}`,
        field: f,
        name: plainFieldName(f.field_key),
        period: periodLabel(f.period_key),
        section: groupLabel(g.group || f.field_key),
        value: printed,
        printedValue: printed,
        storedValue: stored,
        page: chosen ? candidatePage(chosen) : null,
        docId: chosen?.source_document_id ?? null,
        confidence: chosen?.confidence ?? null,
        excerpt: chosen?.excerpt ?? null,
      };
    }),
  );
}

/** Confidence as plain words. The reader gives "0" when it did not score the value. */
export function confidenceWord(conf: string | null | undefined): { word: string; tone: Tone } {
  const t = (conf ?? "").trim();
  if (!t || /^0(\.0+)?$/.test(t)) return { word: "Not scored", tone: "neutral" };
  return plainConfidence(t);
}
