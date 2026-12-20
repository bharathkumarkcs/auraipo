/**
 * P17 item 6 (CONTRACTS 8.4): market data shows when it was accessed. A snapshot with no access
 * time is "time missing"; one older than its time-to-live is "stale". The time is never invented.
 */

export type Freshness = "FRESH" | "STALE" | "TIME_MISSING";

export const FRESHNESS_LABEL: Record<Freshness, string> = {
  FRESH: "fresh",
  STALE: "stale",
  TIME_MISSING: "time missing",
};

export const DEFAULT_TTL_HOURS = 24;

export function marketFreshness(
  capturedAt: string | null | undefined,
  now: Date,
  ttlHours: number = DEFAULT_TTL_HOURS,
): Freshness {
  const text = (capturedAt ?? "").trim();
  if (!text) return "TIME_MISSING";
  const captured = Date.parse(text);
  if (Number.isNaN(captured)) return "TIME_MISSING";
  const ageHours = (now.getTime() - captured) / 3_600_000;
  return ageHours > ttlHours ? "STALE" : "FRESH";
}

export interface SnapshotItem {
  id?: string;
  source_name?: string | null;
  source_url?: string | null;
  captured_at: string | null;
  caveat?: string | null;
  stale: boolean;
  flags: string[];
}

/** Freshness of a recorded snapshot, taken from the server's own flags; the time is never guessed. */
export function snapshotFreshness(item: SnapshotItem): Freshness {
  if (item.flags.includes("TIMESTAMP_MISSING") || !(item.captured_at ?? "").trim()) {
    return "TIME_MISSING";
  }
  return item.stale || item.flags.includes("STALE_INPUT") ? "STALE" : "FRESH";
}
