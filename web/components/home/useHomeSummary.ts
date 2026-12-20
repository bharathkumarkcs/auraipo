"use client";

/** Everything Home shows, read in one go (read-only calls only; Home never runs checks or changes data). */
import { useEffect, useState } from "react";
import {
  getComplianceRun,
  getEvidenceFieldTree,
  getLatestComplianceRun,
  listDealConflicts,
  listDealExceptions,
  listDeals,
  type ComplianceRunResult,
  type ConflictListItem,
  type ExceptionListItem,
} from "../../lib/api";
import { lastCheckRun } from "../../lib/check-runs";

export interface HomeSummary {
  dealCount: number | null;
  openFacts: number | null;
  acceptedFacts: number | null;
  conflicts: ConflictListItem[];
  exceptions: ExceptionListItem[];
  checks: ComplianceRunResult | null;
  error: string | null;
}

const EMPTY: HomeSummary = { dealCount: null, openFacts: null, acceptedFacts: null, conflicts: [], exceptions: [], checks: null, error: null };

async function loadSummary(actingUserId: string, dealId: string | null): Promise<HomeSummary> {
  const dealsResp = await listDeals(actingUserId);
  if (dealsResp.httpStatus !== 200 || !dealsResp.envelope) {
    return { ...EMPTY, error: dealsResp.errorMessage || `HTTP ${dealsResp.httpStatus}` };
  }
  const dealCount = dealsResp.envelope.result.items?.length ?? 0;
  if (!dealId) return { ...EMPTY, dealCount };

  const runId = lastCheckRun(dealId);
  const [tree, conflicts, exceptions, run] = await Promise.all([
    getEvidenceFieldTree(actingUserId, dealId),
    listDealConflicts(actingUserId, dealId),
    listDealExceptions(actingUserId, dealId, { limit: 50, sort: "severity" }),
    runId ? getComplianceRun(actingUserId, runId) : getLatestComplianceRun(actingUserId, dealId),
  ]);
  const fields = tree.httpStatus === 200 && tree.envelope ? tree.envelope.result.groups.flatMap((g) => g.fields) : [];
  return {
    dealCount,
    openFacts: tree.httpStatus === 200 ? fields.filter((f) => f.state === "OPEN").length : null,
    acceptedFacts: tree.httpStatus === 200 ? fields.filter((f) => f.state !== "OPEN").length : null,
    conflicts: conflicts.httpStatus === 200 && conflicts.envelope ? conflicts.envelope.result.items.filter((c) => c.status === "OPEN") : [],
    exceptions: exceptions.httpStatus === 200 && exceptions.envelope ? exceptions.envelope.result.items.filter((x) => x.status === "OPEN") : [],
    checks: run.httpStatus === 200 && run.envelope?.result.run_id ? run.envelope.result : null,
    error: null,
  };
}

/** `refresh` is a counter: raise it to load the numbers again, for example after a document is read. */
export function useHomeSummary(actingUserId: string, dealId: string | null, refresh = 0): { summary: HomeSummary; loading: boolean } {
  const [state, setState] = useState<{ key: string; summary: HomeSummary } | null>(null);
  const key = `${actingUserId}|${dealId ?? ""}|${refresh}`;
  useEffect(() => {
    let alive = true;
    loadSummary(actingUserId, dealId).then((summary) => {
      if (alive) setState({ key, summary });
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId, key]);
  const fresh = state && state.key === key;
  return { summary: fresh ? state.summary : EMPTY, loading: !fresh };
}
