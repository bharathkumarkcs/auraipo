"use client";

/** Home: kept simple. A greeting with "New deal", four number tiles and the upload panel. */
import { useCallback, useState } from "react";
import { useDeal } from "../../lib/deal-context";
import { useRole } from "../../lib/role-context";
import { NewDealForm } from "../deals/NewDealForm";
import { PageGuide } from "../PageGuide";
import { Icon } from "../icons";
import { Card, Tiles, plainError } from "../x";
import { UploadPanel } from "./UploadPanel";
import { useHomeSummary } from "./useHomeSummary";

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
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
      <section className="home-hero" aria-label="Greeting">
        <div className="grow">
          <h1 className="x-h1" suppressHydrationWarning>
            {greeting()}
            {firstName ? `, ${firstName}` : ""}
            <PageGuide />
          </h1>
          <p>{deal ? <>You are working on <b>{deal.name}</b>.</> : "Start a deal and upload its offer document."}</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => setShowNew(!showNew)}>
          <Icon name="plus" size={16} />
          New deal
        </button>
      </section>

      {showNew && (
        <Card title="Start a new deal" icon="plus" hue="orange" pad>
          <NewDealForm onCancel={() => setShowNew(false)} onCreated={() => setShowNew(false)} />
        </Card>
      )}

      {summary.error && <p className="text-error" role="alert">{plainError(summary.error)}</p>}

      <Tiles
        label="Headline numbers"
        items={[
          { label: "Deals", value: dash(summary.dealCount), hint: "IPOs under review", icon: "folder", hue: "purple", href: "/deals/" },
          { label: "Facts to review", value: dash(deal ? summary.openFacts : null), hint: deal ? `${summary.acceptedFacts ?? 0} already done` : "Pick a deal", icon: "list", hue: "teal", href: "/evidence-map/" },
          { label: "Facts that disagree", value: deal && !loading ? summary.conflicts.length : "–", hint: "Choose one value", icon: "split", hue: "pink", href: "/conflict-court/" },
          { label: "Things to fix", value: deal && !loading ? summary.exceptions.length : "–", hint: "Missing or failing items", icon: "alert", hue: "amber", href: "/exceptions/" },
        ]}
      />

      <UploadPanel onFinished={onUploadFinished} />
    </div>
  );
}
