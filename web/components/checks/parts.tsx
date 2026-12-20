"use client";

/** Small pieces shared by the Numbers and checks, Things to fix and Download screens. */
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { formatRouteError, getMetricLineage, type MetricLineageResult } from "../../lib/api";
import { titleCase } from "../../lib/plain-words";
import { Alert, Card, Empty, Loading, plainError } from "../x";

/** Shown instead of the page when no deal is chosen yet. */
export function NoDeal({ what }: { what: string }) {
  return (
    <Card title="Choose a deal first" icon="folder" hue="purple">
      <Empty
        title="No deal selected"
        icon="folder"
        action={
          <Link href="/deals/" className="btn btn-primary">
            Choose a deal
          </Link>
        }
      >
        <p className="u-mb0">Pick the IPO you are working on. Then {what} here.</p>
      </Empty>
    </Card>
  );
}

/** Note shown when the signed-in role is the read-only AI account. */
export function ReadOnlyNote({ isReadOnlyAi }: { isReadOnlyAi: boolean }) {
  if (!isReadOnlyAi) return null;
  return (
    <Alert tone="warn" title="You are acting as the AI account, which can only read.">
      Switch to a person (for example the analyst) at the bottom of the menu to make changes.
    </Alert>
  );
}

function show(value: unknown): ReactNode {
  if (value === null || value === undefined || value === "") return "Not available";
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return String(value);
  return <code>{JSON.stringify(value)}</code>;
}

const INPUT_KEYS: Array<[string, string]> = [
  ["field_key", "Fact"],
  ["value", "Value"],
  ["unit", "Unit"],
  ["period_key", "Period"],
  ["pdf_page_index", "PDF page (from 0)"],
  ["page", "Page"],
  ["document_id", "Document"],
  ["candidate_id", "Source reading"],
];

/** Where a worked-out number came from: its inputs, each with its value and page. Loaded when opened. */
export function MetricLineage({ actingUserId, metricId }: { actingUserId: string; metricId: string }) {
  const [state, setState] = useState<{ id: string; data: MetricLineageResult | null; error: string | null } | null>(null);
  useEffect(() => {
    let alive = true;
    getMetricLineage(actingUserId, metricId).then((resp) => {
      if (!alive) return;
      if (resp.httpStatus === 200 && resp.envelope) setState({ id: metricId, data: resp.envelope.result, error: null });
      else setState({ id: metricId, data: null, error: formatRouteError(resp.httpStatus, resp.errorMessage) });
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, metricId]);

  if (!state || state.id !== metricId) return <Loading>Loading where this number came from…</Loading>;
  if (state.error) return <Alert title="Could not load the sources.">{plainError(state.error)}</Alert>;
  const inputs = state.data?.inputs ?? [];
  if (inputs.length === 0) {
    return (
      <p className="muted u-mb0">
        <span className="pill pill-accent">system calculation</span> No accepted facts went into this number yet. Accept
        the facts it needs on <Link href="/evidence-map/">Review facts</Link>, then work the numbers out again.
      </p>
    );
  }
  return (
    <div className="table-wrap">
      <table className="data-table" aria-label="Inputs of this number">
        <thead>
          <tr>
            {INPUT_KEYS.filter(([k]) => inputs.some((i) => k in i)).map(([k, label]) => (
              <th key={k} scope="col">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {inputs.map((input, idx) => (
            <tr key={idx}>
              {INPUT_KEYS.filter(([k]) => inputs.some((i) => k in i)).map(([k]) => (
                <td key={k}>{k === "field_key" ? titleCase(String(input[k] ?? "").replace(/[._]+/g, " ")) : show(input[k])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
