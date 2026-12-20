"use client";

/** History and audit for the current deal: every action in order (a tamper-proof chain), the saved versions,
 *  a compare between two versions, a look back at any past moment, and the sign-off steps. */
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  diffDealVersions,
  fetchApi,
  formatRouteError,
  listDealVersions,
  replayDealAsOf,
  transitionDeal,
  type AuditEventItem,
  type AuditVerifyResult,
  type DealDiffResult,
  type DealReplayResult,
  type DealVersionItem,
} from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { useRole } from "../lib/role-context";
import { Icon } from "./icons";
import { DataTable, type Column } from "./table";
import { DetailPanel, FactTiles } from "./ui";
import { Alert, Badge, Card, Empty, Facts, Loading, PageHead, Tabs, Tiles, plainError } from "./x";

type TransitionAction = "submit_maker" | "sign_checker" | "approve" | "reject";

const ACTION_WORDS: Record<TransitionAction, string> = {
  submit_maker: "Send for checking (maker)",
  sign_checker: "Sign as checked (checker)",
  approve: "Approve (approver)",
  reject: "Send back with a note",
};

const when = (iso: string): string => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
};

const actionWords = (action: string): string => action.replace(/[._]+/g, " ").replace(/^\w/, (c) => c.toUpperCase());

/** Readable names for the seeded people; anyone else shows by id. */
const PEOPLE: Record<string, string> = {
  "u-maker": "DCM Analyst (Maker)",
  "u-checker": "Head of DCM (Checker)",
  "u-approver": "IC Approver",
  "u-reviewer": "Risk & Compliance Reviewer",
  "u-policy": "Policy Owner",
  "u-admin": "Platform Admin",
  "u-auditor": "Concurrent Auditor",
  "u-dual": "Senior DCM (Maker/Checker)",
  "u-ai": "AI System Actor",
};
const person = (id: string): string => PEOPLE[id] ?? id;

const EVENT_COLUMNS: Column<AuditEventItem>[] = [
  { key: "seq", label: "No.", render: (e) => e.seq, sortValue: (e) => e.seq, num: true },
  { key: "when", label: "When", render: (e) => when(e.created_at), sortValue: (e) => e.created_at },
  { key: "who", label: "Who", render: (e) => person(e.actor_id), sortValue: (e) => person(e.actor_id) },
  { key: "action", label: "What happened", render: (e) => actionWords(e.action), sortValue: (e) => e.action },
  { key: "reason", label: "Reason", render: (e) => e.reason || <span className="muted">None given</span>, sortValue: (e) => e.reason || "" },
];

const VERSION_COLUMNS: Column<DealVersionItem>[] = [
  { key: "version", label: "Version", render: (v) => <span className="u-strong">{v.version}</span>, sortValue: (v) => v.version },
  { key: "state", label: "Stage", render: (v) => actionWords(v.state), sortValue: (v) => v.state },
  { key: "when", label: "When", render: (v) => when(v.created_at), sortValue: (v) => v.created_at },
  { key: "who", label: "Who", render: (v) => person(v.actor_id), sortValue: (v) => person(v.actor_id) },
];

interface AuditData {
  verify: AuditVerifyResult | null;
  events: AuditEventItem[];
  versions: DealVersionItem[];
}

function brokenAt(verify: AuditVerifyResult): string {
  const raw = verify as AuditVerifyResult & { first_broken_seq?: number | null };
  return String(raw.broken_seq ?? raw.first_broken_seq ?? "unknown");
}

export function AuditView() {
  const { actingUserId, actingUser, setApiMeta, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const { deal } = useDeal();
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";
  const dealId = deal?.id ?? "";

  const [tab, setTab] = useState("events");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<AuditData>({ verify: null, events: [], versions: [] });
  const [asOfDate, setAsOfDate] = useState("");
  const [replayResult, setReplayResult] = useState<DealReplayResult | null>(null);
  const [diffA, setDiffA] = useState("");
  const [diffB, setDiffB] = useState("");
  const [diffResult, setDiffResult] = useState<DealDiffResult | null>(null);
  const [transitionAction, setTransitionAction] = useState<TransitionAction>("submit_maker");
  const [transitionComment, setTransitionComment] = useState("");
  const [transitionMsg, setTransitionMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!dealId) return;
    setLoading(true);
    setError(null);
    const enc = encodeURIComponent(dealId);
    const [verifyResp, eventsResp, verResp] = await Promise.all([
      fetchApi<AuditVerifyResult>(`/api/v1/deals/${enc}/audit/verify`, { actingUser: actingUserId }),
      fetchApi<{ items: AuditEventItem[]; next_cursor: number | null }>(`/api/v1/deals/${enc}/audit?limit=200`, { actingUser: actingUserId }),
      listDealVersions(actingUserId, dealId),
    ]);
    if (verifyResp.envelope?.meta) setApiMeta(verifyResp.envelope.meta);
    if (!(verifyResp.envelope && verifyResp.httpStatus === 200)) {
      setError(plainError(formatRouteError(verifyResp.httpStatus, verifyResp.errorMessage)));
    }
    const versions = verResp.envelope && verResp.httpStatus === 200 ? (verResp.envelope.result.items ?? []) : [];
    setData({
      verify: verifyResp.httpStatus === 200 ? (verifyResp.envelope?.result ?? null) : null,
      events: eventsResp.httpStatus === 200 ? (eventsResp.envelope?.result.items ?? []) : [],
      versions,
    });
    if (versions.length >= 2) {
      setDiffA(versions[0].version);
      setDiffB(versions[versions.length - 1].version);
    }
    setLoading(false);
  }, [dealId, actingUserId, setApiMeta]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  async function handleReplay(e: FormEvent) {
    e.preventDefault();
    if (!asOfDate.trim()) {
      setError("Pick a date and time to look back to.");
      return;
    }
    const d = new Date(asOfDate);
    const iso = Number.isNaN(d.getTime()) ? asOfDate : d.toISOString();
    setError(null);
    const resp = await replayDealAsOf(actingUserId, dealId, iso);
    if (resp.httpStatus === 200 && resp.envelope) setReplayResult(resp.envelope.result);
    else {
      setReplayResult(null);
      setError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
    }
  }

  async function handleDiff(e: FormEvent) {
    e.preventDefault();
    if (!diffA.trim() || !diffB.trim()) {
      setError("Pick two versions to compare.");
      return;
    }
    setError(null);
    const resp = await diffDealVersions(actingUserId, dealId, diffA.trim(), diffB.trim());
    if (resp.httpStatus === 200 && resp.envelope) setDiffResult(resp.envelope.result);
    else {
      setDiffResult(null);
      setError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
    }
  }

  async function handleTransition(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setTransitionMsg(null);
    const resp = await transitionDeal(actingUserId, dealId, { action: transitionAction, comment: transitionComment.trim() });
    if (resp.httpStatus === 200 && resp.envelope) {
      setTransitionMsg(`Moved from ${actionWords(resp.envelope.result.from)} to ${actionWords(resp.envelope.result.to)} (version ${resp.envelope.result.version}).`);
      setTransitionComment("");
      void load();
    } else {
      setError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
    }
  }

  const head = (
    <PageHead
      title="History and audit"
      sub="Every action on this deal, in order. The record cannot be edited without it showing."
      actions={
        <div className="u-gap">
          {fixturesAllowed && (
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              aria-pressed={useSynthetic}
              aria-label="Toggle synthetic audit example"
              onClick={() => setSyntheticEnabled(!useSynthetic)}
            >
              {useSynthetic ? "Back to live data" : "Try example data"}
            </button>
          )}
          {dealId && !useSynthetic ? (
            <button type="button" className="btn btn-sm" onClick={() => void load()} disabled={loading}>
              <Icon name="shield" size={14} />
              {loading ? "Checking…" : "Verify the record"}
            </button>
          ) : null}
        </div>
      }
    />
  );

  if (useSynthetic) {
    const synEvents: AuditEventItem[] = [
      {
        id: "syn-ev-1",
        deal_id: "deal-syn-1",
        seq: 1,
        actor_id: "u-maker",
        actor_kind: "USER",
        action: "EVIDENCE_CORRECT",
        ref_type: "accepted_value",
        ref_id: "val-syn-1",
        reason: "Updated revenue per page 93 restated table (SYNTHETIC).",
        created_at: "2026-10-16T10:00:00Z",
        prev_hash: "0000000000000000",
        hash: "a1b2c3d4e5f60001",
      },
      {
        id: "syn-ev-2",
        deal_id: "deal-syn-1",
        seq: 2,
        actor_id: "u-maker",
        actor_kind: "USER",
        action: "CALCULATIONS_RUN",
        ref_type: "deal",
        ref_id: "deal-syn-1",
        reason: "Recomputed dependent formulas FM-01, FM-03, FM-04, FM-12.",
        created_at: "2026-10-16T10:05:00Z",
        prev_hash: "a1b2c3d4e5f60001",
        hash: "b2c3d4e5f6070002",
      },
      {
        id: "syn-ev-3",
        deal_id: "deal-syn-1",
        seq: 3,
        actor_id: "u-checker",
        actor_kind: "USER",
        action: "REVIEW_CHECKER_SIGN",
        ref_type: "deal",
        ref_id: "deal-syn-1",
        reason: "Checker verified calculations and policy quotes (SYNTHETIC).",
        created_at: "2026-10-16T10:15:00Z",
        prev_hash: "b2c3d4e5f6070002",
        hash: "c3d4e5f607080003",
      },
    ];
    return (
      <>
        {head}
        <div className="synthetic-banner" role="note">
          <b>SYNTHETIC example.</b> Made-up audit chain and sign-off history. Draft for review, not investment advice.
        </div>
        <Tiles
          label="History summary"
          items={[
            { label: "Actions recorded", value: synEvents.length, hint: "Tonbo Synthetic Deal", icon: "history", hue: "purple" },
            { label: "Record untouched", value: "Yes", hint: "Every link checks out", icon: "shield", hue: "teal" },
            { label: "Saved versions", value: 2, hint: "Snapshots after each sign-off", icon: "layers", hue: "sky" },
          ]}
        />
        <Card title="All actions (SYNTHETIC)" icon="history" extra={<Badge tone="ok">Record untouched</Badge>}>
          <DataTable
            rows={synEvents}
            columns={EVENT_COLUMNS}
            rowKey={(e) => e.id}
            label="SYNTHETIC audit actions"
            searchPlaceholder="Search actions, people or reasons"
            initialSort={{ key: "seq", dir: "desc" }}
          />
        </Card>
      </>
    );
  }

  if (!dealId) {
    return (
      <>
        {head}
        <Card title="History" icon="history" pad>
          <Empty title="No deal audit chain queried yet" action={<Link href="/deals/" className="btn btn-primary">Choose a deal</Link>}>
            Choose a deal first. Its full history appears here.
          </Empty>
        </Card>
      </>
    );
  }

  const verify = data.verify;
  const versionOptions = data.versions.map((v) => v.version);

  return (
    <>
      {head}
      {error && <Alert title="Something went wrong">{error}</Alert>}
      {transitionMsg && <Alert tone="ok">{transitionMsg}</Alert>}

      <Tiles
        label="History summary"
        items={[
          { label: "Actions recorded", value: verify ? verify.count : "…", hint: deal?.name, icon: "history", hue: "purple" },
          {
            label: "Record untouched",
            value: verify ? (verify.valid ? "Yes" : "No") : "…",
            hint: verify ? (verify.valid ? "Every link checks out" : `Broken at action ${brokenAt(verify)}`) : "Checking",
            icon: verify && !verify.valid ? "alert" : "shield",
            hue: verify && !verify.valid ? "pink" : "teal",
          },
          { label: "Saved versions", value: data.versions.length, hint: "Snapshots after each sign-off", icon: "layers", hue: "sky" },
        ]}
      />

      <Tabs
        label="History sections"
        current={tab}
        onPick={setTab}
        idPrefix="audit"
        tabs={[
          { key: "events", label: "All actions", count: data.events.length },
          { key: "versions", label: "Versions", count: data.versions.length },
          { key: "compare", label: "Compare versions" },
          { key: "replay", label: "Look back in time" },
          { key: "signoff", label: "Sign-off" },
        ]}
      />

      {loading && <Loading>Checking the record…</Loading>}

      {tab === "events" && (
        <Card title="All actions" icon="history" extra={verify ? <Badge tone={verify.valid ? "ok" : "crit"}>{verify.valid ? "Record untouched" : "Record broken"}</Badge> : null}>
          <DataTable
            rows={data.events}
            columns={EVENT_COLUMNS}
            rowKey={(e) => e.id}
            label="Audit actions"
            searchPlaceholder="Search actions, people or reasons"
            emptyText="No actions recorded for this deal yet."
            initialSort={{ key: "seq", dir: "desc" }}
            renderDetail={(e) => (
              <DetailPanel title={actionWords(e.action)} sub={when(e.created_at)} status={<Badge tone="brand">Action {e.seq}</Badge>}>
                <FactTiles
                  items={[
                    { icon: "user", hue: "purple", label: "Who", value: `${person(e.actor_id)} (${e.actor_kind.toLowerCase()})` },
                    { icon: "list", hue: "sky", label: "About", value: `${actionWords(e.ref_type)} ${e.ref_id.slice(0, 12)}` },
                    { icon: "edit", hue: "amber", label: "Reason", value: e.reason || "None given" },
                    { icon: "shield", hue: "teal", label: "Fingerprint", value: <code>{e.hash.slice(0, 16)}…</code>, hint: `Links to ${e.prev_hash.slice(0, 12)}…` },
                  ]}
                />
              </DetailPanel>
            )}
          />
        </Card>
      )}

      {tab === "versions" && (
        <Card title="Versions" icon="layers">
          <DataTable
            rows={data.versions}
            columns={VERSION_COLUMNS}
            rowKey={(v) => v.version}
            label="Deal versions"
            searchPlaceholder="Search versions"
            emptyText="No versions yet. A version is saved at each sign-off step."
            renderDetail={(v) => <Facts items={[["Reason", v.reason || "None given"], ["Fingerprint", <code key="h">{v.hash}</code>]]} />}
          />
        </Card>
      )}

      {tab === "compare" && (
        <Card title="Compare two versions" icon="split" pad>
          {versionOptions.length < 2 ? (
            <Empty title="Not enough versions">You need at least two saved versions to compare.</Empty>
          ) : (
            <form onSubmit={handleDiff} className="x-form">
              <div className="x-field">
                <label htmlFor="diff-a">From</label>
                <select id="diff-a" value={diffA} onChange={(e) => setDiffA(e.target.value)}>
                  {versionOptions.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </div>
              <div className="x-field">
                <label htmlFor="diff-b">To</label>
                <select id="diff-b" value={diffB} onChange={(e) => setDiffB(e.target.value)}>
                  {versionOptions.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </div>
              <div className="x-form-actions">
                <button type="submit" className="btn btn-primary">
                  Compare
                </button>
              </div>
            </form>
          )}
          {diffResult && (
            <div className="u-mt">
              {Object.keys(diffResult.changes).length === 0 ? (
                <Alert tone="ok">No differences between {diffResult.a} and {diffResult.b}.</Alert>
              ) : (
                <div className="table-wrap">
                  <table className="data-table" aria-label="Version differences">
                    <thead>
                      <tr>
                        <th scope="col">What changed</th>
                        <th scope="col">In {diffResult.a}</th>
                        <th scope="col">In {diffResult.b}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(diffResult.changes).map(([k, [before, after]]) => (
                        <tr key={k}>
                          <td className="u-strong">{k}</td>
                          <td>
                            <code>{JSON.stringify(before)}</code>
                          </td>
                          <td>
                            <code>{JSON.stringify(after)}</code>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </Card>
      )}

      {tab === "replay" && (
        <Card title="Look back in time" icon="clock" pad>
          <p className="muted">See what this deal looked like at an earlier moment. Nothing is changed.</p>
          <form onSubmit={handleReplay} className="x-form">
            <div className="x-field">
              <label htmlFor="replay-as-of">Date and time</label>
              <input id="replay-as-of" type="datetime-local" value={asOfDate} onChange={(e) => setAsOfDate(e.target.value)} />
            </div>
            <div className="x-form-actions">
              <button type="submit" className="btn btn-primary" disabled={isReadOnlyAi}>
                Show that moment
              </button>
            </div>
          </form>
          {replayResult && (
            <div className="u-mt">
              <Facts
                items={[
                  ["Stage then", actionWords(replayResult.state)],
                  ["Version then", replayResult.version ?? "None yet"],
                  ["Actions up to then", replayResult.audit_seq],
                ]}
              />
            </div>
          )}
        </Card>
      )}

      {tab === "signoff" && (
        <Card title="Sign-off" icon="checks" pad>
          {isReadOnlyAi ? (
            <Alert tone="warn" title="Read only">
              The AI account cannot sign off or send work back. Switch to a person at the bottom of the menu.
            </Alert>
          ) : (
            <form onSubmit={handleTransition} className="x-form">
              <div className="x-field">
                <label htmlFor="transition-action">Step</label>
                <select id="transition-action" value={transitionAction} onChange={(e) => setTransitionAction(e.target.value as TransitionAction)}>
                  {(Object.keys(ACTION_WORDS) as TransitionAction[]).map((a) => (
                    <option key={a} value={a}>
                      {ACTION_WORDS[a]}
                    </option>
                  ))}
                </select>
              </div>
              <div className="x-field wide">
                <label htmlFor="transition-comment">Note</label>
                <input
                  id="transition-comment"
                  type="text"
                  placeholder={transitionAction === "reject" ? "Say what needs fixing (required)" : "Optional note"}
                  value={transitionComment}
                  onChange={(e) => setTransitionComment(e.target.value)}
                />
              </div>
              <div className="x-form-actions">
                <button type="submit" className="btn btn-primary" disabled={loading}>
                  Record this step
                </button>
                <span className="muted">A maker cannot approve their own work.</span>
              </div>
            </form>
          )}
        </Card>
      )}
    </>
  );
}
