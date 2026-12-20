"use client";

/** Step 3, "Numbers and checks": the bank checks (policy rules) and the key numbers, each worked out exactly
 *  from accepted facts. The AI never decides; a person reads the results. */
import { useCallback, useEffect, useState, type KeyboardEvent } from "react";
import {
  formatRouteError,
  getComplianceRun,
  getLatestComplianceRun,
  getDeal,
  getDealMetrics,
  listPolicyPacks,
  runDealCalculations,
  runDealCompliance,
  type PolicyPackItem,
} from "../lib/api";
import { lastCheckRun, rememberCheckRun } from "../lib/check-runs";
import { useDeal } from "../lib/deal-context";
import { diffComplianceRules, type RuleChange } from "../lib/dependents";
import { formatIndianNumber } from "../lib/p11-logic";
import { plainVerdict } from "../lib/plain-words";
import { blockProvenance, PROVENANCE_LABEL, PROVENANCE_PILL } from "../lib/provenance";
import { useRole } from "../lib/role-context";
import { SYNTHETIC_METRICS } from "../lib/synthetic-fixtures";
import { BankFiguresPanel } from "./checks/BankFiguresPanel";
import { MetricLineage, NoDeal, ReadOnlyNote } from "./checks/parts";
import {
  checkNextStep,
  countVerdicts,
  isPublicReference,
  plainBlocked,
  plainMetricName,
  plainReason,
  plainRuleName,
  PUBLIC_REFERENCE_BADGE,
  quoteReviewNotice,
  type CheckRow,
  type CheckRun,
} from "./checks/words";
import { packApprovalNotice } from "../lib/quote-status";
import { EvidenceDrawer, type EvidenceDrawerItem } from "./EvidenceDrawer";
import { Icon } from "./icons";
import { DetailPanel, FactTiles, HelpTip, NextList, Section, StatStrip } from "./ui";
import { Alert, Badge, Card, Empty, Loading, PageHead, plainError, Tabs } from "./x";
import { DataTable, type Column } from "./table";

const BASES = ["floor", "cap", "final"] as const;
type Basis = (typeof BASES)[number];
const BASIS_WORDS: Record<Basis, string> = { floor: "Lowest price", cap: "Highest price", final: "Final price" };
const UNIT_WORDS: Record<string, string> = { PERCENT: "%", INR: "₹", RATIO: "times", DAYS: "days", SHARES: "shares" };

interface MetricRow {
  metric_id: string;
  formula_id: string;
  value: string | null;
  unit: string;
  status: string;
  reason: string;
  period: string;
}

function toMetricRows(items: Array<Record<string, unknown>>): MetricRow[] {
  return items.map((m) => ({
    metric_id: String(m.metric_id ?? ""),
    formula_id: String(m.formula_id ?? ""),
    value: m.value === null || m.value === undefined ? null : String(m.value),
    unit: String(m.unit ?? ""),
    status: String(m.status ?? ""),
    reason: String(m.blocked_reason ?? m.reason ?? m.exception_code ?? ""),
    period: String(m.period ?? m.period_key ?? ""),
  }));
}

/** Stored metrics keep every run; show the ones for the chosen price basis (or those without a basis). */
function forBasis(rows: MetricRow[], basis: Basis): MetricRow[] {
  return rows.filter((r) => !r.period.includes(":") || r.period.endsWith(`:${basis}`));
}

export function CalculationSheetView() {
  const { actingUserId, actingUser, setApiMeta, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const { deal } = useDeal();
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";
  const [tab, setTab] = useState("checks");

  return (
    <div>
      <PageHead
        title="Numbers and checks"
        sub="The bank's rule checks and the key numbers, worked out exactly from the facts you accepted."
        actions={
          fixturesAllowed && (
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              aria-pressed={useSynthetic}
              aria-label="Toggle synthetic fixtures on Calculation Sheet"
              onClick={() => setSyntheticEnabled(!useSynthetic)}
            >
              {useSynthetic ? "Back to live data" : "Try example data"}
            </button>
          )
        }
      />
      <ReadOnlyNote isReadOnlyAi={isReadOnlyAi} />
      {!deal && !useSynthetic ? (
        <NoDeal what="run the bank checks and work out the numbers" />
      ) : (
        <>
          <Tabs
            label="Numbers and checks"
            idPrefix="calc-tab"
            current={tab}
            onPick={setTab}
            tabs={[
              { key: "checks", label: "Bank checks" },
              { key: "numbers", label: "Numbers" },
            ]}
          />
          <div role="tabpanel" aria-labelledby={`calc-tab-${tab}`}>
            {useSynthetic ? (
              tab === "checks" ? (
                <SyntheticChecks />
              ) : (
                <SyntheticNumbers />
              )
            ) : tab === "checks" ? (
              <BankChecks key={deal?.id} dealId={deal?.id ?? ""} actingUserId={actingUserId} isReadOnlyAi={isReadOnlyAi} onMeta={setApiMeta} />
            ) : (
              <Numbers key={deal?.id} dealId={deal?.id ?? ""} actingUserId={actingUserId} isReadOnlyAi={isReadOnlyAi} />
            )}
          </div>
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ bank checks
interface PanelProps {
  dealId: string;
  actingUserId: string;
  isReadOnlyAi: boolean;
}

function BankChecks({ dealId, actingUserId, isReadOnlyAi, onMeta }: PanelProps & { onMeta: ReturnType<typeof useRole>["setApiMeta"] }) {
  const [packs, setPacks] = useState<PolicyPackItem[]>([]);
  const [packId, setPackId] = useState("");
  const [run, setRun] = useState<CheckRun | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ruleChanges, setRuleChanges] = useState<RuleChange[] | null>(null);

  useEffect(() => {
    let alive = true;
    const saved = lastCheckRun(dealId);
    Promise.all([
      listPolicyPacks(actingUserId),
      getDeal(actingUserId, dealId),
      saved ? getComplianceRun(actingUserId, saved) : getLatestComplianceRun(actingUserId, dealId),
    ]).then(([packResp, dealResp, runResp]) => {
      if (!alive) return;
      const items = packResp.httpStatus === 200 ? packResp.envelope?.result.items ?? [] : [];
      const board = dealResp.httpStatus === 200 ? dealResp.envelope?.result.board : undefined;
      setPacks(items);
      setPackId(items.find((p) => p.board === board)?.pack_id ?? "");
      const stored = runResp?.httpStatus === 200 ? (runResp.envelope?.result as CheckRun | undefined) : undefined;
      if (stored && (stored.run_id || stored.compliance_run_id)) setRun(stored);
      if (packResp.httpStatus !== 200) setError(formatRouteError(packResp.httpStatus, packResp.errorMessage));
      setLoaded(true);
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId]);

  async function handleRunCompliance() {
    setRunning(true);
    setError(null);
    const prevRows = run?.results ?? [];
    const resp = await runDealCompliance(actingUserId, dealId, { policy_pack_id: packId || null });
    if (resp.envelope?.meta) onMeta(resp.envelope.meta);
    if (resp.httpStatus === 200 && resp.envelope) {
      const result = resp.envelope.result as CheckRun;
      if (prevRows.length > 0) {
        setRuleChanges(diffComplianceRules(prevRows, result.results ?? []));
      }
      setRun(result);
      rememberCheckRun(dealId, result.compliance_run_id ?? result.run_id);
      const fresh = await listPolicyPacks(actingUserId);
      if (fresh.httpStatus === 200 && fresh.envelope) setPacks(fresh.envelope.result.items ?? []);
    } else {
      setError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
    setRunning(false);
  }

  const rows: CheckRow[] = run?.results ?? [];
  const usedPack = packs.find((p) => p.pack_id === (run?.pack_id ?? run?.policy_pack_id ?? packId)) ?? null;
  const approvedBy = usedPack?.approved_by ?? null;
  const isPublic = isPublicReference(run?.policy_pack_status ?? usedPack?.status);
  const counts = countVerdicts(rows);
  const packStatus = run?.policy_pack_status ?? usedPack?.status;
  const approvalNotice = packApprovalNotice(packStatus, approvedBy);
  const columns: Column<CheckRow>[] = [
    { key: "check", label: "Check", sortValue: (r) => plainRuleName(r.rule_key), render: (r) => <span className="u-strong">{plainRuleName(r.rule_key)}</span> },
    {
      key: "result",
      label: "Result",
      sortValue: (r) => plainVerdict(r.verdict).word,
      render: (r) => {
        const v = plainVerdict(r.verdict);
        return (
          <Badge tone={v.tone} title={v.hint}>
            {v.word}
          </Badge>
        );
      },
    },
    { key: "why", label: "Why", sortValue: (r) => plainReason(r.reason_code, r.reason), render: (r) => <span className="muted">{plainReason(r.reason_code, r.reason)}</span> },
  ];

  return (
    <Card
      title="Bank checks"
      icon="checks"
      hue="teal"
      total={rows.length || undefined}
      extra={
        <div className="u-gap">
          <label htmlFor="policy-pack-select" className="sr-only">
            Policy pack
          </label>
          <select id="policy-pack-select" aria-label="Policy pack" value={packId} onChange={(e) => setPackId(e.target.value)}>
            <option value="">Default rule set for this deal</option>
            {packs.map((p) => (
              <option key={p.pack_id} value={p.pack_id}>
                {p.name} (version {p.version})
              </option>
            ))}
          </select>
          <button type="button" className="btn btn-primary" disabled={running || isReadOnlyAi} onClick={() => void handleRunCompliance()}>
            <Icon name="refresh" size={15} />
            {running ? "Running…" : rows.length ? "Run checks again" : "Run checks"}
          </button>
        </div>
      }
    >
      {!loaded && <Loading>Loading the last checks…</Loading>}
      {error && (
        <div className="pad-x">
          <Alert title="The checks could not run.">{plainError(error)}</Alert>
        </div>
      )}
      {loaded && rows.length === 0 && !error && (
        <Empty title="No checks run yet" icon="checks">
          <p className="u-mb0">Press Run checks. Each bank rule gets a result and a reason.</p>
        </Empty>
      )}
      {rows.length > 0 && (
        <>
          <div className="b-summary" aria-live="polite">
            <StatStrip
              label="Check results"
              items={[
                { label: "pass", value: counts.pass, tone: "ok", icon: "check" },
                { label: "fail", value: counts.fail, tone: "crit", icon: "xCircle" },
                { label: "need a person", value: counts.review, tone: "attn", icon: "user" },
                { label: "waiting for input", value: counts.later, tone: "neutral", icon: "clock" },
              ]}
            />
            <span className="grow" />
            {(isPublic || approvalNotice) && (
              <span className="u-gap muted small">
                {isPublic ? PUBLIC_REFERENCE_BADGE : approvalNotice}
                <HelpTip title="Where these rules come from" label="Where the rules come from">
                  {isPublic ? (
                    <>
                      Each rule quotes an official SEBI, SCRR or RBI text. The bank has not approved them as its own policy yet, so
                      every result is for a person to review.
                    </>
                  ) : (
                    <>Status: unapproved pack, all manual review. Every result is for a person to review until the policy owner approves the rule set.</>
                  )}
                </HelpTip>
              </span>
            )}
          </div>
          {isPublic && (
            <div className="pad-x">
              <BankFiguresPanel key={`${dealId}:${actingUserId}`} dealId={dealId} actingUserId={actingUserId} isReadOnlyAi={isReadOnlyAi} onSaved={() => setError(null)} />
            </div>
          )}
          {ruleChanges !== null && (
            <div className="pad-x">
              <Alert tone={ruleChanges.length > 0 ? "warn" : "info"} title="Rules changed since previous run">
                {ruleChanges.length === 0 ? (
                  <span>No rule verdicts changed.</span>
                ) : (
                  <ul className="u-mb0">
                    {ruleChanges.map((rc) => (
                      <li key={rc.rule_key}>
                        {plainRuleName(rc.rule_key)}: {plainVerdict(rc.fromVerdict).word} → {plainVerdict(rc.toVerdict).word}
                      </li>
                    ))}
                  </ul>
                )}
              </Alert>
            </div>
          )}
          <DataTable
            label="Policy rules table"
            rows={rows}
            columns={columns}
            rowKey={(r) => r.rule_key}
            searchPlaceholder="Search checks"
            renderDetail={(r) => <CheckDetail r={r} isPublic={isPublic} approvedBy={approvedBy} packName={r.policy_pack_name ?? usedPack?.name ?? "Default"} />}
          />
        </>
      )}
    </Card>
  );
}

/** One bank check, opened under its row: limit and value as tiles, the rule's exact words and what to do. */
function CheckDetail({ r, isPublic, approvedBy, packName }: { r: CheckRow; isPublic: boolean; approvedBy: string | null; packName: string }) {
  const v = plainVerdict(r.verdict);
  const quoteNote = quoteReviewNotice(r);
  const next = checkNextStep(r.verdict, r.reason_code);
  return (
    <DetailPanel title={plainRuleName(r.rule_key)} sub={plainReason(r.reason_code, r.reason)} status={<Badge tone={v.tone}>{v.word}</Badge>}>
      <FactTiles
        items={[
          { icon: "scale", hue: "purple", label: isPublic ? "Limit" : "Bank limit", value: r.threshold ?? (r.source ? "See the rule's exact words" : "Not set yet") },
          { icon: "chart", hue: "teal", label: "Value in this deal", value: r.actual ?? "Not available yet" },
          { icon: "book", hue: "sky", label: isPublic ? "Rule source (clause_ref)" : "Bank policy clause (clause_ref)", value: r.clause_ref ?? "TO_BE_MAPPED" },
          {
            icon: "shield",
            hue: "amber",
            label: "Rule set approved by (approved_by)",
            value: isPublic ? "Not the bank: public regulation" : approvedBy ?? "Not approved yet",
          },
          { icon: "layers", hue: "violet", label: "Rule set", value: packName },
          { icon: "sparkles", hue: "pink", label: "Made by", value: <ProvenancePill kind="policy_result" /> },
        ]}
      />
      <div className="dp-grid">
        <Section title="What to do next">
          <NextList items={[next, ...(quoteNote ? ([["warn", `The quoted rule text: ${quoteNote}.`]] as Array<["warn", string]>) : [])]} />
        </Section>
        {r.source && (
          <Section title="The rule's exact words">
            <blockquote className="x-quote">“{r.source.quote}”</blockquote>
            <p className="muted small u-mt u-mb0">
              {r.source.title}
              {r.source.number ? ` (${r.source.number})` : ""} · {r.source.clause}
              {r.source.in_force_note ? ` · ${r.source.in_force_note}` : ""} ·{" "}
              <a href={r.source.url} target="_blank" rel="noopener noreferrer">
                Open the official document
              </a>
            </p>
          </Section>
        )}
      </div>
    </DetailPanel>
  );
}

// ------------------------------------------------------------------ numbers
function Numbers({ dealId, actingUserId, isReadOnlyAi }: PanelProps) {
  const [priceBasis, setPriceBasis] = useState<Basis>("cap");
  const [rows, setRows] = useState<MetricRow[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function handleBasisKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const idx = BASES.indexOf(priceBasis);
    if (e.key === "ArrowRight") {
      e.preventDefault();
      setPriceBasis(BASES[(idx + 1) % BASES.length]);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      setPriceBasis(BASES[(idx - 1 + BASES.length) % BASES.length]);
    }
  }

  const loadStored = useCallback(async () => {
    const resp = await getDealMetrics(actingUserId, dealId);
    if (resp.httpStatus === 200 && resp.envelope) {
      setRows(toMetricRows((resp.envelope.result.items ?? []) as unknown as Array<Record<string, unknown>>));
      setError(null);
    } else {
      setError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
    setLoaded(true);
  }, [actingUserId, dealId]);

  useEffect(() => {
    let alive = true;
    getDealMetrics(actingUserId, dealId).then((resp) => {
      if (!alive) return;
      if (resp.httpStatus === 200 && resp.envelope) {
        setRows(toMetricRows((resp.envelope.result.items ?? []) as unknown as Array<Record<string, unknown>>));
      } else {
        setError(formatRouteError(resp.httpStatus, resp.errorMessage));
      }
      setLoaded(true);
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId]);

  async function handleRunCalculations() {
    setRunning(true);
    setError(null);
    const resp = await runDealCalculations(actingUserId, dealId, { price_basis: priceBasis });
    if (resp.httpStatus === 200 && resp.envelope) {
      await loadStored();
    } else {
      setError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
    setRunning(false);
  }

  const shown = forBasis(rows, priceBasis);
  const done = shown.filter((r) => r.status === "OK").length;
  const staleFormulas = Array.from(
    new Set(shown.filter((r) => r.status === "STALE" || r.reason === "STALE_INPUT").map((r) => r.formula_id).filter(Boolean)),
  );

  async function handleRecomputeDependents() {
    if (staleFormulas.length === 0) return;
    setRunning(true);
    setError(null);
    const resp = await runDealCalculations(actingUserId, dealId, { price_basis: priceBasis, formulas: staleFormulas });
    if (resp.httpStatus === 200 && resp.envelope) {
      await loadStored();
    } else {
      setError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
    setRunning(false);
  }

  const columns: Column<MetricRow>[] = [
    {
      key: "name",
      label: "Number",
      sortValue: (r) => plainMetricName(r.formula_id),
      render: (r) => (
        <>
          <span className="u-strong">{plainMetricName(r.formula_id)}</span> <span className="muted">{r.formula_id}</span>
        </>
      ),
    },
    {
      key: "value",
      label: "Value",
      num: true,
      sortValue: (r) => r.value ?? "",
      render: (r) =>
        r.value === null ? (
          <span className="muted">Not yet</span>
        ) : (
          <span className="u-num u-strong" title={`Exact value: ${r.value}`}>
            {formatIndianNumber(r.value)} {UNIT_WORDS[r.unit] ?? r.unit}
          </span>
        ),
    },
    {
      key: "status",
      label: "Status",
      sortValue: (r) => r.status,
      render: (r) =>
        r.status === "STALE" || r.reason === "STALE_INPUT" ? (
          <Badge tone="attn">Needs re-review</Badge>
        ) : r.status === "OK" ? (
          <Badge tone="ok">Worked out</Badge>
        ) : (
          <Badge tone="neutral">Waiting for a fact</Badge>
        ),
    },
    {
      key: "why",
      label: "What it needs",
      render: (r) =>
        r.status === "STALE" || r.reason === "STALE_INPUT"
          ? "An accepted input changed; recompute dependents."
          : r.status === "OK"
            ? ""
            : plainBlocked(r.reason),
    },
  ];

  return (
    <Card
      title="Numbers"
      icon="chart"
      hue="sky"
      total={shown.length || undefined}
      extra={
        <div className="u-gap">
          <div className="x-seg" role="group" aria-label="Price basis switch" onKeyDown={handleBasisKeyDown}>
            {BASES.map((basis) => (
              <button key={basis} type="button" aria-pressed={priceBasis === basis} onClick={() => setPriceBasis(basis)}>
                {BASIS_WORDS[basis]}
              </button>
            ))}
          </div>
          {staleFormulas.length > 0 && (
            <button
              type="button"
              className="btn"
              disabled={running || isReadOnlyAi}
              onClick={() => void handleRecomputeDependents()}
            >
              {running ? "Recomputing…" : `Recompute dependents only (${staleFormulas.length})`}
            </button>
          )}
          <button
            type="button"
            className="btn btn-primary"
            disabled={running || isReadOnlyAi}
            onClick={() => void handleRunCalculations()}
          >
            {running ? "Working out…" : "Work out numbers"}
          </button>
        </div>
      }
    >
      {!loaded && <Loading>Loading numbers…</Loading>}
      {error && (
        <div className="pad-x">
          <Alert title="The numbers could not load.">{plainError(error)}</Alert>
        </div>
      )}
      {loaded && !error && shown.length === 0 && (
        <Empty title="No numbers yet" icon="chart">
          <p className="u-mb0">Choose a price, then press Work out numbers. Numbers that need a missing fact say which one.</p>
        </Empty>
      )}
      {shown.length > 0 && (
        <>
          <div className="b-summary" aria-live="polite">
            <StatStrip
              label="Numbers worked out"
              items={[
                { label: "worked out", value: done, tone: "ok", icon: "check" },
                { label: "waiting for a fact", value: shown.length - done, tone: "neutral", icon: "clock" },
              ]}
            />
            <span className="muted small">At the {BASIS_WORDS[priceBasis].toLowerCase()}. Open a row to see its sources.</span>
          </div>
          <DataTable
            label="Live calculated metrics"
            rows={shown}
            columns={columns}
            rowKey={(r) => r.metric_id}
            searchPlaceholder="Search numbers"
            renderDetail={(r) => (
              <DetailPanel
                title={plainMetricName(r.formula_id)}
                sub={`Formula ${r.formula_id}`}
                status={r.status === "OK" ? <Badge tone="ok">Worked out</Badge> : <Badge tone="attn">Waiting for a fact</Badge>}
              >
                <FactTiles
                  items={[
                    { icon: "chart", hue: "teal", label: "Exact value", value: r.value === null ? "Not worked out" : `${r.value} ${UNIT_WORDS[r.unit] ?? r.unit}` },
                    { icon: "layers", hue: "violet", label: "Formula", value: r.formula_id },
                    { icon: "clock", hue: "sky", label: "Period and price", value: r.period || "Not set" },
                    { icon: "sparkles", hue: "pink", label: "Made by", value: <ProvenancePill kind="metric" /> },
                  ]}
                />
                {r.status !== "OK" && (
                  <Section title="What to do next">
                    <NextList items={[["info", r.status === "STALE" || r.reason === "STALE_INPUT" ? "An accepted input changed. Press Recompute dependents only." : plainBlocked(r.reason)]]} />
                  </Section>
                )}
                <Section title="Facts and pages it used">
                  <MetricLineage actingUserId={actingUserId} metricId={r.metric_id} />
                </Section>
              </DetailPanel>
            )}
          />
        </>
      )}
    </Card>
  );
}

// ------------------------------------------------------------------ SYNTHETIC example (fixtures switched on)
function SyntheticNumbers() {
  const [indianGrouping, setIndianGrouping] = useState(true);
  const [drawerItem, setDrawerItem] = useState<EvidenceDrawerItem | null>(null);
  const priceBasis: Basis = "cap";
  return (
    <Card title="Numbers (SYNTHETIC example)" icon="chart" hue="amber">
      <div className="pad-x stack b-pad-y">
        <Alert tone="warn" title="SYNTHETIC example data.">
          These numbers are made up to show the layout. They are not from any offer document.
        </Alert>
        <label className="u-gap" htmlFor="calc-indian-grouping">
          <input id="calc-indian-grouping" type="checkbox" checked={indianGrouping} onChange={(e) => setIndianGrouping(e.target.checked)} />
          <span>Show Indian digit grouping (1,23,456)</span>
        </label>
        <div className="table-wrap">
          <table className="data-table" aria-label="Calculated IPO metrics table">
            <thead>
              <tr>
                <th scope="col">Number</th>
                <th scope="col">Value</th>
                <th scope="col">Inputs</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {SYNTHETIC_METRICS.map((m) => (
                <tr key={m.id}>
                  <td>
                    <span className="u-strong">{m.name}</span> <span className="pill pill-warn">{m.origin}</span>
                    <div className="muted">{m.formulaExpr}</div>
                  </td>
                  <td>
                    {m.status === "OK" ? (
                      <button
                        type="button"
                        className="link-number-btn"
                        aria-label={`Open evidence drawer for ${m.code} ${m.name}`}
                        onClick={() =>
                          setDrawerItem({
                            title: `${m.code}: ${m.name}`,
                            origin: "SYNTHETIC",
                            printedValue: indianGrouping ? `${formatIndianNumber(m.valueCanonical)} ${m.unit}` : `${m.valueCanonical} ${m.unit}`,
                            canonicalValue: m.valueCanonical,
                            unit: m.unit,
                            basis: priceBasis,
                            badge: "CALC",
                            formulaExpr: m.formulaExpr,
                          })
                        }
                      >
                        {indianGrouping ? formatIndianNumber(m.valueCanonical) : m.valueCanonical} {m.unit}
                      </button>
                    ) : (
                      <span className="muted">Not yet</span>
                    )}
                  </td>
                  <td>
                    <div className="button-row">
                      {m.operands.map((op) => (
                        <button
                          key={op.fieldKey}
                          type="button"
                          className="btn btn-sm"
                          aria-label={`Inspect operand ${op.label} from page ${op.pageNumber}`}
                          onClick={() =>
                            setDrawerItem({
                              title: op.label,
                              origin: "SYNTHETIC",
                              printedValue: op.valueCanonical,
                              canonicalValue: op.valueCanonical,
                              unit: "INR",
                              badge: "FACT",
                              pageNumber: op.pageNumber,
                            })
                          }
                        >
                          {op.label} (page {op.pageNumber})
                        </button>
                      ))}
                    </div>
                  </td>
                  <td>
                    {m.status === "OK" ? <Badge tone="ok">Worked out</Badge> : <Badge tone="attn">Can&apos;t work out yet</Badge>}
                    {m.blockedReason && <div className="muted">{m.blockedReason}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <EvidenceDrawer item={drawerItem} onClose={() => setDrawerItem(null)} />
      </div>
    </Card>
  );
}

/** Who made this value: bank checks and numbers are always system calculations, never AI text. */
function ProvenancePill({ kind }: { kind: "metric" | "policy_result" }) {
  const p = blockProvenance(kind);
  return <span className={PROVENANCE_PILL[p]}>{PROVENANCE_LABEL[p]}</span>;
}

const SYNTHETIC_CHECK_ROWS: CheckRow[] = [
  {
    rule_key: "PRICE_BAND_CAP",
    verdict: "PASS",
    clause_ref: "PUB.ICDR.R30_1_A",
    threshold: "<= 120%",
    actual: "105.26%",
    reason: "Within the 120% SEBI ICDR cap.",
    quote_status: "LOCATED",
    quote_needs_person: false,
  },
  {
    rule_key: "PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR",
    verdict: "MANUAL_REVIEW",
    clause_ref: "PUB.SCRR.R19_2_B",
    threshold: "tier",
    actual: "21.25%",
    reason: "Draft for review, not investment advice.",
    quote_status: "NOT_FOUND",
    quote_needs_person: true,
    quote_review_message: "quote needs a person to check",
  },
  {
    rule_key: "ANCHOR_SHARE",
    verdict: "PASS",
    clause_ref: "PUB.ICDR.SCH13_A10_B",
    threshold: "<= 60%",
    actual: "60.00%",
    reason: "Within 60% QIB anchor limit.",
    quote_status: "AMBIGUOUS",
    quote_needs_person: true,
  },
  {
    rule_key: "CME_AGGREGATE",
    verdict: "NOT_YET_TESTABLE",
    clause_ref: "PUB.RBI.CRM.P98A_1",
    reason_code: "BANK_FIGURE_REQUIRED",
    reason: "Needs the bank's own Tier 1 capital.",
  },
];

function SyntheticChecks() {
  const columns: Column<CheckRow>[] = [
    {
      key: "check",
      label: "Check",
      sortValue: (r) => plainRuleName(r.rule_key),
      render: (r) => {
        const qn = quoteReviewNotice(r);
        return (
          <span className="x-row-t">
            <span className="u-strong">{plainRuleName(r.rule_key)}</span>
            {qn && (
              <span>
                <Badge tone="attn">{qn}</Badge>
              </span>
            )}
          </span>
        );
      },
    },
    {
      key: "result",
      label: "Result",
      sortValue: (r) => plainVerdict(r.verdict).word,
      render: (r) => {
        const v = plainVerdict(r.verdict);
        return <Badge tone={v.tone}>{v.word}</Badge>;
      },
    },
    { key: "why", label: "Why", render: (r) => plainReason(r.reason_code, r.reason) },
  ];

  return (
    <Card title="SYNTHETIC bank checks" icon="checks" hue="teal" total={SYNTHETIC_CHECK_ROWS.length}>
      <div className="pad-x">
        <div className="synthetic-banner" role="note">
          <b>SYNTHETIC example.</b> Made-up policy check rows showing quote verification status. {packApprovalNotice("PUBLIC_REFERENCE", null)}. Draft for review, not investment advice.
        </div>
      </div>
      <DataTable label="SYNTHETIC policy rules table" rows={SYNTHETIC_CHECK_ROWS} columns={columns} rowKey={(r) => r.rule_key} searchPlaceholder="Search checks" pageSize={10} />
    </Card>
  );
}
