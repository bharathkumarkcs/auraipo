"use client";

/** Deals: every IPO under review, in one table. Click a deal to see it inline, make it the current deal,
 *  change its settings, or check that its history is intact. New deals are created by NewDealForm (createDeal). */
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  fetchApi,
  formatRouteError,
  listDeals,
  listPolicyPacks,
  updateDeal,
  type AuditVerifyResult,
  type DealRecord,
  type PolicyPackItem,
} from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { titleCase } from "../lib/plain-words";
import { useRole } from "../lib/role-context";
import { NewDealForm } from "./deals/NewDealForm";
import { Icon } from "./icons";
import { DataTable, type Column } from "./table";
import { Alert, Badge, Card, Empty, Facts, Loading, NextStep, PageHead, plainError } from "./x";

const BOARD_WORDS: Record<string, string> = { MAINBOARD: "Main board", SME: "SME" };
const STATE_WORDS: Record<string, string> = { CREATED: "New", IN_REVIEW: "In review", APPROVED: "Approved" };

const boardWord = (b: string) => BOARD_WORDS[b] ?? titleCase(b);
const stateWord = (s: string) => STATE_WORDS[s] ?? titleCase(s);

function DealSettings({ deal, onSaved }: { deal: DealRecord; onSaved: (d: DealRecord) => void }) {
  const { actingUserId, actingUser, setApiMeta } = useRole();
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";
  const [board, setBoard] = useState<"MAINBOARD" | "SME">(deal.board === "SME" ? "SME" : "MAINBOARD");
  const [packId, setPackId] = useState(deal.policy_pack_id ?? "");
  const [templateId, setTemplateId] = useState(deal.template_id ?? "");
  const [packs, setPacks] = useState<PolicyPackItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    listPolicyPacks(actingUserId).then((resp) => {
      if (resp.httpStatus === 200 && resp.envelope) setPacks(resp.envelope.result.items ?? []);
    });
  }, [actingUserId]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    const resp = await updateDeal(actingUserId, deal.deal_id, {
      board,
      policy_pack_id: packId.trim() || null,
      template_id: templateId.trim() || null,
    });
    if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
    setBusy(false);
    if (resp.httpStatus === 200 && resp.envelope) {
      onSaved(resp.envelope.result);
      setMessage({ ok: true, text: "Saved." });
    } else {
      setMessage({ ok: false, text: plainError(formatRouteError(resp.httpStatus, resp.errorMessage)) });
    }
  }

  return (
    <form className="x-form u-mt" onSubmit={save} aria-label="Change deal settings">
      <div className="x-field">
        <label htmlFor={`board-${deal.deal_id}`}>Template</label>
        <select id={`board-${deal.deal_id}`} value={board} onChange={(e) => setBoard(e.target.value as "MAINBOARD" | "SME")} aria-label="Updated deal board">
          <option value="MAINBOARD">Main board IPO</option>
          <option value="SME">SME IPO</option>
        </select>
      </div>
      <div className="x-field">
        <label htmlFor={`pack-${deal.deal_id}`}>Bank rule set</label>
        <select id={`pack-${deal.deal_id}`} value={packId} onChange={(e) => setPackId(e.target.value)} aria-label="Policy pack ID">
          <option value="">Default for this template</option>
          {packs.map((p) => (
            <option key={p.pack_id} value={p.pack_id}>
              {p.name} ({p.version})
            </option>
          ))}
        </select>
      </div>
      <div className="x-field">
        <label htmlFor={`tpl-${deal.deal_id}`}>Note template id (optional)</label>
        <input id={`tpl-${deal.deal_id}`} type="text" value={templateId} onChange={(e) => setTemplateId(e.target.value)} aria-label="Template ID" />
      </div>
      <div className="x-form-actions">
        <button type="submit" className="btn" disabled={busy || isReadOnlyAi}>
          {busy ? "Saving…" : "Save settings"}
        </button>
        {message && <Badge tone={message.ok ? "ok" : "crit"}>{message.text}</Badge>}
      </div>
    </form>
  );
}

function HistoryCheck({ dealId }: { dealId: string }) {
  const { actingUserId } = useRole();
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [verifyResult, setVerifyResult] = useState<AuditVerifyResult | null>(null);

  async function check() {
    setAuditLoading(true);
    setAuditError(null);
    const resp = await fetchApi<AuditVerifyResult>(`/api/v1/deals/${encodeURIComponent(dealId)}/audit/verify`, { actingUser: actingUserId });
    setAuditLoading(false);
    if (resp.httpStatus === 200 && resp.envelope) setVerifyResult(resp.envelope.result);
    else setAuditError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
  }

  return (
    <div className="u-gap u-mt">
      <button type="button" className="btn btn-sm" onClick={check} disabled={auditLoading}>
        <Icon name="shield" size={14} />
        {auditLoading ? "Checking…" : "Check history is intact"}
      </button>
      {auditError && (
        <span className="text-error" role="alert">
          {auditError}
        </span>
      )}
      {!auditLoading && !auditError && !verifyResult && <span className="muted sr-only">No deal audit chain queried yet</span>}
      {verifyResult && (
        <Badge tone={verifyResult.valid ? "ok" : "crit"}>
          {verifyResult.valid ? `History intact (${verifyResult.count} events)` : `History broken at event ${(verifyResult as AuditVerifyResult & { first_broken_seq?: number }).first_broken_seq ?? verifyResult.broken_seq}`}
        </Badge>
      )}
    </div>
  );
}

export function DealListView() {
  const { actingUserId, setApiMeta, fixturesAllowed, syntheticEnabled } = useRole();
  const { deal: current, setDeal } = useDeal();
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const [deals, setDeals] = useState<DealRecord[]>([]);
  const [dealsLoading, setDealsLoading] = useState(true);
  const [dealsError, setDealsError] = useState<string | null>(null);
  const [showNew, setShowNew] = useState(false);

  const load = useCallback(async () => {
    setDealsLoading(true);
    const resp = await listDeals(actingUserId);
    if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
    if (resp.httpStatus === 200 && resp.envelope) {
      setDeals(resp.envelope.result.items ?? []);
      setDealsError(null);
    } else {
      setDeals([]);
      setDealsError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
    }
    setDealsLoading(false);
  }, [actingUserId, setApiMeta]);

  useEffect(() => {
    let alive = true;
    listDeals(actingUserId).then((resp) => {
      if (!alive) return;
      if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
      if (resp.httpStatus === 200 && resp.envelope) {
        setDeals(resp.envelope.result.items ?? []);
        setDealsError(null);
      } else {
        setDealsError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
      }
      setDealsLoading(false);
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, setApiMeta]);

  const columns: Column<DealRecord>[] = [
    {
      key: "name",
      label: "Deal",
      sortValue: (d) => d.name,
      render: (d) => (
        <span className="u-gap">
          <span className="u-strong">{d.name}</span>
          {current?.id === d.deal_id && <Badge tone="brand">Current</Badge>}
        </span>
      ),
    },
    { key: "issuer", label: "Company", sortValue: (d) => d.issuer, render: (d) => d.issuer },
    { key: "board", label: "Template", sortValue: (d) => boardWord(d.board), render: (d) => boardWord(d.board) },
    { key: "state", label: "Status", sortValue: (d) => stateWord(d.state), render: (d) => <Badge tone="info">{stateWord(d.state)}</Badge> },
    { key: "created", label: "Created", sortValue: (d) => d.created_at ?? "", render: (d) => (d.created_at ? d.created_at.slice(0, 10) : "Not available") },
  ];

  return (
    <div>
      <PageHead
        title="Deals"
        sub="Every IPO you are reviewing. Click a deal to open it, then work on it."
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setShowNew(!showNew)}>
            <Icon name="plus" size={16} />
            New deal
          </button>
        }
      />
      {current ? (
        <NextStep href="/deal-room/" label="Upload document">
          You are working on <b>{current.name}</b>. Upload its offer document next.
        </NextStep>
      ) : (
        <NextStep>Pick a deal below and press “Work on this deal”, or start a new one.</NextStep>
      )}

      {showNew && (
        <Card title="Start a new deal" icon="plus" hue="orange" pad>
          <NewDealForm
            onCancel={() => setShowNew(false)}
            onCreated={(d) => {
              setDeals((prev) => [d, ...prev.filter((x) => x.deal_id !== d.deal_id)]);
              setShowNew(false);
            }}
          />
        </Card>
      )}

      {useSynthetic && (
        <div className="synthetic-banner u-mt" aria-label="Synthetic deal card preview">
          <Badge tone="attn">SYNTHETIC</Badge> Example layout only. These are not real deal figures.
        </div>
      )}

      <Card title="All deals" icon="folder" hue="purple" total={deals.length} extra={<button type="button" className="btn btn-sm btn-ghost" onClick={load} aria-label="Refresh deals from backend API"><Icon name="refresh" size={14} />Refresh</button>}>
        {dealsLoading && <Loading>Loading deals…</Loading>}
        {!dealsLoading && dealsError && (
          <div className="x-card-b pad" role="alert">
            <Alert title="Could not load deals">{dealsError}</Alert>
          </div>
        )}
        {!dealsLoading && !dealsError && deals.length === 0 && (
          <Empty title="No deals yet" icon="folder" action={<button type="button" className="btn btn-primary" onClick={() => setShowNew(true)}>Start a new deal</button>}>
            Start a deal for the IPO you want to review. Try the sample deal to see how it works.
          </Empty>
        )}
        {!dealsLoading && deals.length > 0 && (
          <DataTable
            rows={deals}
            columns={columns}
            rowKey={(d) => d.deal_id}
            label="Live deals table"
            searchPlaceholder="Search deals"
            initialSort={{ key: "created", dir: "desc" }}
            renderDetail={(d) => (
              <div className="x-detail">
                <div className="x-detail-h">
                  <b>{d.name}</b>
                  <span className="grow" />
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => setDeal({ id: d.deal_id, name: d.name })} disabled={current?.id === d.deal_id}>
                    {current?.id === d.deal_id ? "This is your current deal" : "Work on this deal"}
                  </button>
                </div>
                <div className="x-detail-b">
                  <Facts
                    items={[
                      ["Company", d.issuer],
                      ["Template", boardWord(d.board)],
                      ["Status", stateWord(d.state)],
                      ["Created by", d.created_by ?? "Not available"],
                      ["Bank rule set", d.policy_pack_id || "Default"],
                      ["Deal id", <code key="id">{d.deal_id}</code>],
                    ]}
                  />
                  <DealSettings deal={d} onSaved={(u) => setDeals((prev) => prev.map((x) => (x.deal_id === u.deal_id ? u : x)))} />
                  <HistoryCheck dealId={d.deal_id} />
                </div>
              </div>
            )}
          />
        )}
      </Card>
    </div>
  );
}
