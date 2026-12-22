"use client";

/**
 * Step 2, "Review facts": every fact Aura read, where it came from (page and quote), and a way to
 * accept it, edit it or mark it as not in the document. Market data and the page viewer are tabs.
 * The SYNTHETIC preview (facts/SyntheticFacts) shows a made-up 554-page document in VirtualizedPageViewer.
 */
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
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
  acceptAllAgreedFacts,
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
import { PROVENANCE_LABEL, fieldProvenance } from "../lib/provenance";
import { useRole } from "../lib/role-context";
import { shortDate, type CheckRow, type CheckRun } from "./checks/words";
import { blobToDataUrl, docTypeLabel, isAiRole, readerLabel } from "./facts/labels";
import { buildRows, candidatePage, candidateValue, confidenceWord, loadAllCandidates, type DealCandidate, type FactRow } from "./facts/model";
import { SyntheticFacts } from "./facts/SyntheticFacts";
import { Icon } from "./icons";
import { MarketSnapshotsPanel } from "./MarketSnapshotsPanel";
import { DataTable, type Column } from "./table";
import { DetailPanel, FactTiles, HelpTip, NextList, PanelCol, PanelCols, pageWords, type NextTone } from "./ui";
import { Alert, Badge, Card, Empty, Loading, PageHead, Tabs, plainError } from "./x";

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
  const [agreedBusy, setAgreedBusy] = useState(false);
  const [agreedMsg, setAgreedMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null);

  async function handleAcceptAgreed() {
    if (!dealId) return;
    setAgreedBusy(true);
    setAgreedMsg(null);
    const resp = await acceptAllAgreedFacts(actingUserId, dealId);
    setAgreedBusy(false);
    if (resp.httpStatus !== 200 || !resp.envelope) {
      setAgreedMsg({ tone: "error", text: formatRouteError(resp.httpStatus, resp.errorMessage) });
      return;
    }
    const r = resp.envelope.result;
    const why = Object.entries(r.left_by_reason).map(([k, n]) => `${n} ${k}`).join(", ");
    setAgreedMsg({
      tone: "ok",
      text: `Accepted ${r.accepted} facts. ${r.left_for_review} left for you to check${why ? ` (${why})` : ""}.`,
    });
    setReloads((n) => n + 1);
  }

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
      label: "Value",
      num: true,
      render: (r) =>
        r.printedValue || r.storedValue ? (
          <span className="x-row-t">
            <span className="x-row-title">{r.printedValue || r.storedValue}</span>
          </span>
        ) : (
          <span className="muted">Not found</span>
        ),
      sortValue: (r) => r.value,
    },
    { key: "page", label: "Found on", render: (r) => (r.page ? pageWords(r.page) : <span className="muted">Not recorded</span>), sortValue: (r) => r.page ?? 0 },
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
              {syntheticEnabled ? "Back to live data" : "Try example data"}
            </button>
          )
        }
      />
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
      {isReadOnlyAi && (
        <Alert tone="info" title="Read only">
          The AI account can look but cannot accept or change facts. A person must do that.
        </Alert>
      )}
      {!isReadOnlyAi && (
        <div className="u-mb">
          <button type="button" className="btn btn-primary" disabled={agreedBusy} onClick={() => void handleAcceptAgreed()}>
            {agreedBusy ? "Accepting…" : "Accept all agreed facts"}
          </button>
          <span className="muted"> Accepts every fact where all readings agree. Facts that disagree, have a conflict or come only from a scan stay for you.</span>
          {agreedMsg && (
            <Alert tone={agreedMsg.tone === "ok" ? "ok" : "crit"} title={agreedMsg.tone === "ok" ? "Done" : "Could not accept"}>
              {agreedMsg.text}
            </Alert>
          )}
        </div>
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
            <>
            <HelpTip title="Who stands behind a value" label="What the source labels mean">
              <span className="tip-legend">
                <span><Badge tone="ok">verified fact</Badge> Read from a cited page and accepted.</span>
                <span><Badge tone="info">system calculation</Badge> Worked out exactly by code.</span>
                <span><Badge tone="attn">AI narrative</Badge> Drafted by AI; a person must check it.</span>
                <span><Badge>reviewer judgement</Badge> Changed or decided by a person.</span>
              </span>
            </HelpTip>
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setReloads((n) => n + 1)} aria-label="Reload facts">
              <Icon name="refresh" size={14} />
              Reload
            </button>
            </>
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
              <DataTable
                rows={shownRows}
                columns={columns}
                rowKey={(r) => r.id}
                label="Facts found in the document"
                searchPlaceholder="Search facts, sections or values"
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
                    docName={docs.find((d) => docIdOf(d) === r.docId)?.filename ?? null}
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

    </div>
  );
}

// ------------------------------------------------------------------ one fact, opened under its row

interface FactDetailProps {
  row: FactRow;
  docName: string | null;
  dealId: string;
  actingUserId: string;
  isReadOnlyAi: boolean;
  onChanged: () => Promise<void>;
  onShowPage: (docId: string | null, page: number | null) => void;
}

function FactDetail({ row, docName, dealId, actingUserId, isReadOnlyAi, onChanged, onShowPage }: FactDetailProps) {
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
  const [mode, setMode] = useState<"correct" | "missing" | null>(null);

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
      setMode(null);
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
      () => correctEvidenceValue(actingUserId, dealId, field.field_key, { value: editValue.trim(), unit: editUnit.trim() || "INR", period_key: field.period_key, reason: reason.trim(), from_candidate_id: best?.candidate_id }),
      `Saved the new value ${editValue.trim()} for ${row.name}.`,
    );
  }

  function confirmNotInDocument(e: FormEvent) {
    e.preventDefault();
    if (reasonOk) void notInDocument();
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

  const best = cands.find((c) => candidatePage(c as DealCandidate) === row.page) ?? cands[0] ?? null;
  const bestChosen = best !== null && field.accepted?.candidate_id === best.candidate_id;
  const lettersLeft = Math.max(0, MIN_REASON - reason.trim().length);
  const reasonHint = (
    <span className={`act-hint ${reasonOk ? "ok" : ""}`}>{reasonOk ? "Reason is long enough." : `Write ${lettersLeft} more letter${lettersLeft === 1 ? "" : "s"}.`}</span>
  );

  function openMode(m: "correct" | "missing") {
    setReason("");
    setCandError(null);
    setMode(m);
  }

  function openCorrect() {
    setEditUnit(best?.unit_canonical || best?.unit || "INR");
    openMode("correct");
  }

  // A guest's deal is private to that guest, so a guest id in its history is always the visitor.
  const historyWho = (id: string) => (id === actingUserId || id.startsWith("guest-") ? "You" : id);

  const leadNumber = (t: string) => (t.match(/-?[\d,]+(?:\.\d+)?/)?.[0] ?? t).replace(/,/g, "");
  const storedDiffers = Boolean(row.storedValue) && leadNumber(row.storedValue) !== leadNumber(row.printedValue);
  const hasValue = Boolean(row.printedValue || row.storedValue);
  const next: Array<[NextTone, ReactNode]> = [];
  if (field.state === "OPEN" && hasValue) next.push(["warn", `Compare the value with ${row.page ? `page ${row.page}` : "the document"}. If it matches, press Use this value.`]);
  if (field.state === "OPEN" && !hasValue) next.push(["warn", "Aura did not find this fact. Enter it if the document gives it, or mark it Not in document."]);
  if (field.state === "ACCEPTED") next.push(["ok", "Checked. The numbers and the note use this value."]);
  if (field.state === "NOT_AVAILABLE") next.push(["info", "Marked as not in the document. The note will say Not available."]);
  if (cands.length > 1) next.push(["info", `Aura found ${cands.length} readings of this fact. Look at the others below before you choose.`]);
  if (isReadOnlyAi) next.push(["info", "The AI account can only read. A person must accept or change facts."]);

  return (
    <DetailPanel
      actions={
        <>
          <span className="muted small">{best ? `Read by ${readerLabel(best.reader).toLowerCase()}` : "No reading kept"}</span>
          <span className="grow" />
          {row.page && (
            <button type="button" className="btn btn-primary btn-sm" onClick={() => onShowPage(row.docId, row.page)}>
              <Icon name="eye" size={14} />
              Show page {row.page}
              <Icon name="arrowRight" size={14} />
            </button>
          )}
        </>
      }
    >
      <PanelCols wide>
        <PanelCol title="The value">
          <div className="bigv">
            <span className="bigv-n">{row.printedValue || row.storedValue || "Not found"}</span>
            <span className="bigv-m">{row.page ? `Printed on page ${row.page}` : "No page recorded"}</span>
            {storedDiffers && <span className="bigv-m">Stored as {row.storedValue}</span>}
          </div>
          <span className="u-gap">
            <Badge tone={state.tone}>{state.word}</Badge>
            {conf.word !== "Not scored" && <Badge tone={conf.tone}>{`${conf.word} confidence`}</Badge>}
          </span>
        </PanelCol>
        <PanelCol title="Key facts">
          <FactTiles
            items={[
              { icon: "clock", hue: "sky", label: "Period", value: row.period || "Not tied to a period" },
              { icon: "layers", hue: "violet", label: "Section", value: row.section || "Not grouped" },
              { icon: "file", hue: "purple", label: "Where it came from", value: pageWords(row.page), hint: docName ?? undefined },
              { icon: "shield", hue: "teal", label: "Who stands behind it", value: provenance ? PROVENANCE_LABEL[provenance] : "Not decided yet" },
            ]}
          />
        </PanelCol>
        <PanelCol title={mode === "correct" ? "Reject and correct" : mode === "missing" ? "Not in document" : "What to do next"}>
          {mode === null && <NextList items={next.length ? next : [["info", "Nothing to do for this fact."]]} />}
          {mode === null && !isReadOnlyAi && (
            <div className="pc-acts">
              <button type="button" className="btn btn-primary btn-sm" disabled={busy || !best || bestChosen} onClick={() => best && void accept(best)}>
                <Icon name="check" size={14} />
                {bestChosen ? "Value in use" : "Use this value"}
              </button>
              <button type="button" className="btn btn-sm" aria-expanded={false} onClick={openCorrect}>
                <Icon name="edit" size={14} />
                Reject and correct
              </button>
              <button type="button" className="btn btn-sm btn-ghost" aria-expanded={false} onClick={() => openMode("missing")}>
                <Icon name="xCircle" size={14} />
                Not in document
              </button>
            </div>
          )}

          {mode === "correct" && (
            <form className="pc-form" onSubmit={saveEdit} aria-label={`Change ${row.name}`}>
              <div className="x-field">
                <label htmlFor={`ev-val-${row.id}`}>Correct value (exactly as printed)</label>
                <input id={`ev-val-${row.id}`} type="text" inputMode="decimal" maxLength={64} value={editValue} onChange={(e) => setEditValue(e.target.value)} />
              </div>
              <div className="x-field">
                <label htmlFor={`ev-unit-${row.id}`}>Unit</label>
                <input id={`ev-unit-${row.id}`} type="text" maxLength={32} value={editUnit} onChange={(e) => setEditUnit(e.target.value)} />
                <small>{best ? `Aura read this in ${best.unit_canonical || best.unit || "INR"}. Keep the same unit unless the page says otherwise.` : "Use the unit printed on the page."}</small>
              </div>
              <div className="x-field">
                <label htmlFor={`ev-reason-${row.id}`}>Why is the reading wrong?</label>
                <input id={`ev-reason-${row.id}`} type="text" placeholder="e.g. The table shows 856.47, not 856.74" value={reason} onChange={(e) => setReason(e.target.value)} aria-invalid={reason.length > 0 && !reasonOk} />
                {reasonHint}
              </div>
              {best && <p className="act-hint u-mb0">The new value keeps the source: {pageWords(candidatePage(best as DealCandidate), docName ?? undefined)}.</p>}
              <div className="pc-acts">
                <button type="submit" className="btn btn-primary btn-sm" disabled={busy || !editValue.trim() || !reasonOk}>
                  <Icon name="check" size={14} />
                  Save the correct value
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setMode(null)}>
                  Cancel
                </button>
              </div>
            </form>
          )}

          {mode === "missing" && (
            <form className="pc-form" onSubmit={confirmNotInDocument} aria-label={`Mark ${row.name} as not in the document`}>
              <NextList items={[["info", "Use this when the document does not give this fact, or it is Not applicable to this issue. The note will say Not available."]]} />
              <div className="x-field">
                <label htmlFor={`ev-miss-${row.id}`}>Reason</label>
                <input id={`ev-miss-${row.id}`} type="text" placeholder="e.g. The RHP has no figure for this period" value={reason} onChange={(e) => setReason(e.target.value)} aria-invalid={reason.length > 0 && !reasonOk} />
                {reasonHint}
              </div>
              <div className="pc-acts">
                <button type="submit" className="btn btn-danger btn-sm" disabled={busy || !reasonOk}>
                  <Icon name="xCircle" size={14} />
                  Mark as not in document
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setMode(null)}>
                  Cancel
                </button>
              </div>
            </form>
          )}
        </PanelCol>
      </PanelCols>

      {(candError || changed) && (
        <PanelCols wide>
          <PanelCol title="What just happened">
            {candError ? (
              <NextList items={[["warn", `That did not work. ${plainError(candError)}`]]} />
            ) : (
              <NextList items={[["ok", message ?? "Saved."]]} />
            )}
            {staleMetrics.length > 0 && (
              <span className="u-gap u-mt">
                {staleMetrics.map((m) => (
                  <Badge key={m.metric_id} tone="attn">
                    {m.formula_id}: needs re-review
                  </Badge>
                ))}
              </span>
            )}
          </PanelCol>
          <PanelCol title="Numbers and rules">
            {changed ? (
              <NextList
                items={[
                  dependentFormulas.length > 0
                    ? ["warn", `${dependentFormulas.length} calculation${dependentFormulas.length === 1 ? "" : "s"} use this fact: ${dependentFormulas.join(", ")}.`]
                    : ["info", "No calculation uses this fact."],
                  ...(depRecomputeMsg ? ([["ok", depRecomputeMsg]] as Array<[NextTone, ReactNode]>) : []),
                  ...(ruleChanges === null
                    ? []
                    : ruleChanges.length === 0
                      ? ([["ok", "Rules changed after recompute: none. No policy rule verdicts changed."]] as Array<[NextTone, ReactNode]>)
                      : ruleChanges.map(
                          (rc): [NextTone, ReactNode] => [
                            "warn",
                            <>
                              Rules changed after recompute: <code>{rc.rule_key}</code> {rc.fromVerdict ?? "—"} → {rc.toVerdict ?? "—"}
                            </>,
                          ],
                        )),
                ]}
              />
            ) : (
              <p className="muted u-mb0">Nothing changed yet.</p>
            )}
          </PanelCol>
          <PanelCol title="After your change">
            {changed ? (
              <>
                <NextList items={[["info", "Rebuild the numbers, then the Excel and note, so they use the new value."], ...(regenStatus ? ([["ok", regenStatus]] as Array<[NextTone, ReactNode]>) : [])]} />
                <div className="pc-acts">
                  {dependentFormulas.length > 0 && (
                    <button type="button" className="btn btn-sm" disabled={busy || isReadOnlyAi} onClick={() => void handleRecomputeDependents()}>
                      <Icon name="refresh" size={14} />
                      Work out the numbers that use it ({dependentFormulas.join(", ")})
                    </button>
                  )}
                  <button type="button" className="btn btn-primary btn-sm" disabled={busy || isReadOnlyAi} onClick={() => void handleRegenerate()}>
                    <Icon name="refresh" size={14} />
                    Regenerate draft files
                  </button>
                </div>
              </>
            ) : (
              <p className="muted u-mb0">Try again, or pick another action above.</p>
            )}
          </PanelCol>
        </PanelCols>
      )}

      <PanelCols wide>
        <PanelCol title={row.page ? `What page ${row.page} says` : "What the page says"}>
          {row.excerpt ? <blockquote className="x-quote">“{row.excerpt}”</blockquote> : <p className="muted u-mb0">No text was kept for this page.</p>}
          {field.accepted?.reason && <p className="muted u-mt u-mb0">Reason given: {field.accepted.reason}</p>}
        </PanelCol>
        <PanelCol title={`All readings Aura found (${cands.length})`}>
          {loadingCands && <Loading>Loading readings…</Loading>}
          {!loadingCands && cands.length === 0 && <p className="muted u-mb0">No reading kept.</p>}
          {cands.length > 0 && (
            <ul className="rd rd-s">
              {cands.map((c) => {
                const isChosen = field.accepted?.candidate_id === c.candidate_id;
                const pageNo = candidatePage(c as DealCandidate);
                return (
                  <li key={c.candidate_id} className={isChosen ? "on" : ""}>
                    <span className="grow">
                      <span className="rd-v">{candidateValue(c as DealCandidate) || "No value"}</span>
                      <span className="rd-m">
                        {" "}
                        · {pageWords(pageNo)} · read by {readerLabel(c.reader).toLowerCase()}
                      </span>
                    </span>
                    {isChosen && <Badge tone="ok">In use</Badge>}
                    <button type="button" className="btn btn-sm btn-ghost" aria-label={`Show ${pageWords(pageNo)}`} onClick={() => onShowPage(c.source_document_id, pageNo)}>
                      <Icon name="eye" size={14} />
                    </button>
                    {!isChosen && cands.length > 1 && (
                      <button type="button" className="btn btn-sm" disabled={busy || isReadOnlyAi} onClick={() => void accept(c)}>
                        Use this one
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </PanelCol>
        <PanelCol title="History of this fact">
          {lineage.length === 0 ? (
            <p className="muted u-mb0">No decision yet. The first one you make shows here.</p>
          ) : (
            <ol className="hx" aria-label="Field lineage versions">
              {[...lineage].reverse().map((v) => (
                <li key={v.accepted_value_id}>
                  <span className="hx-top">
                    <b>{v.not_available ? "Not in document" : [v.value, v.unit && v.unit !== "INR" ? v.unit : ""].filter(Boolean).join(" ") || "—"}</b>
                    <span className="muted small">v{v.version}</span>
                  </span>
                  <span className="hx-m">
                    {historyWho(v.accepted_by)} · {shortDate(v.accepted_at)} · {v.pdf_page_index !== null ? pageWords(v.pdf_page_index) : v.not_available ? "No page" : "Typed by a person"}
                  </span>
                  {v.reason && <span className="hx-m">“{v.reason}”</span>}
                </li>
              ))}
            </ol>
          )}
        </PanelCol>
      </PanelCols>
    </DetailPanel>
  );
}
