"use client";

/** "Things to fix": everything missing, unreadable, disagreeing, blocked or failing a bank check, in one list.
 *  A person closes each item with a written reason; the AI account can only read. */
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  buildDealOutput,
  downloadOutputAsset,
  formatRouteError,
  listDealExceptions,
  resolveDealException,
  type ExceptionListItem,
} from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { plainExceptionKind, plainFieldName, severityTone, titleCase } from "../lib/plain-words";
import { useRole } from "../lib/role-context";
import { SYNTHETIC_EXCEPTIONS } from "../lib/synthetic-fixtures";
import { NoDeal, ReadOnlyNote } from "./checks/parts";
import { downloadDraftAsset, saveBlob, shortDate } from "./checks/words";
import { Icon } from "./icons";
import { DetailPanel, FactTiles, NextList, Section, StatStrip } from "./ui";
import { Alert, Badge, Card, Empty, Loading, PageHead, plainError } from "./x";
import { DataTable, type Column } from "./table";

const CATEGORIES = ["MISSING_DOC", "OCR_UNREADABLE", "CONFLICT_OPEN", "CALC_BLOCKED", "POLICY_FAIL", "STALE_INPUT"];
const SEVERITIES = ["HIGH", "MEDIUM", "LOW"];
const RESOLUTIONS = ["Fixed during review", "Accepted as it is", "Not relevant to this deal"];

/** What each kind of item means, in one plain line. */
const MEANING: Record<string, string> = {
  MISSING_DOC: "A document or a fact the note needs is not there yet.",
  OCR_UNREADABLE: "A page could not be read, so its facts may be missing.",
  CONFLICT_OPEN: "Two pages give different values for the same fact.",
  CALC_BLOCKED: "A number cannot be worked out because a fact it needs is missing.",
  POLICY_FAIL: "A bank check failed or needs a person to decide.",
  STALE_INPUT: "A fact changed after the numbers were worked out.",
};

/** Where a person fixes each kind of item. */
const FIX_PAGE: Record<string, { href: string; label: string }> = {
  MISSING_DOC: { href: "/deal-room/", label: "Upload document" },
  OCR_UNREADABLE: { href: "/evidence-map/", label: "Review facts" },
  CONFLICT_OPEN: { href: "/conflict-court/", label: "Facts that disagree" },
  CALC_BLOCKED: { href: "/calculations/", label: "Numbers and checks" },
  POLICY_FAIL: { href: "/calculations/", label: "Numbers and checks" },
  STALE_INPUT: { href: "/evidence-map/", label: "Review facts" },
};

interface Row {
  id: string;
  category: string;
  severity: string;
  status: string;
  where: string;
  opened: string;
  owner: string;
  synthetic: boolean;
}

/** "Fact: Price band upper" rather than a database id. */
function whereText(refType?: string | null, refId?: string | null): string {
  if (!refType) return "Whole deal";
  const kind = refType.toUpperCase();
  if (refId && (kind.includes("FIELD") || refId.includes("."))) return plainFieldName(refId);
  if (refId && kind.includes("RULE")) return titleCase(refId.replace(/^IPO\./i, "").replace(/[._]+/g, " "));
  return titleCase(refType.replace(/_/g, " "));
}

function fromLive(e: ExceptionListItem): Row {
  return {
    id: e.id,
    category: e.category,
    severity: e.severity,
    status: e.status,
    where: whereText(e.ref_type, e.ref_id),
    opened: e.opened_at,
    owner: e.owner ?? "Not assigned",
    synthetic: false,
  };
}

const SYNTHETIC_ROWS: Row[] = SYNTHETIC_EXCEPTIONS.map((e) => ({
  id: e.id,
  category: e.category,
  severity: e.severity,
  status: e.status,
  where: e.item,
  opened: e.ageLabel,
  owner: e.owner,
  synthetic: true,
}));

function statusBadge(status: string) {
  return status.toUpperCase() === "OPEN" ? <Badge tone="attn">Open</Badge> : <Badge tone="ok">Fixed</Badge>;
}

type LiveState = { dealId: string; items: ExceptionListItem[]; error: string | null };

export function ExceptionsView() {
  const { actingUserId, actingUser, setApiMeta, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const { deal } = useDeal();
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";

  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("OPEN");
  const [live, setLive] = useState<LiveState | null>(null);
  const [exportMsg, setExportMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [exportBusy, setExportBusy] = useState(false);
  const dealId = deal?.id ?? "";

  const fetchList = useCallback(
    async (id: string): Promise<LiveState> => {
      const resp = await listDealExceptions(actingUserId, id, { limit: 200, sort: "-opened_at" });
      if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
      return {
        dealId: id,
        items: resp.httpStatus === 200 && resp.envelope ? resp.envelope.result.items ?? [] : [],
        error: resp.httpStatus === 200 ? null : formatRouteError(resp.httpStatus, resp.errorMessage),
      };
    },
    [actingUserId, setApiMeta],
  );

  useEffect(() => {
    let alive = true;
    if (!dealId) return;
    fetchList(dealId).then((next) => {
      if (alive) setLive(next);
    });
    return () => {
      alive = false;
    };
  }, [dealId, fetchList]);

  const reload = async () => {
    if (dealId) setLive(await fetchList(dealId));
  };

  const current = live && live.dealId === dealId ? live : null;
  const allRows = useMemo(() => (useSynthetic ? SYNTHETIC_ROWS : (current?.items ?? []).map(fromLive)), [useSynthetic, current]);
  const rows = allRows.filter(
    (r) =>
      (categoryFilter === "ALL" || r.category === categoryFilter) &&
      (severityFilter === "ALL" || r.severity.toUpperCase() === severityFilter) &&
      (statusFilter === "ALL" || r.status.toUpperCase() === statusFilter),
  );
  const openCount = allRows.filter((r) => r.status.toUpperCase() === "OPEN").length;

  async function handleDownloadReport() {
    setExportBusy(true);
    setExportMsg(null);
    const built = await buildDealOutput(actingUserId, dealId, "exceptions");
    const build = built.envelope?.result.builds?.exceptions;
    const outputId = built.envelope?.result.output_id ?? build?.output_id;
    if (built.httpStatus !== 200 || !outputId) {
      setExportMsg({ ok: false, text: plainError(formatRouteError(built.httpStatus, built.errorMessage)) });
      setExportBusy(false);
      return;
    }
    // The final copy only when every readiness gate is closed; otherwise the draft copy.
    const dl = built.envelope?.result.can_export_final
      ? await downloadOutputAsset(actingUserId, outputId, true)
      : await downloadDraftAsset(actingUserId, outputId);
    if (dl.blob) {
      saveBlob(dl.blob, `${deal?.name ?? "deal"}_things_to_fix_v${build?.version ?? 1}`);
      setExportMsg({ ok: true, text: "Exception report downloaded (draft for review)." });
    } else {
      setExportMsg({ ok: false, text: plainError(formatRouteError(dl.httpStatus, dl.errorMessage)) });
    }
    setExportBusy(false);
  }

  const columns: Column<Row>[] = [
    {
      key: "what",
      label: "What",
      sortValue: (r) => plainExceptionKind(r.category),
      render: (r) => (
        <span className="u-gap">
          <span className="u-strong">{plainExceptionKind(r.category)}</span>
          {r.synthetic && <span className="pill pill-warn">Example</span>}
        </span>
      ),
    },
    {
      key: "severity",
      label: "How serious",
      sortValue: (r) => SEVERITIES.indexOf(r.severity.toUpperCase()),
      render: (r) => <Badge tone={severityTone(r.severity)}>{titleCase(r.severity)}</Badge>,
    },
    { key: "status", label: "Status", sortValue: (r) => r.status, render: (r) => statusBadge(r.status) },
    { key: "where", label: "About", sortValue: (r) => r.where, render: (r) => r.where },
    { key: "opened", label: "Opened", sortValue: (r) => r.opened, render: (r) => (r.synthetic ? r.opened : shortDate(r.opened)) },
  ];

  const filters = (
    <div className="b-filters">
      <select aria-label="Filter exceptions by category" value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
        <option value="ALL">Every kind</option>
        {CATEGORIES.map((c) => (
          <option key={c} value={c}>
            {plainExceptionKind(c)}
          </option>
        ))}
      </select>
      <select aria-label="Filter exceptions by severity" value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
        <option value="ALL">Any severity</option>
        {SEVERITIES.map((s) => (
          <option key={s} value={s}>
            {titleCase(s)}
          </option>
        ))}
      </select>
      <select aria-label="Filter exceptions by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
        <option value="OPEN">Open only</option>
        <option value="RESOLVED">Fixed only</option>
        <option value="ALL">Open and fixed</option>
      </select>
    </div>
  );

  return (
    <div>
      <PageHead
        title="Things to fix"
        sub="Everything that is missing, can't be read, disagrees, can't be worked out or fails a bank check."
        actions={
          <>
            {fixturesAllowed && (
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                aria-pressed={useSynthetic}
                aria-label="Toggle synthetic exceptions"
                onClick={() => setSyntheticEnabled(!useSynthetic)}
              >
                {useSynthetic ? "Back to live data" : "Try example data"}
              </button>
            )}
            {deal && !useSynthetic && (
              <button type="button" className="btn btn-sm" disabled={exportBusy} onClick={() => void handleDownloadReport()}>
                <Icon name="download" size={15} />
                {exportBusy ? "Preparing…" : "Download exception report"}
              </button>
            )}
          </>
        }
      />
      <ReadOnlyNote isReadOnlyAi={isReadOnlyAi} />
      {exportMsg && <Alert tone={exportMsg.ok ? "ok" : "crit"}>{exportMsg.text}</Alert>}
      {!deal && !useSynthetic ? (
        <NoDeal what="see what still needs fixing" />
      ) : (
        <Card
          title="Things to fix"
          icon="alert"
          hue="amber"
          total={openCount}
          extra={
            !useSynthetic && (
              <button type="button" className="btn btn-sm" onClick={() => void reload()}>
                <Icon name="refresh" size={14} />
                Refresh
              </button>
            )
          }
        >
          {useSynthetic && (
            <div className="pad-x b-pad-y">
              <Alert tone="warn" title="Example data.">
                These items are made up to show all six kinds. They are not from any offer document.
              </Alert>
            </div>
          )}
          {allRows.length > 0 && (
            <div className="b-summary">
              <StatStrip
                label="Open items by how serious"
                items={SEVERITIES.map((sv) => ({
                  label: `${titleCase(sv).toLowerCase()}`,
                  value: allRows.filter((r) => r.status.toUpperCase() === "OPEN" && r.severity.toUpperCase() === sv).length,
                  tone: sv === "HIGH" ? "crit" : sv === "MEDIUM" ? "attn" : "info",
                  icon: "alert",
                }))}
              />
            </div>
          )}
          {!useSynthetic && !current && <Loading>Loading things to fix…</Loading>}
          {!useSynthetic && current?.error && (
            <div className="pad-x">
              <Alert title="The list could not load.">{plainError(current.error)}</Alert>
            </div>
          )}
          {(useSynthetic || (current && !current.error)) &&
            (allRows.length === 0 ? (
              <Empty title="Nothing to fix" icon="check">
                <p className="u-mb0">No items for this deal yet. New items appear here after you upload, review facts or run the checks.</p>
              </Empty>
            ) : (
              <DataTable
                label="Exceptions table"
                rows={rows}
                columns={columns}
                rowKey={(r) => r.id}
                searchPlaceholder="Search things to fix"
                toolbarExtra={filters}
                emptyText="No items match these filters."
                renderDetail={(r, close) => (
                  <ExceptionDetail
                    row={r}
                    isReadOnlyAi={isReadOnlyAi}
                    actingUserId={actingUserId}
                    onResolved={() => {
                      close();
                      void reload();
                    }}
                  />
                )}
              />
            ))}
        </Card>
      )}
    </div>
  );
}

interface DetailProps {
  row: Row;
  isReadOnlyAi: boolean;
  actingUserId: string;
  onResolved: () => void;
}

function ExceptionDetail({ row, isReadOnlyAi, actingUserId, onResolved }: DetailProps) {
  const [resolution, setResolution] = useState(RESOLUTIONS[0]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fix = FIX_PAGE[row.category];
  const reasonOk = reason.trim().length >= 10;
  const canResolve = row.status.toUpperCase() === "OPEN" && !row.synthetic;

  async function handleResolve(e: FormEvent) {
    e.preventDefault();
    if (!reasonOk) {
      setError("Please write a reason of at least 10 characters.");
      return;
    }
    setBusy(true);
    setError(null);
    const resp = await resolveDealException(actingUserId, row.id, { resolution, reason: reason.trim() });
    setBusy(false);
    if (resp.httpStatus === 200) onResolved();
    else setError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
  }

  return (
    <DetailPanel
      title={plainExceptionKind(row.category)}
      sub={row.where}
      status={statusBadge(row.status)}
      actions={
        fix && (
          <Link href={fix.href} className="btn btn-sm">
            Fix it on {fix.label}
            <Icon name="arrowRight" size={14} />
          </Link>
        )
      }
    >
      <div className="dp-grid">
        <Section title="Key facts">
          <FactTiles
            items={[
              { icon: "alert", hue: "amber", label: "How serious", value: titleCase(row.severity) },
              { icon: "list", hue: "violet", label: "About", value: row.where },
              { icon: "user", hue: "sky", label: "Owner", value: row.owner },
              { icon: "clock", hue: "teal", label: "Opened", value: row.synthetic ? row.opened : shortDate(row.opened) },
            ]}
          />
        </Section>
        <Section title="What it means">
          <NextList
            items={[
              ["info", MEANING[row.category] ?? "Something needs a person to look at it."],
              ...(fix ? ([["warn", `Fix it on ${fix.label}, or close it below with a reason.`]] as Array<["warn", string]>) : []),
            ]}
          />
        </Section>
      </div>
      {canResolve && (
        <Section title="Close this item">
          <form className="act-box" onSubmit={handleResolve} aria-label="Resolve exception">
            <div className="row">
              <div className="x-field">
                <label htmlFor={`why-${row.id}`}>Reason</label>
                <input
                  id={`why-${row.id}`}
                  type="text"
                  value={reason}
                  aria-required="true"
                  aria-invalid={reason.length > 0 && !reasonOk}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g. The missing page was found in the addendum."
                />
                <small aria-live="polite" className={`act-hint ${reasonOk ? "ok" : ""}`}>
                  {reasonOk ? "Reason is long enough." : `${reason.trim().length} of 10 characters`}
                </small>
              </div>
              <div className="x-field">
                <label htmlFor={`res-${row.id}`}>How was it closed?</label>
                <select id={`res-${row.id}`} value={resolution} onChange={(e) => setResolution(e.target.value)}>
                  {RESOLUTIONS.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </div>
            </div>
            {error && <Alert>{error}</Alert>}
            <div className="act-row">
              <button type="submit" className="btn btn-primary btn-sm" disabled={busy || isReadOnlyAi || !reasonOk}>
                <Icon name="check" size={14} />
                {busy ? "Closing…" : "Close this item"}
              </button>
              {isReadOnlyAi && <span className="muted">The AI account can only read.</span>}
            </div>
          </form>
        </Section>
      )}
    </DetailPanel>
  );
}
