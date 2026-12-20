"use client";

/** Home: only the essentials. A greeting with "New deal", four number tiles, a plain answer to
 *  "Can the bank invest in this IPO?", a short "Needs you" list and the upload panel. */
import Link from "next/link";
import { useCallback, useState } from "react";
import type { ComplianceRunResult } from "../../lib/api";
import { useDeal } from "../../lib/deal-context";
import { plainExceptionKind, plainFieldName, plainVerdict, severityTone } from "../../lib/plain-words";
import { useRole } from "../../lib/role-context";
import { NewDealForm } from "../deals/NewDealForm";
import { PageGuide } from "../PageGuide";
import { Icon, type IconName } from "../icons";
import { Badge, Card, Empty, Loading, Tiles } from "../x";
import { UploadPanel } from "./UploadPanel";
import { useHomeSummary, type HomeSummary } from "./useHomeSummary";

const NEEDS_LIMIT = 3;

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

interface Counts {
  pass: number;
  fail: number;
  review: number;
  total: number;
}

function countChecks(run: ComplianceRunResult | null): Counts {
  const results = run?.results ?? [];
  const tones = results.map((r) => plainVerdict(r.verdict).tone);
  return {
    pass: tones.filter((t) => t === "ok").length,
    fail: tones.filter((t) => t === "crit").length,
    review: tones.filter((t) => t !== "ok" && t !== "crit").length,
    total: results.length,
  };
}

/** The answer is about fit with the bank's own rules. It never says buy, subscribe or avoid. */
function InvestAnswer({ dealName, run, loading }: { dealName: string | null; run: ComplianceRunResult | null; loading: boolean }) {
  const c = countChecks(run);
  let tone: "ok" | "attn" | "crit" | "neutral" = "neutral";
  let headline = "Not answered yet";
  let body = "Run the bank checks to get a first answer.";
  if (!dealName) body = "Pick or start a deal to get an answer.";
  else if (run && c.total > 0) {
    if (c.fail > 0) {
      tone = "crit";
      headline = "Not within the bank's rules yet";
      body = `${c.fail} of ${c.total} checks fail. A person must look at these before any decision.`;
    } else if (c.review > 0) {
      tone = "attn";
      headline = "A person needs to decide";
      body = `${c.pass} of ${c.total} checks pass. ${c.review} need a person to review them.`;
    } else {
      tone = "ok";
      headline = "Within the bank's rules";
      body = `All ${c.total} checks pass. A person still reviews and approves.`;
    }
  }
  return (
    <Card title={`Can the bank invest in ${dealName ?? "this IPO"}?`} icon="bank" hue="purple" href="/calculations/" viewLabel="See the bank checks">
      <div className="hm-answer">
        <div className="hm-reply">
          <span className="hm-bot" aria-hidden="true">
            <Icon name="sparkles" size={16} />
          </span>
          <div className="hm-body">
            {loading ? (
              <Loading>Looking at the latest checks…</Loading>
            ) : (
              <>
                <p className="hm-verdict">
                  <Badge tone={tone}>{headline}</Badge>
                </p>
                <p>{body}</p>
                {run && c.total > 0 && (
                  <div className="hm-counts">
                    <Badge tone="ok">{c.pass} pass</Badge>
                    <Badge tone="crit">{c.fail} fail</Badge>
                    <Badge tone="attn">{c.review} need review</Badge>
                  </div>
                )}
                <p className="muted u-mt u-mb0">This is a draft for review, not investment advice. People make the decision.</p>
              </>
            )}
          </div>
        </div>
      </div>
    </Card>
  );
}

interface Need {
  key: string;
  title: string;
  meta: string;
  href: string;
  tone: "crit" | "attn";
  icon: IconName;
}

function buildNeeds(s: HomeSummary): Need[] {
  const conflicts: Need[] = s.conflicts.map((c) => ({
    key: `c-${c.id}`,
    title: `Choose one value for ${plainFieldName(c.field_key)}`,
    meta: `${c.candidate_ids.length} pages disagree`,
    href: "/conflict-court/",
    tone: "crit",
    icon: "split",
  }));
  const exceptions: Need[] = s.exceptions.map((x) => ({
    key: `x-${x.id}`,
    title: plainExceptionKind(x.category),
    meta: x.ref_id ? `About ${plainFieldName(x.ref_id)}` : "Open item",
    href: "/exceptions/",
    tone: severityTone(x.severity) === "crit" ? "crit" : "attn",
    icon: "alert",
  }));
  const facts: Need[] = s.openFacts
    ? [{ key: "facts", title: `${s.openFacts} facts waiting for review`, meta: "Accept or correct each one", href: "/evidence-map/", tone: "attn", icon: "list" }]
    : [];
  return [...conflicts, ...exceptions.filter((n) => n.tone === "crit"), ...facts, ...exceptions.filter((n) => n.tone !== "crit")];
}

function NeedsYou({ summary, hasDeal, loading }: { summary: HomeSummary; hasDeal: boolean; loading: boolean }) {
  const needs = buildNeeds(summary);
  return (
    <Card title="Needs you" icon="clock" hue="amber" total={needs.length || undefined} href={needs.length > NEEDS_LIMIT ? "/exceptions/" : undefined}>
      {loading && <Loading />}
      {!loading && !hasDeal && <Empty title="Nothing yet">Pick a deal to see what needs you.</Empty>}
      {!loading && hasDeal && needs.length === 0 && (
        <Empty title="All clear" icon="check">
          Nothing is waiting for you on this deal.
        </Empty>
      )}
      {!loading && needs.length > 0 && (
        <ul className="x-rows">
          {needs.slice(0, NEEDS_LIMIT).map((n) => (
            <li key={n.key} className="x-row">
              <span className={`x-ic ${n.tone}`}>
                <Icon name={n.icon} size={16} />
              </span>
              <span className="x-row-t">
                <span className="x-row-title ellipsis">{n.title}</span>
                <span className="x-row-meta">{n.meta}</span>
              </span>
              <Link href={n.href} className="btn btn-sm">
                Open
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function HomeView() {
  const { actingUserId, actingUser } = useRole();
  const { deal } = useDeal();
  const [refresh, setRefresh] = useState(0);
  const onUploadFinished = useCallback(() => setRefresh((n) => n + 1), []);
  const { summary, loading } = useHomeSummary(actingUserId, deal?.id ?? null, refresh);
  const [showNew, setShowNew] = useState(false);
  const firstName = (actingUser?.name || "").split(/[\s(]/)[0];
  const dash = (n: number | null) => (loading || n === null ? "–" : n);

  return (
    <div>
      <section className="hm-hello" aria-label="Greeting">
        <div className="grow">
          <h1 suppressHydrationWarning>
            {greeting()}
            {firstName ? `, ${firstName}` : ""}
          </h1>
          <p>{deal ? <>You are working on <b>{deal.name}</b>. Here is where it stands.</> : "Start a deal, upload its IPO document, and Aura prepares the review papers."}</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => setShowNew(!showNew)}>
          <Icon name="plus" size={16} />
          New deal
        </button>
      </section>
      <PageGuide />

      {showNew && (
        <Card title="Start a new deal" icon="plus" hue="orange" pad>
          <NewDealForm onCancel={() => setShowNew(false)} onCreated={() => setShowNew(false)} />
        </Card>
      )}

      {summary.error && <p className="text-error" role="alert">Can&apos;t reach the server. Check that it is running, then reload.</p>}

      <Tiles
        label="Headline numbers"
        items={[
          { label: "Deals", value: dash(summary.dealCount), hint: "IPOs under review", icon: "folder", hue: "purple", href: "/deals/" },
          { label: "Facts to review", value: dash(deal ? summary.openFacts : null), hint: deal ? `${summary.acceptedFacts ?? 0} already done` : "Pick a deal", icon: "list", hue: "teal", href: "/evidence-map/" },
          { label: "Facts that disagree", value: deal && !loading ? summary.conflicts.length : "–", hint: "Choose one value", icon: "split", hue: "pink", href: "/conflict-court/" },
          { label: "Things to fix", value: deal && !loading ? summary.exceptions.length : "–", hint: "Missing or failing items", icon: "alert", hue: "amber", href: "/exceptions/" },
        ]}
      />

      <InvestAnswer dealName={deal?.name ?? null} run={summary.checks} loading={loading && !!deal} />

      <div className="hm-two">
        <NeedsYou summary={summary} hasDeal={!!deal} loading={loading} />
        <UploadPanel onFinished={onUploadFinished} />
      </div>
    </div>
  );
}
