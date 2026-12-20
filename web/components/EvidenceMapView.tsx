"use client";

/**
 * Step 2, "Review facts": every fact Aura read, where it came from (page and quote), and a way to
 * accept it, edit it or mark it as not in the document. Market data and the page viewer are tabs.
 * The SYNTHETIC preview (facts/SyntheticFacts) shows a made-up 554-page document in VirtualizedPageViewer.
 */
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  acceptEvidenceCandidate,
  buildDealOutput,
  correctEvidenceValue,
  fetchApi,
  fetchBinaryAsset,
  formatRouteError,
  getDealMetrics,
  getEvidenceFieldTree,
  getFieldCandidates,
  getFieldLineage,
  getLatestComplianceRun,
  listDealDocuments,
  listDealVersions,
  markEvidenceNotAvailable,
  runDealCalculations,
  runDealCompliance,
  type CandidateRecord,
  type EvidenceTreeGroup,
  type FieldLineageVersion,
  type MetricRunItem,
  type PageBoxItem,
  type PageBoxesResponse,
  type VaultDocumentRecord,
} from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { dependentFormulasForField, diffComplianceRules, type RuleChange } from "../lib/dependents";
import { plainFieldState } from "../lib/plain-words";
import { PROVENANCE_LABEL, fieldProvenance, type Provenance } from "../lib/provenance";
import { useRole } from "../lib/role-context";
import { shortDate, type CheckRow, type CheckRun } from "./checks/words";
import { blobToDataUrl, docTypeLabel, isAiRole, readerLabel } from "./facts/labels";
import { buildRows, candidatePage, candidateStoredValue, candidateValue, confidenceWord, loadAllCandidates, type DealCandidate, type FactRow } from "./facts/model";
import { SyntheticFacts } from "./facts/SyntheticFacts";
import { Icon } from "./icons";
import { MarketSnapshotsPanel } from "./MarketSnapshotsPanel";
import { DataTable, type Column } from "./table";
import { Alert, Badge, Card, Empty, Facts, Loading, NextStep, PageHead, StepBar, Tabs, plainError } from "./x";

type Tab = "facts" | "page" | "market";
type StatusFilter = "all" | "OPEN" | "ACCEPTED" | "NOT_AVAILABLE";

const SYNTHETIC_PAGES = 554;
const PAGE_DPI = 110;
const MIN_REASON = 10;

const FILTERS: Array<{ key: StatusFilter; label: string }> = [
  { key: "all", label: "All" },
  { key: "OPEN", label: "To review" },
  { key: "ACCEPTED", label: "Accepted" },
  { key: "NOT_AVAILABLE", label: "Not in document" },
];

const PROVENANCE_TONE: Record<Provenance, "ok" | "info" | "attn" | "neutral"> = {
  VERIFIED_FACT: "ok",
  SYSTEM_CALCULATION: "info",
  AI_NARRATIVE: "attn",
  REVIEWER_JUDGEMENT: "neutral",
};

const docIdOf = (d: VaultDocumentRecord): string => d.doc_id ?? d.document_id ?? d.sha256;

export function EvidenceMapView() {
  const { actingUserId, actingUser, setApiMeta, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const { deal } = useDeal();
  const dealId = deal?.id ?? "";
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const isReadOnlyAi = isAiRole(actingUser?.role);

  const [tab, setTab] = useState<Tab>("facts");
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [groups, setGroups] = useState<EvidenceTreeGroup[]>([]);
  const [candidates, setCandidates] = useState<DealCandidate[]>([]);
  const [docs, setDocs] = useState<VaultDocumentRecord[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loadedFor, setLoadedFor] = useState("");
  const [reloads, setReloads] = useState(0);

  // Page viewer: GET /api/v1/documents/{doc}/pages/{index}/image and /boxes
  const [liveDocId, setLiveDocId] = useState("");
  const [livePageNo, setLivePageNo] = useState("1");
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [liveImage, setLiveImage] = useState<string | null>(null);
  const [liveBoxes, setLiveBoxes] = useState<PageBoxItem[] | null>(null);
  const [liveShown, setLiveShown] = useState<{ doc: string; page: number } | null>(null);

  const loading = Boolean(dealId) && loadedFor !== `${dealId}:${reloads}`;

  useEffect(() => {
    if (!dealId) return;
    let alive = true;
    const key = `${dealId}:${reloads}`;
    void Promise.all([
      getEvidenceFieldTree(actingUserId, dealId),
      loadAllCandidates(actingUserId, dealId),
      listDealDocuments(actingUserId, dealId),
    ]).then(([tree, cands, docsResp]) => {
      if (!alive) return;
      if (tree.envelope?.meta) setApiMeta(tree.envelope.meta);
      if (tree.httpStatus === 200 && tree.envelope) {
        setGroups(tree.envelope.result.groups ?? []);
        setLoadError(cands.error ? formatRouteError(cands.error.status, cands.error.message) : null);
      } else {
        setGroups([]);
        setLoadError(formatRouteError(tree.httpStatus, tree.errorMessage));
      }
      setCandidates(cands.items);
      setDocs(docsResp.httpStatus === 200 && docsResp.envelope ? docsResp.envelope.result.items ?? [] : []);
      setLoadedFor(key);
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId, reloads, setApiMeta]);

  /** After a change, refresh only the field states so the open row stays open. */
  const refreshTree = useCallback(async () => {
    if (!dealId) return;
    const tree = await getEvidenceFieldTree(actingUserId, dealId);
    if (tree.httpStatus === 200 && tree.envelope) setGroups(tree.envelope.result.groups ?? []);
  }, [actingUserId, dealId]);

  const rows = useMemo(() => buildRows(groups, candidates), [groups, candidates]);
  const counts = useMemo(() => {
    const c = { all: rows.length, OPEN: 0, ACCEPTED: 0, NOT_AVAILABLE: 0 } as Record<StatusFilter, number>;
    for (const r of rows) {
      const s = r.field.state as StatusFilter;
      if (s in c) c[s] += 1;
    }
    return c;
  }, [rows]);
  const shownRows = filter === "all" ? rows : rows.filter((r) => r.field.state === filter);
  const pageDoc = liveDocId || (docs[0] ? docIdOf(docs[0]) : "");

  async function loadPage(docId: string, pageNo: number) {
    if (!docId || !Number.isInteger(pageNo) || pageNo < 1) {
      setLiveError("Choose a document and a page number from 1 up.");
      return;
    }
    setLiveLoading(true);
    setLiveError(null);
    const pageIdx = pageNo - 1;
    const encDoc = encodeURIComponent(docId);
    const [boxesResp, imgResp] = await Promise.all([
      fetchApi<PageBoxesResponse>(`/api/v1/documents/${encDoc}/pages/${pageIdx}/boxes`, { actingUser: actingUserId }),
      fetchBinaryAsset(`/api/v1/documents/${encDoc}/pages/${pageIdx}/image?dpi=${PAGE_DPI}`, { actingUser: actingUserId }),
    ]);
    setLiveBoxes(boxesResp.httpStatus === 200 && boxesResp.envelope ? boxesResp.envelope.result.items ?? [] : []);
    if (imgResp.httpStatus === 200 && imgResp.blob) {
      try {
        setLiveImage(await blobToDataUrl(imgResp.blob));
      } catch (err) {
        setLiveImage(null);
        setLiveError(err instanceof Error ? err.message : "Could not show the page image.");
      }
    } else {
      setLiveImage(null);
      setLiveError(formatRouteError(imgResp.httpStatus, imgResp.errorMessage));
    }
    setLiveShown({ doc: docId, page: pageNo });
    setLiveLoading(false);
  }

  function showOnPage(docId: string | null, page: number | null) {
    if (!docId || !page) return;
    setLiveDocId(docId);
    setLivePageNo(String(page));
    setTab("page");
    void loadPage(docId, page);
  }

  function handlePageSubmit(e: FormEvent) {
    e.preventDefault();
    void loadPage(pageDoc, Number.parseInt(livePageNo, 10));
  }

  const columns: Column<FactRow>[] = [
    {
      key: "name",
      label: "Fact",
      render: (r) => (
        <span className="x-row-t">
          <span className="x-row-title">{r.name}</span>
          {r.period && <span className="x-row-meta">{r.period}</span>}
        </span>
      ),
      sortValue: (r) => r.name,
    },
    { key: "section", label: "Section", render: (r) => r.section, sortValue: (r) => r.section },
    {
      key: "value",
      label: "Value (printed / stored)",
      num: true,
      render: (r) =>
        r.printedValue || r.storedValue ? (
          <span className="x-row-t">
            <span className="x-row-title">{r.printedValue || r.storedValue}</span>
            {r.storedValue && r.storedValue !== r.printedValue && <span className="x-row-meta">Stored: {r.storedValue}</span>}
          </span>
        ) : (
          <span className="muted">Not found</span>
        ),
      sortValue: (r) => r.value,
    },
    { key: "page", label: "Page", num: true, render: (r) => (r.page ? `p. ${r.page}` : "—"), sortValue: (r) => r.page ?? 0 },
    {
      key: "conf",
      label: "Confidence",
      render: (r) => {
        const c = confidenceWord(r.confidence);
        return <Badge tone={c.tone}>{c.word}</Badge>;
      },
      sortValue: (r) => r.confidence ?? "",
    },
    {
      key: "state",
      label: "Status",
      render: (r) => {
        const s = plainFieldState(r.field.state);
        return <Badge tone={s.tone}>{s.word}</Badge>;
      },
      sortValue: (r) => r.field.state,
    },
  ];

  const header = (
    <>
      <PageHead
        title="Review facts"
        sub="Check each fact Aura read from the document. Every value shows the page it came from."
        actions={
          fixturesAllowed && (
            <button
              type="button"
              className="btn btn-sm"
              aria-pressed={syntheticEnabled}
              aria-label="Toggle synthetic facts example"
              onClick={() => setSyntheticEnabled(!syntheticEnabled)}
            >
              {syntheticEnabled ? "Hide SYNTHETIC example" : "Show SYNTHETIC example"}
            </button>
          )
        }
      />
      <StepBar current={2} />
    </>
  );

  if (useSynthetic) {
    return (
      <div>
        {header}
        <SyntheticFacts readOnly={isReadOnlyAi} totalPages={SYNTHETIC_PAGES} />
      </div>
    );
  }

  if (!deal) {
    return (
      <div>
        {header}
        <Card title="Choose a deal first" icon="folder" hue="purple">
          <Empty title="No deal is selected" icon="folder" action={<Link href="/deals/" className="btn btn-primary">Go to deals</Link>}>
            Pick a deal, then come back to check its facts.
          </Empty>
        </Card>
      </div>
    );
  }

  return (
    <div>
      {header}
      {counts.OPEN > 0 ? (
        <NextStep href="/calculations/" label="Numbers and checks">
          Open a row to check it. {counts.OPEN} facts are still to review. When you are happy, go on to the numbers.
        </NextStep>
      ) : (
        <NextStep href="/calculations/" label="Numbers and checks">
          {rows.length > 0 ? "Every fact has been reviewed. Go on to the numbers and checks." : "Upload and read the document first."}
        </NextStep>
      )}
      {isReadOnlyAi && (
        <Alert tone="info" title="Read only">
          The AI account can look but cannot accept or change facts. A person must do that.
        </Alert>
      )}

      <Tabs
        label="Review facts sections"
        idPrefix="facts-tab"
        current={tab}
        onPick={(k) => setTab(k as Tab)}
        tabs={[
          { key: "facts", label: "Facts", count: rows.length },
          { key: "page", label: "Page viewer" },
          { key: "market", label: "Market data" },
        ]}
      />

      {tab === "facts" && (
        <Card
          title="Facts found in the document"
          icon="list"
          hue="purple"
          total={rows.length}
          extra={
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setReloads((n) => n + 1)} aria-label="Reload facts">
              <Icon name="refresh" size={14} />
              Reload
            </button>
          }
        >
          {loading && <Loading>Loading facts… a long document can take a few seconds.</Loading>}
          {loadError && (
            <div className="x-card-b pad">
              <Alert title="Could not load the facts">{plainError(loadError)}</Alert>
            </div>
          )}
          {!loading && !loadError && rows.length === 0 && (
            <Empty title="No facts yet" icon="upload" action={<Link href="/deal-room/" className="btn btn-primary">Upload document</Link>}>
              Upload the RHP and let Aura read it. The facts will appear here.
            </Empty>
          )}
          {!loading && rows.length > 0 && (
            <>
              <p className="muted sa-legend">
                Who stands behind a value: <b>verified fact</b> (read from the document and accepted) or <b>reviewer judgement</b>{" "}
                (changed or marked by a person). Facts not yet decided say so.
              </p>
              <DataTable
                rows={shownRows}
                columns={columns}
                rowKey={(r) => r.id}
                label="Facts found in the document"
                searchPlaceholder="Search facts, sections or values"
                pageSize={15}
                emptyText="No facts with this status."
                toolbarExtra={
                  <div className="x-seg" role="group" aria-label="Show facts by status">
                    {FILTERS.map((f) => (
                      <button key={f.key} type="button" aria-pressed={filter === f.key} onClick={() => setFilter(f.key)}>
                        {f.label} ({counts[f.key]})
                      </button>
                    ))}
                  </div>
                }
                renderDetail={(r) => (
                  <FactDetail
                    key={r.id}
                    row={r}
                    dealId={dealId}
                    actingUserId={actingUserId}
                    isReadOnlyAi={isReadOnlyAi}
                    onChanged={refreshTree}
                    onShowPage={showOnPage}
                  />
                )}
              />
            </>
          )}
        </Card>
      )}

      {tab === "page" && (
        <Card title="Page viewer" icon="file" hue="sky" pad>
          <form className="inline-form" onSubmit={handlePageSubmit} aria-label="Open a page">
            <label htmlFor="pv-doc" className="sr-only">
              Document
            </label>
            <select id="pv-doc" className="text-input" value={pageDoc} onChange={(e) => setLiveDocId(e.target.value)}>
              {docs.length === 0 && <option value="">No documents</option>}
              {docs.map((d) => (
                <option key={docIdOf(d)} value={docIdOf(d)}>
                  {d.filename} ({docTypeLabel(d.doc_type)}, {d.page_count} pages)
                </option>
              ))}
            </select>
            <label htmlFor="pv-page">Page</label>
            <input id="pv-page" type="number" min={1} className="text-input sa-num" value={livePageNo} onChange={(e) => setLivePageNo(e.target.value)} />
            <button type="submit" className="btn" disabled={liveLoading || !pageDoc}>
              {liveLoading ? "Opening…" : "Open page"}
            </button>
            {liveShown && (
              <>
                <button type="button" className="btn btn-ghost btn-sm" disabled={liveLoading || liveShown.page <= 1} onClick={() => showOnPage(liveShown.doc, liveShown.page - 1)}>
                  Previous
                </button>
                <button type="button" className="btn btn-ghost btn-sm" disabled={liveLoading} onClick={() => showOnPage(liveShown.doc, liveShown.page + 1)}>
                  Next
                </button>
              </>
            )}
          </form>
          {liveLoading && <Loading>Opening the page…</Loading>}
          {liveError && <Alert title="Could not open the page">{plainError(liveError)}</Alert>}
          {!liveLoading && !liveError && !liveShown && (
            <p className="muted u-mt u-mb0">No page queried yet. Pick a page, or press &quot;Show on page&quot; on a fact.</p>
          )}
          {liveShown && liveImage && (
            <div className="u-mt">
              <p className="muted">
                Page {liveShown.page}. {liveBoxes && liveBoxes.length > 0 ? `${liveBoxes.length} tables or values marked.` : "Nothing marked on this page."}
              </p>
              <div className="sa-stage">
                {/* eslint-disable-next-line @next/next/no-img-element -- a data: URL from the API; next/image cannot optimise it in a static export */}
                <img src={liveImage} alt={`Page ${liveShown.page} of the document`} />
                {liveBoxes && liveBoxes.length > 0 && (
                  <svg className="sa-overlay" viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true">
                    {liveBoxes.map((b, i) => {
                      const x0 = Number(b.box.x0);
                      const y0 = Number(b.box.y0);
                      return (
                        <rect key={`${b.label}-${i}`} x={x0} y={y0} width={Number(b.box.x1) - x0} height={Number(b.box.y1) - y0} className="sa-box">
                          <title>{b.label}</title>
                        </rect>
                      );
                    })}
                  </svg>
                )}
              </div>
            </div>
          )}
        </Card>
      )}

      {tab === "market" && (
        <Card title="Market data" icon="chart" hue="teal" pad>
          <MarketSnapshotsPanel dealId={dealId} />
        </Card>
      )}

      <p className="muted u-mt">
        Facts are read by code and checked by people. This is a draft for review, not investment advice. If two readings of a fact disagree,{" "}
        <Link href="/conflict-court/">see Facts that disagree</Link>.
      </p>
    </div>
  );
}

// ------------------------------------------------------------------ one fact, opened under its row

interface FactDetailProps {
  row: FactRow;
  dealId: string;
  actingUserId: string;
  isReadOnlyAi: boolean;
  onChanged: () => Promise<void>;
  onShowPage: (docId: string | null, page: number | null) => void;
}

function FactDetail({ row, dealId, actingUserId, isReadOnlyAi, onChanged, onShowPage }: FactDetailProps) {
  const { field } = row;
  const [cands, setCands] = useState<CandidateRecord[]>([]);
  const [lineage, setLineage] = useState<FieldLineageVersion[]>([]);
  const [loadedFor, setLoadedFor] = useState(-1);
  const [nonce, setNonce] = useState(0);
  const [candError, setCandError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");
  const [editUnit, setEditUnit] = useState("INR");
  const [reason, setReason] = useState("");
  const [changed, setChanged] = useState(false);
  const [regenStatus, setRegenStatus] = useState<string | null>(null);
  const [staleMetrics, setStaleMetrics] = useState<MetricRunItem[]>([]);
  const [depRecomputeMsg, setDepRecomputeMsg] = useState<string | null>(null);
  const [ruleChanges, setRuleChanges] = useState<RuleChange[] | null>(null);

  useEffect(() => {
    let alive = true;
    void Promise.all([
      getFieldCandidates(actingUserId, dealId, field.field_key, field.period_key),
      getFieldLineage(actingUserId, dealId, field.field_key, field.period_key),
    ]).then(([cResp, lResp]) => {
      if (!alive) return;
      if (cResp.httpStatus === 200 && cResp.envelope) {
        setCands(cResp.envelope.result.candidates ?? []);
        setCandError(null);
      } else {
        setCands([]);
        setCandError(formatRouteError(cResp.httpStatus, cResp.errorMessage));
      }
      setLineage(lResp.httpStatus === 200 && lResp.envelope ? lResp.envelope.result.versions ?? [] : []);
      setLoadedFor(nonce);
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId, field.field_key, field.period_key, nonce]);

  const loadingCands = loadedFor !== nonce;
  const provenance = fieldProvenance(field);
  const state = plainFieldState(field.state);
  const conf = confidenceWord(row.confidence);
  const reasonOk = reason.trim().length >= MIN_REASON;

  async function act(run: () => Promise<{ httpStatus: number; errorMessage: string | null; envelope: unknown }>, done: string) {
    setBusy(true);
    setCandError(null);
    setMessage(null);
    const resp = await run();
    if (resp.httpStatus === 200 && resp.envelope) {
      setMessage(done);
      setChanged(true);
      setReason("");
      setEditValue("");
      setDepRecomputeMsg(null);
      setRuleChanges(null);
      const metricsResp = await getDealMetrics(actingUserId, dealId);
      if (metricsResp.httpStatus === 200 && metricsResp.envelope) {
        const items = metricsResp.envelope.result.items ?? [];
        setStaleMetrics(items.filter((m) => m.status === "STALE"));
      }
      await onChanged();
      setNonce((n) => n + 1);
    } else {
      setCandError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
    setBusy(false);
  }

  const accept = (c: CandidateRecord) =>
    act(
      () => acceptEvidenceCandidate(actingUserId, dealId, field.field_key, { candidate_id: c.candidate_id, period_key: field.period_key, reason: reason.trim() || undefined }),
      `Accepted ${candidateValue(c as DealCandidate) || "the value"} for ${row.name}.`,
    );

  function saveEdit(e: FormEvent) {
    e.preventDefault();
    if (!editValue.trim() || !reasonOk) return;
    void act(
      () => correctEvidenceValue(actingUserId, dealId, field.field_key, { value: editValue.trim(), unit: editUnit.trim() || "INR", period_key: field.period_key, reason: reason.trim() }),
      `Saved the new value ${editValue.trim()} for ${row.name}.`,
    );
  }

  const notInDocument = () =>
    act(() => markEvidenceNotAvailable(actingUserId, dealId, field.field_key, { period_key: field.period_key, reason: reason.trim() }), `Marked ${row.name} as not in the document.`);

  const dependentFormulas = dependentFormulasForField(
    field.field_key,
    staleMetrics.map((m) => m.formula_id),
  );

  async function handleRecomputeDependents() {
    if (dependentFormulas.length === 0) return;
    setBusy(true);
    setCandError(null);
    const prevRunResp = await getLatestComplianceRun(actingUserId, dealId);
    const prevRows: CheckRow[] = prevRunResp.httpStatus === 200 && prevRunResp.envelope ? ((prevRunResp.envelope.result as CheckRun).results ?? []) : [];

    const calcResp = await runDealCalculations(actingUserId, dealId, { price_basis: "cap", formulas: dependentFormulas });
    if (calcResp.httpStatus === 200 && calcResp.envelope) {
      setDepRecomputeMsg(`Recomputed only dependent formulas (${dependentFormulas.join(", ")}).`);
      const freshMetrics = await getDealMetrics(actingUserId, dealId);
      if (freshMetrics.httpStatus === 200 && freshMetrics.envelope) {
        setStaleMetrics((freshMetrics.envelope.result.items ?? []).filter((m) => m.status === "STALE"));
      }
      const nextRunResp = await runDealCompliance(actingUserId, dealId, {});
      if (nextRunResp.httpStatus === 200 && nextRunResp.envelope) {
        const nextRows: CheckRow[] = (nextRunResp.envelope.result as CheckRun).results ?? [];
        setRuleChanges(diffComplianceRules(prevRows, nextRows));
      }
    } else {
      setCandError(formatRouteError(calcResp.httpStatus, calcResp.errorMessage));
    }
    setBusy(false);
  }

  async function handleRegenerate() {
    setBusy(true);
    setCandError(null);
    const [outResp, verResp] = await Promise.all([buildDealOutput(actingUserId, dealId, "all"), listDealVersions(actingUserId, dealId)]);
    if (outResp.httpStatus === 200 && outResp.envelope) {
      const n = verResp.httpStatus === 200 && verResp.envelope ? (verResp.envelope.result.items ?? []).length : 0;
      setRegenStatus(`Draft files rebuilt${n ? ` (deal version ${n})` : ""}. Draft for review, not investment advice.`);
    } else {
      setCandError(formatRouteError(outResp.httpStatus, outResp.errorMessage));
    }
    setBusy(false);
  }

  return (
    <div className="row-detail">
      <Facts
        items={[
          ["As printed (with unit)", row.printedValue || "Not found"],
          ["Stored value", row.storedValue || "Not found"],
          ["Period", row.period || "Not tied to a period"],
          ["Page", row.page ? `p. ${row.page}` : "Not available"],
          ["Confidence", <Badge key="c" tone={conf.tone}>{conf.word}</Badge>],
          ["Status", <Badge key="s" tone={state.tone}>{state.word}</Badge>],
          [
            "Who stands behind it",
            provenance ? <Badge key="p" tone={PROVENANCE_TONE[provenance]}>{PROVENANCE_LABEL[provenance]}</Badge> : <Badge key="p">Not decided yet</Badge>,
          ],
        ]}
      />
      {row.excerpt && <blockquote className="x-quote">“{row.excerpt}”</blockquote>}
      {field.accepted?.reason && <p className="muted u-mt">Reason given: {field.accepted.reason}</p>}

      <h3 className="sa-h">What the document says ({cands.length})</h3>
      {loadingCands && <Loading>Loading readings…</Loading>}
      {!loadingCands && cands.length === 0 && !candError && <p className="muted">No readings for this fact.</p>}
      {cands.length > 0 && (
        <ul className="x-rows sa-cands">
          {cands.map((c) => {
            const isChosen = field.accepted?.candidate_id === c.candidate_id;
            const cc = confidenceWord(c.confidence);
            return (
              <li key={c.candidate_id} className="x-row">
                <span className="x-row-t">
                  <span className="x-row-title">{candidateValue(c as DealCandidate) || "No value"}</span>
                  <span className="x-row-meta">
                    Stored: {candidateStoredValue(c as DealCandidate) || "—"} · {readerLabel(c.reader)} · {candidatePage(c as DealCandidate) ? `p. ${candidatePage(c as DealCandidate)}` : "page not known"}
                    {c.basis ? ` · ${c.basis.toLowerCase()}` : ""}
                  </span>
                </span>
                <Badge tone={cc.tone}>{cc.word}</Badge>
                {isChosen && <Badge tone="ok">In use</Badge>}
                <button type="button" className="btn btn-sm btn-ghost" onClick={() => onShowPage(c.source_document_id, candidatePage(c as DealCandidate))}>
                  <Icon name="eye" size={14} />
                  Show on page
                </button>
                <button type="button" className="btn btn-sm btn-primary" disabled={busy || isReadOnlyAi || isChosen} onClick={() => void accept(c)}>
                  Use this value
                </button>
              </li>
            );
          })}
        </ul>
      )}

      <form className="x-form u-mt" onSubmit={saveEdit} aria-label={`Change ${row.name}`}>
        <div className="x-field">
          <label htmlFor={`ev-val-${row.id}`}>New value (exact, as text)</label>
          <input id={`ev-val-${row.id}`} type="text" inputMode="decimal" maxLength={64} value={editValue} onChange={(e) => setEditValue(e.target.value)} />
        </div>
        <div className="x-field">
          <label htmlFor={`ev-unit-${row.id}`}>Unit</label>
          <input id={`ev-unit-${row.id}`} type="text" maxLength={32} value={editUnit} onChange={(e) => setEditUnit(e.target.value)} />
        </div>
        <div className="x-field sa-wide">
          <label htmlFor={`ev-reason-${row.id}`}>Reason (at least {MIN_REASON} letters, needed to change or mark)</label>
          <input id={`ev-reason-${row.id}`} type="text" value={reason} onChange={(e) => setReason(e.target.value)} aria-invalid={reason.length > 0 && !reasonOk} />
        </div>
        <div className="x-form-actions">
          <button type="submit" className="btn" disabled={busy || isReadOnlyAi || !editValue.trim() || !reasonOk}>
            <Icon name="edit" size={14} />
            Save new value
          </button>
          <button type="button" className="btn btn-ghost" disabled={busy || isReadOnlyAi || !reasonOk} onClick={() => void notInDocument()}>
            Not in document
          </button>
          {isReadOnlyAi && <span className="muted">The AI account cannot change facts.</span>}
        </div>
        <p className="muted u-mb0">Use &quot;Not in document&quot; when the document does not give this fact, or it is Not applicable to this issue.</p>
      </form>

      {candError && <Alert title="That did not work">{plainError(candError)}</Alert>}
      {message && <Alert tone="ok">{message}</Alert>}
      {changed && (
        <div className="u-mt">
          {(staleMetrics.length > 0 || dependentFormulas.length > 0) && (
            <div className="u-gap u-mb">
              {staleMetrics.map((m) => (
                <Badge key={m.metric_id} tone="attn">
                  {m.formula_id}: needs re-review
                </Badge>
              ))}
              {dependentFormulas.length > 0 && (
                <button type="button" className="btn btn-sm btn-primary" disabled={busy || isReadOnlyAi} onClick={() => void handleRecomputeDependents()}>
                  <Icon name="refresh" size={14} />
                  Recompute dependents only ({dependentFormulas.join(", ")})
                </button>
              )}
            </div>
          )}
          {depRecomputeMsg && <Alert tone="ok">{depRecomputeMsg}</Alert>}
          {ruleChanges !== null && (
            <Alert tone={ruleChanges.length > 0 ? "warn" : "info"} title="Rules changed after recompute">
              {ruleChanges.length === 0 ? (
                <span>No policy rule verdicts changed.</span>
              ) : (
                <ul className="u-mb0">
                  {ruleChanges.map((rc) => (
                    <li key={rc.rule_key}>
                      <code>{rc.rule_key}</code>: {rc.fromVerdict ?? "—"} → {rc.toVerdict ?? "—"}
                    </li>
                  ))}
                </ul>
              )}
            </Alert>
          )}
          <div className="u-gap u-mt">
            <button type="button" className="btn btn-sm" disabled={busy || isReadOnlyAi} onClick={() => void handleRegenerate()}>
              <Icon name="refresh" size={14} />
              Regenerate draft files
            </button>
            <span className="muted">Rebuild the Excel and note so they use the new value.</span>
          </div>
        </div>
      )}
      {regenStatus && <Alert tone="ok">{regenStatus}</Alert>}

      {lineage.length > 0 && (
        <>
          <h3 className="sa-h">History of this fact</h3>
          <div className="table-wrap">
            <table className="data-table" aria-label="Field lineage versions">
              <thead>
                <tr>
                  <th scope="col">Version</th>
                  <th scope="col">Value</th>
                  <th scope="col">Page</th>
                  <th scope="col">By</th>
                  <th scope="col">When</th>
                  <th scope="col">Reason</th>
                </tr>
              </thead>
              <tbody>
                {lineage.map((v) => (
                  <tr key={v.accepted_value_id}>
                    <td className="u-num">{v.version}</td>
                    <td>{v.not_available ? "Not in document" : [v.value, v.unit && v.unit !== "INR" ? v.unit : ""].filter(Boolean).join(" ") || "—"}</td>
                    <td>{v.pdf_page_index ? `p. ${v.pdf_page_index}` : "—"}</td>
                    <td>{v.accepted_by}</td>
                    <td>{shortDate(v.accepted_at)}</td>
                    <td>{v.reason ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
