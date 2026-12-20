"use client";

import { useEffect, useState, type FormEvent } from "react";
import { formatRouteError, listDealSnapshots, recordDealSnapshot } from "../lib/api";
import { FRESHNESS_LABEL, snapshotFreshness, type SnapshotItem } from "../lib/market-freshness";
import type { Tone } from "../lib/plain-words";
import { useRole } from "../lib/role-context";
import { Alert, Badge, Empty, Loading, plainError } from "./x";

const FRESHNESS_TONE: Record<keyof typeof FRESHNESS_LABEL, Tone> = {
  FRESH: "ok",
  STALE: "attn",
  TIME_MISSING: "crit",
};

/** Market data snapshots for one deal, read from and written to the live snapshots routes. */
export function MarketSnapshotsPanel({ dealId }: { dealId: string }) {
  const { actingUserId, actingUser } = useRole();
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";
  const [items, setItems] = useState<SnapshotItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [loadedFor, setLoadedFor] = useState("");
  const [reloads, setReloads] = useState(0);
  const [sourceName, setSourceName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [capturedAt, setCapturedAt] = useState("");
  const [caveat, setCaveat] = useState("");

  useEffect(() => {
    if (!dealId) return;
    let cancelled = false;
    void listDealSnapshots(actingUserId, dealId).then((resp) => {
      if (cancelled) return;
      if (resp.httpStatus === 200 && resp.envelope) {
        setItems(resp.envelope.result.items ?? []);
        setError(null);
      } else {
        setItems([]);
        setError(formatRouteError(resp.httpStatus, resp.errorMessage));
      }
      setLoadedFor(`${dealId}:${reloads}`);
    });
    return () => {
      cancelled = true;
    };
  }, [actingUserId, dealId, reloads]);

  const loading = Boolean(dealId) && loadedFor !== `${dealId}:${reloads}`;
  const canSave = !isReadOnlyAi && Boolean(dealId) && sourceName.trim() !== "" && sourceUrl.trim() !== "" && caveat.trim() !== "";

  async function handleRecord(e: FormEvent) {
    e.preventDefault();
    setSaved(null);
    const resp = await recordDealSnapshot(actingUserId, dealId, {
      source_name: sourceName.trim(),
      source_url: sourceUrl.trim(),
      captured_at: capturedAt.trim() || null,
      caveat: caveat.trim(),
    });
    if (resp.httpStatus === 201 && resp.envelope) {
      setSaved(`Saved: ${sourceName.trim()}.`);
      setSourceName("");
      setSourceUrl("");
      setCapturedAt("");
      setCaveat("");
      setError(null);
      setReloads((n) => n + 1);
    } else {
      setError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
  }

  return (
    <div aria-label="Market data snapshots">
      <p className="muted u-mb0">
        Market data (for example a peer&apos;s share price) is saved with where it came from and when. Old data is marked so nobody relies on it
        by mistake.
      </p>
      {loading && <Loading>Loading market data…</Loading>}
      {error && <Alert title="Market data problem">{plainError(error)}</Alert>}
      {!loading && !error && (!dealId || items.length === 0) && (
        <Empty title="No market data saved yet" icon="chart">
          Add one below when you have a source.
        </Empty>
      )}
      {dealId && items.length > 0 && (
        <div className="table-wrap u-mt">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Source</th>
                <th scope="col">Taken at</th>
                <th scope="col">Is it current?</th>
                <th scope="col">Note</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const freshness = snapshotFreshness(item);
                return (
                  <tr key={item.id}>
                    <td>{item.source_name}</td>
                    <td>{item.captured_at ?? "Not recorded"}</td>
                    <td>
                      <Badge tone={FRESHNESS_TONE[freshness]}>{FRESHNESS_LABEL[freshness]}</Badge>
                    </td>
                    <td>{item.caveat}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {saved && <Alert tone="ok">{saved}</Alert>}
      <form className="x-form u-mt" onSubmit={(e) => void handleRecord(e)} aria-label="Record a snapshot">
        <div className="x-field">
          <label htmlFor="snap-name">Source name</label>
          <input id="snap-name" type="text" value={sourceName} onChange={(e) => setSourceName(e.target.value)} />
        </div>
        <div className="x-field">
          <label htmlFor="snap-url">Link to the source</label>
          <input id="snap-url" type="url" placeholder="https://" value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} />
        </div>
        <div className="x-field">
          <label htmlFor="snap-time">When it was taken (optional)</label>
          <input id="snap-time" type="text" placeholder="YYYY-MM-DDThh:mm+05:30" value={capturedAt} onChange={(e) => setCapturedAt(e.target.value)} />
        </div>
        <div className="x-field">
          <label htmlFor="snap-note">Note or caution</label>
          <input id="snap-note" type="text" value={caveat} onChange={(e) => setCaveat(e.target.value)} />
        </div>
        <div className="x-form-actions">
          <button type="submit" className="btn btn-primary" disabled={!canSave}>
            Save market data
          </button>
          {isReadOnlyAi && <span className="muted">The AI account can only read.</span>}
        </div>
      </form>
    </div>
  );
}
