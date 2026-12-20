"use client";

/**
 * "Facts that disagree": when two readings of one fact give different values, a person chooses one
 * and says why. Live data: GET /api/v1/deals/{id}/conflicts, and the choice is sent to
 * POST /api/v1/conflicts/{conflict_id}/decision (see decideConflict in lib/api). The AI never chooses.
 */
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent, type KeyboardEvent } from "react";
import { decideConflict, formatRouteError, getFieldCandidates, listDealConflicts, type ConflictListItem } from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { canDecideConflict } from "../lib/p11-logic";
import { plainFieldName, titleCase } from "../lib/plain-words";
import { useRole } from "../lib/role-context";
import { SYNTHETIC_CONFLICTS, type SyntheticConflictCard } from "../lib/synthetic-fixtures";
import { groupLabel, isAiRole, periodLabel, readerLabel } from "./facts/labels";
import { candidatePage, candidateValue, type DealCandidate } from "./facts/model";
import { Icon } from "./icons";
import { DataTable, type Column } from "./table";
import { Alert, Badge, Card, Empty, Loading, NextStep, PageHead, StepBar, plainError } from "./x";

const MIN_REASON = 10;

interface Option {
  id: string;
  value: string;
  source: string;
  meta: string;
}

interface ConflictItem {
  id: string;
  fieldKey: string;
  title: string;
  section: string;
  what: string;
  status: string;
  candidateIds: string[];
  chosenId: string | null;
  reason: string;
  /** Filled for SYNTHETIC conflicts; live options are loaded when the row opens. */
  options: Option[] | null;
}

const isOpen = (status: string) => status.toUpperCase() === "OPEN";

function fromSynthetic(c: SyntheticConflictCard): ConflictItem {
  return {
    id: c.id,
    fieldKey: c.fieldKey,
    title: c.fieldLabel,
    section: groupLabel(c.fieldKey),
    what: c.causes.map((x) => titleCase(x)).join(", "),
    status: c.status,
    candidateIds: c.cards.map((x) => x.candidateId),
    chosenId: c.chosenCandidateId,
    reason: c.decisionReason,
    options: c.cards.map((x) => ({ id: x.candidateId, value: x.valueDisplay, source: x.source, meta: `p. ${x.pageNumber} · ${x.basis}` })),
  };
}

function fromLive(c: ConflictListItem): ConflictItem {
  return {
    id: c.id,
    fieldKey: c.field_key,
    title: plainFieldName(c.field_key),
    section: groupLabel(c.field_key),
    what: titleCase(c.kind),
    status: c.status,
    candidateIds: c.candidate_ids,
    chosenId: null,
    reason: "",
    options: null,
  };
}

export function ConflictCourtView() {
  const { actingUserId, actingUser, setApiMeta, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const { deal } = useDeal();
  const dealId = deal?.id ?? "";
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const isReadOnlyAi = isAiRole(actingUser?.role);

  const [synthetic, setSynthetic] = useState<ConflictItem[]>(() => SYNTHETIC_CONFLICTS.map(fromSynthetic));
  const [live, setLive] = useState<ConflictItem[]>([]);
  const [listError, setListError] = useState<string | null>(null);
  const [loadedFor, setLoadedFor] = useState("");
  const [reloads, setReloads] = useState(0);
  const [done, setDone] = useState<string | null>(null);

  const listLoading = !useSynthetic && Boolean(dealId) && loadedFor !== `${dealId}:${reloads}`;

  useEffect(() => {
    if (!dealId) return;
    let alive = true;
    const key = `${dealId}:${reloads}`;
    void listDealConflicts(actingUserId, dealId).then((resp) => {
      if (!alive) return;
      if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
      if (resp.httpStatus === 200 && resp.envelope) {
        setLive((resp.envelope.result.items ?? []).map(fromLive));
        setListError(null);
      } else {
        setLive([]);
        setListError(formatRouteError(resp.httpStatus, resp.errorMessage));
      }
      setLoadedFor(key);
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId, reloads, setApiMeta]);

  const onDecided = useCallback(
    (item: ConflictItem, chosenId: string, reason: string) => {
      setDone(`Saved your choice for ${item.title}.`);
      if (useSynthetic) {
        setSynthetic((prev) => prev.map((c) => (c.id === item.id ? { ...c, status: "DECIDED", chosenId, reason } : c)));
      } else {
        setReloads((n) => n + 1);
      }
    },
    [useSynthetic],
  );

  const rows = useSynthetic ? synthetic : live;
  const shownError = useSynthetic ? null : listError;
  const openCount = rows.filter((r) => isOpen(r.status)).length;

  const columns: Column<ConflictItem>[] = [
    { key: "title", label: "Fact", render: (r) => <span className="u-strong">{r.title}</span>, sortValue: (r) => r.title },
    { key: "section", label: "Section", render: (r) => r.section, sortValue: (r) => r.section },
    { key: "what", label: "What differs", render: (r) => r.what, sortValue: (r) => r.what },
    { key: "n", label: "Readings", num: true, render: (r) => r.candidateIds.length, sortValue: (r) => r.candidateIds.length },
    {
      key: "status",
      label: "Status",
      render: (r) => (isOpen(r.status) ? <Badge tone="attn">To choose</Badge> : <Badge tone="ok">Chosen</Badge>),
      sortValue: (r) => r.status,
    },
  ];

  const header = (
    <>
      <PageHead
        title="Facts that disagree"
        sub="Sometimes the document gives two different values for one fact. Choose the right one and say why."
        actions={
          fixturesAllowed && (
            <button
              type="button"
              className="btn btn-sm"
              aria-pressed={syntheticEnabled}
              aria-label="Toggle synthetic conflicts example"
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

  if (!useSynthetic && !deal) {
    return (
      <div>
        {header}
        <Card title="Choose a deal first" icon="folder" hue="purple">
          <Empty title="No deal is selected" icon="folder" action={<Link href="/deals/" className="btn btn-primary">Go to deals</Link>}>
            Pick a deal, then come back to settle any facts that disagree.
          </Empty>
        </Card>
      </div>
    );
  }

  return (
    <div>
      {header}
      {useSynthetic && (
        <div className="synthetic-banner" role="note">
          <b>SYNTHETIC example.</b> Made-up disagreements to show how choosing works. Nothing is saved.
        </div>
      )}
      {openCount > 0 ? (
        <NextStep>Open a row, choose the right value, and give a reason. {openCount} still to choose.</NextStep>
      ) : (
        <NextStep href="/evidence-map/" label="Back to Review facts">
          Nothing to choose here. Carry on checking the facts.
        </NextStep>
      )}
      {isReadOnlyAi && (
        <Alert tone="info" title="Read only">
          The AI account can look but cannot choose. A person must make this choice.
        </Alert>
      )}
      {done && <Alert tone="ok">{done}</Alert>}

      <Card
        title="Facts that disagree"
        icon="split"
        hue="orange"
        total={rows.length}
        extra={
          !useSynthetic && (
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setReloads((n) => n + 1)} aria-label="Reload facts that disagree">
              <Icon name="refresh" size={14} />
              Reload
            </button>
          )
        }
      >
        {listLoading && <Loading>Loading…</Loading>}
        {shownError && (
          <div className="x-card-b pad">
            <Alert title="Could not load the list">{plainError(shownError)}</Alert>
          </div>
        )}
        {!listLoading && !shownError && rows.length === 0 && (
          <Empty title="No facts disagree" icon="check">
            Every fact was read the same way each time. Nothing to choose.
          </Empty>
        )}
        {!listLoading && rows.length > 0 && (
          <DataTable
            rows={rows}
            columns={columns}
            rowKey={(r) => r.id}
            label="Facts that disagree"
            searchPlaceholder="Search facts"
            initialSort={{ key: "status", dir: "desc" }}
            renderDetail={(r) => (
              <ChooseOne
                key={r.id}
                item={r}
                dealId={dealId}
                actingUserId={actingUserId}
                synthetic={useSynthetic}
                isReadOnlyAi={isReadOnlyAi}
                onDecided={onDecided}
              />
            )}
          />
        )}
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ the "choose one" panel under a row

interface ChooseOneProps {
  item: ConflictItem;
  dealId: string;
  actingUserId: string;
  synthetic: boolean;
  isReadOnlyAi: boolean;
  onDecided: (item: ConflictItem, chosenId: string, reason: string) => void;
}

function ChooseOne({ item, dealId, actingUserId, synthetic, isReadOnlyAi, onDecided }: ChooseOneProps) {
  const [liveOptions, setLiveOptions] = useState<Option[] | null>(null);
  const [optError, setOptError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(item.chosenId);
  const [reason, setReason] = useState("");
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);

  const needsLoad = !synthetic && item.options === null;
  const { fieldKey, candidateIds } = item;
  useEffect(() => {
    if (!needsLoad) return;
    let alive = true;
    void getFieldCandidates(actingUserId, dealId, fieldKey).then((resp) => {
      if (!alive) return;
      if (resp.httpStatus === 200 && resp.envelope) {
        const wanted = new Set(candidateIds);
        const found = (resp.envelope.result.candidates ?? []).filter((c) => wanted.has(c.candidate_id)) as DealCandidate[];
        setLiveOptions(
          found.map((c) => {
            const page = candidatePage(c);
            return {
              id: c.candidate_id,
              value: candidateValue(c) || "No value",
              source: readerLabel(c.reader),
              meta: [page ? `p. ${page}` : "page not known", periodLabel(c.period_key), c.basis?.toLowerCase()].filter(Boolean).join(" · "),
            };
          }),
        );
        setOptError(null);
      } else {
        setLiveOptions([]);
        setOptError(formatRouteError(resp.httpStatus, resp.errorMessage));
      }
    });
    return () => {
      alive = false;
    };
  }, [needsLoad, actingUserId, dealId, fieldKey, candidateIds]);

  const options = item.options ?? liveOptions ?? [];
  const optionsLoading = needsLoad && liveOptions === null;
  const open = isOpen(item.status);
  const locked = !open || isReadOnlyAi;
  const reasonLen = reason.trim().length;
  const reasonValid = reasonLen >= MIN_REASON;
  const canSubmit = !locked && canDecideConflict(selected, reason);

  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>, idx: number) {
    if (locked || options.length === 0) return;
    const count = options.length;
    let next = -1;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") next = (idx + 1) % count;
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = (idx - 1 + count) % count;
    else if (e.key === " " || e.key === "Enter") next = idx;
    if (next < 0) return;
    e.preventDefault();
    setSelected(options[next].id);
    document.getElementById(`conflict-opt-${options[next].id}`)?.focus();
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit || !selected) {
      setLiveError(`Choose one value and give a reason of at least ${MIN_REASON} letters.`);
      return;
    }
    setLiveError(null);
    if (synthetic) {
      setSubmitted(true);
      onDecided(item, selected, reason.trim());
      return;
    }
    setLiveLoading(true);
    const resp = await decideConflict(actingUserId, item.id, { chosen_candidate_id: selected, reason: reason.trim() });
    setLiveLoading(false);
    if (resp.httpStatus === 200 && resp.envelope) {
      setSubmitted(true);
      onDecided(item, selected, reason.trim());
    } else {
      setLiveError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
  }

  return (
    <div className="row-detail">
      <h3 id="conflict-active-heading" className="sa-h">
        Which value is right for {item.title}?
      </h3>
      {optionsLoading && <Loading>Loading the readings…</Loading>}
      {optError && <Alert title="Could not load the readings">{plainError(optError)}</Alert>}
      {!optionsLoading && options.length === 0 && !optError && <p className="muted">The readings for this fact could not be found.</p>}
      {options.length > 0 && (
        <div className="sa-choices" role="radiogroup" aria-labelledby="conflict-active-heading">
          {options.map((o, idx) => {
            const chosen = selected === o.id;
            const focusable = chosen || (!selected && idx === 0);
            return (
              <div
                key={o.id}
                id={`conflict-opt-${o.id}`}
                role="radio"
                aria-checked={chosen}
                aria-disabled={locked}
                tabIndex={focusable ? 0 : -1}
                className={`sa-choice ${chosen ? "on" : ""}`}
                onClick={() => {
                  if (!locked) setSelected(o.id);
                }}
                onKeyDown={(e) => handleKeyDown(e, idx)}
              >
                <span className="sa-dot" aria-hidden="true" />
                <span className="sa-choice-v u-num">{o.value}</span>
                <span className="x-row-meta">{o.source}</span>
                <span className="x-row-meta">{o.meta}</span>
              </div>
            );
          })}
        </div>
      )}

      {open ? (
        <form className="u-mt" onSubmit={(e) => void handleSubmit(e)} aria-label={`Choose a value for ${item.title}`}>
          <div className="x-field">
            <label htmlFor="conflict-reason">Why is this the right value?</label>
            <textarea
              id="conflict-reason"
              rows={3}
              className="text-input sa-text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              aria-required="true"
              aria-invalid={reasonLen > 0 && !reasonValid}
              aria-describedby="conflict-reason-hint"
              disabled={isReadOnlyAi}
            />
            <small id="conflict-reason-hint" className="muted" aria-live="polite">
              {reasonValid ? "Reason is long enough." : `At least ${MIN_REASON} letters (${reasonLen} so far).`}
            </small>
          </div>
          <div className="u-gap u-mt">
            <button type="submit" className="btn btn-primary" disabled={!canSubmit || liveLoading}>
              <Icon name="check" size={16} />
              {liveLoading ? "Saving…" : "Save my choice"}
            </button>
            {isReadOnlyAi && <span className="muted">The AI account cannot choose.</span>}
          </div>
        </form>
      ) : (
        <p className="muted u-mt">Chosen{item.reason ? `. Reason: ${item.reason}` : "."}</p>
      )}
      {liveError && <Alert title="Could not save the choice">{plainError(liveError)}</Alert>}
      {!liveLoading && !liveError && !submitted && open && <p className="muted u-mb0">No conflict decision submitted yet.</p>}
      {submitted && <Alert tone="ok">Your choice is saved. The other readings are kept for the record.</Alert>}
    </div>
  );
}
