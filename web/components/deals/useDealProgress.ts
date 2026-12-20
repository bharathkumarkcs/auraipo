"use client";

/** How far one deal has got, read with read-only calls when its row is opened. Nothing here changes data. */
import { useEffect, useState } from "react";
import { getEvidenceFieldTree, getLatestComplianceRun, listDealConflicts, listDealDocuments } from "../../lib/api";

export interface DealProgress {
  documents: number;
  facts: number;
  factsToReview: number;
  factsAccepted: number;
  openConflicts: number;
  checksRun: boolean;
  checksVerdict: string | null;
}

export function useDealProgress(actingUserId: string, dealId: string): { progress: DealProgress | null; error: boolean } {
  const [state, setState] = useState<{ key: string; progress: DealProgress | null; error: boolean } | null>(null);
  const key = `${actingUserId}|${dealId}`;
  useEffect(() => {
    let alive = true;
    void Promise.all([
      listDealDocuments(actingUserId, dealId),
      getEvidenceFieldTree(actingUserId, dealId),
      listDealConflicts(actingUserId, dealId),
      getLatestComplianceRun(actingUserId, dealId),
    ]).then(([docs, tree, conflicts, run]) => {
      if (!alive) return;
      if (docs.httpStatus !== 200 || !docs.envelope) {
        setState({ key, progress: null, error: true });
        return;
      }
      const fields = tree.httpStatus === 200 && tree.envelope ? tree.envelope.result.groups.flatMap((g) => g.fields) : [];
      const conflictItems = conflicts.httpStatus === 200 && conflicts.envelope ? conflicts.envelope.result.items ?? [] : [];
      const runResult = run.httpStatus === 200 && run.envelope ? run.envelope.result : null;
      setState({
        key,
        error: false,
        progress: {
          documents: (docs.envelope.result.items ?? []).length,
          facts: fields.length,
          factsToReview: fields.filter((f) => f.state === "OPEN").length,
          factsAccepted: fields.filter((f) => f.state === "ACCEPTED").length,
          openConflicts: conflictItems.filter((c) => c.status === "OPEN").length,
          checksRun: Boolean(runResult?.run_id),
          checksVerdict: runResult?.overall_verdict ?? null,
        },
      });
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId, key]);
  const fresh = state && state.key === key;
  return { progress: fresh ? state.progress : null, error: fresh ? state.error : false };
}
