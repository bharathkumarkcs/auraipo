"use client";

/** Deals: every IPO under review, in one table. Click a deal to see it inline, make it the current deal,
 *  change its settings, or check that its history is intact. New deals are created by NewDealForm (createDeal). */
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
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
import { useDealProgress, type DealProgress } from "./deals/useDealProgress";
import { Icon, type IconName } from "./icons";
import { DataTable, type Column } from "./table";
import Link from "next/link";
import { DetailPanel, FactTiles, Journey, NextList, PanelCol, PanelCols, Section, type JourneyStep, type NextTone } from "./ui";
import { Alert, Badge, Card, Empty, Loading, PageHead, plainError } from "./x";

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
    <form className="x-form" onSubmit={save} aria-label="Change deal settings">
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
          <Icon name="check" size={14} />
          {busy ? "Saving…" : "Save changes"}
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
    <div className="u-gap">
      <button type="button" className="btn btn-sm btn-ghost" onClick={check} disabled={auditLoading} title="Confirms no one has changed this deal's history behind the scenes">
        <Icon name="shield" size={14} />
        {auditLoading ? "Checking…" : "Verify history"}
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

const niceDate = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "Not recorded";

interface DealDetailProps {
  d: DealRecord;
  isCurrent: boolean;
  creator: string;
  onUse: () => void;
  onSaved: (d: DealRecord) => void;
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function dealSteps(d: DealRecord, p: DealProgress | null): JourneyStep[] {
  const reviewed = p ? p.facts - p.factsToReview : 0;
  return [
    { label: "Deal created", done: true, hint: niceDate(d.created_at) },
    { label: "Offer document uploaded", done: Boolean(p && p.documents > 0), hint: p && p.documents > 0 ? plural(p.documents, "document") : undefined },
    { label: "Facts checked", done: Boolean(p && p.facts > 0 && p.factsToReview === 0), hint: p && p.facts > 0 ? `${reviewed} of ${p.facts} checked` : undefined },
    { label: "Disagreements settled", done: Boolean(p && p.facts > 0 && p.openConflicts === 0), hint: p && p.openConflicts > 0 ? `${p.openConflicts} to settle` : undefined },
    { label: "Bank rules checked", done: Boolean(p?.checksRun) },
  ];
}

/** The next thing to do, in plain words, and the page that does it. */
function nextSteps(isCurrent: boolean, p: DealProgress | null): { items: Array<[NextTone, ReactNode]>; action: { href: string; label: string; icon: IconName } } {
  if (!p) return { items: [["info", "Reading this deal's progress…"]], action: { href: "/deal-room/", label: "Upload document", icon: "upload" } };
  const items: Array<[NextTone, ReactNode]> = [];
  if (!isCurrent) items.push(["info", "Press Work on this deal so every page shows it."]);
  if (p.documents === 0) {
    items.push(["warn", "Upload the offer document (RHP). Aura reads it and lists every fact with the page it came from."]);
    return { items, action: { href: "/deal-room/", label: "Upload document", icon: "upload" } };
  }
  if (p.factsToReview > 0) items.push(["warn", `${plural(p.factsToReview, "fact")} still need your check.`]);
  if (p.openConflicts > 0) items.push(["bad", `${plural(p.openConflicts, "fact")} disagree. Choose the right value and say why.`]);
  if (!p.checksRun) items.push(["info", "Run the bank's rules on the checked numbers."]);
  if (items.length === 0 || (items.length === 1 && !isCurrent)) items.push(["ok", "Everything is checked. The draft files are ready to download."]);
  const action =
    p.factsToReview > 0
      ? { href: "/evidence-map/", label: "Review facts", icon: "list" as IconName }
      : p.openConflicts > 0
        ? { href: "/conflict-court/", label: "Settle disagreements", icon: "split" as IconName }
        : !p.checksRun
          ? { href: "/calculations/", label: "Run the checks", icon: "checks" as IconName }
          : { href: "/outputs/", label: "Download drafts", icon: "download" as IconName };
  return { items, action };
}

/** One deal, opened under its row: progress, key facts and what to do next, then the actions. */
function DealDetail({ d, isCurrent, creator, onUse, onSaved }: DealDetailProps) {
  const { actingUserId } = useRole();
  const { progress, error } = useDealProgress(actingUserId, d.deal_id);
  const [editing, setEditing] = useState(false);
  const next = nextSteps(isCurrent, progress);
  return (
    <DetailPanel
      actions={
        <>
          <HistoryCheck dealId={d.deal_id} />
          <button type="button" className="btn btn-sm btn-ghost" aria-expanded={editing} onClick={() => setEditing((e) => !e)}>
            <Icon name="edit" size={14} />
            {editing ? "Close settings" : "Change settings"}
          </button>
          <span className="grow" />
          <span className="muted small" title="Deal id">
            Id <code>{d.deal_id.slice(0, 8)}</code>
          </span>
          {isCurrent ? (
            <Link href={next.action.href} className="btn btn-primary btn-sm">
              <Icon name={next.action.icon} size={14} />
              {next.action.label}
              <Icon name="arrowRight" size={14} />
            </Link>
          ) : (
            <button type="button" className="btn btn-primary btn-sm" onClick={onUse}>
              Work on this deal
              <Icon name="arrowRight" size={14} />
            </button>
          )}
        </>
      }
    >
      <PanelCols>
        <PanelCol title="Progress">
          <Journey steps={dealSteps(d, progress)} />
        </PanelCol>
        <PanelCol title="Key facts">
          <FactTiles
            items={[
              { icon: "bank", hue: "purple", label: "Company", value: d.issuer },
              { icon: "layers", hue: "violet", label: "Template", value: `${boardWord(d.board)} IPO` },
              { icon: "clock", hue: "sky", label: "Status", value: stateWord(d.state) },
              { icon: "shield", hue: "teal", label: "Bank rule set", value: d.policy_pack_id || "Default for the template" },
              { icon: "user", hue: "amber", label: "Created by", value: creator },
              { icon: "history", hue: "pink", label: "Created on", value: niceDate(d.created_at) },
            ]}
          />
        </PanelCol>
        <PanelCol title="What to do next">
          {error ? <NextList items={[["bad", "Could not read this deal's progress. Reload the page to try again."]]} /> : <NextList items={next.items} />}
        </PanelCol>
      </PanelCols>
      {editing && (
        <Section title="Settings">
          <DealSettings deal={d} onSaved={onSaved} />
        </Section>
      )}
    </DetailPanel>
  );
}

export function DealListView() {
  const { actingUserId, setApiMeta, users } = useRole();
  const nameOf = (id?: string | null) => (id ? users.find((u) => u.id === id)?.name ?? id : "Not recorded");
  const { deal: current, setDeal } = useDeal();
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
    { key: "created", label: "Created", sortValue: (d) => d.created_at ?? "", render: (d) => niceDate(d.created_at) },
  ];

  return (
    <div>
      <PageHead
        title="Deals"
        sub="Every IPO you are reviewing. Click a row to see its details."
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setShowNew(!showNew)}>
            <Icon name="plus" size={16} />
            New deal
          </button>
        }
      />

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
              <DealDetail
                d={d}
                isCurrent={current?.id === d.deal_id}
                creator={nameOf(d.created_by)}
                onUse={() => setDeal({ id: d.deal_id, name: d.name })}
                onSaved={(u) => setDeals((prev) => prev.map((x) => (x.deal_id === u.deal_id ? u : x)))}
              />
            )}
          />
        )}
      </Card>
    </div>
  );
}
