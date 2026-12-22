"use client";

/**
 * "Facts that disagree": when two readings of one fact give different values, a person chooses one
 * and says why. Live data: GET /api/v1/deals/{id}/conflicts, and the choice is sent to
 * POST /api/v1/conflicts/{conflict_id}/decision (see decideConflict in lib/api). The AI never chooses.
 */
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import { decideConflict, formatRouteError, getFieldCandidates, listDealConflicts, listDealDocuments, type ConflictListItem } from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { canDecideConflict } from "../lib/p11-logic";
import { plainFieldName, titleCase } from "../lib/plain-words";
import { useRole } from "../lib/role-context";
import { SYNTHETIC_CONFLICTS, type SyntheticConflictCard } from "../lib/synthetic-fixtures";
import { docTypeLabel, groupLabel, isAiRole, periodLabel, readerLabel } from "./facts/labels";
import { candidatePage, candidateValue, type DealCandidate } from "./facts/model";
import { Icon } from "./icons";
import { DataTable, type Column } from "./table";
import { DetailPanel, FactTiles, NextList, PanelCol, PanelCols, pageWords, plainSource, type NextTone } from "./ui";
import { Alert, Badge, Card, Empty, Loading, PageHead, plainError } from "./x";

const MIN_REASON = 10;

interface Option {
  id: string;
  value: string;
  /** Where it was read, in plain words, e.g. "Restated consolidated statement of profit and loss". */
  source: string;
  page: number | null;
  basis: string;
  period: string;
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
    title: c.fieldLabel.replace(/\s*[—-]\s*SYNTHETIC.*$/i, ""),
    section: groupLabel(c.fieldKey),
    what: c.causes.map((x) => titleCase(x)).join(", "),
    status: c.status,
    candidateIds: c.cards.map((x) => x.candidateId),
    chosenId: c.chosenCandidateId,
    reason: c.decisionReason,
    options: c.cards.map((x) => ({ id: x.candidateId, value: x.valueDisplay, source: plainSource(x.source), page: x.pageNumber, basis: x.basis.replace(/\s*\/\s*/g, ", "), period: "" })),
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
      />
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
          <Empty
            title="No facts disagree"
            icon="check"
            action={
              fixturesAllowed && (
                <button type="button" className="btn btn-sm" onClick={() => setSyntheticEnabled(true)}>
                  Try example data
                </button>
              )
            }
          >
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
    void Promise.all([getFieldCandidates(actingUserId, dealId, fieldKey), listDealDocuments(actingUserId, dealId)]).then(([resp, docsResp]) => {
      if (!alive) return;
      const docNames = new Map<string, string>();
      for (const d of docsResp.envelope?.result.items ?? []) {
        const id = d.doc_id ?? d.document_id;
        const typeLabel = docTypeLabel(d.doc_type);
        if (id) docNames.set(id, typeLabel !== d.doc_type ? typeLabel : d.filename);
      }
      if (resp.httpStatus === 200 && resp.envelope) {
        const wanted = new Set(candidateIds);
        const found = (resp.envelope.result.candidates ?? []).filter((c) => wanted.has(c.candidate_id)) as DealCandidate[];
        setLiveOptions(
          found.map((c) => {
            const page = candidatePage(c);
            return {
              id: c.candidate_id,
              value: candidateValue(c) || "No value",
              source: [docNames.get(c.source_document_id ?? ""), `read by ${readerLabel(c.reader).toLowerCase()}`].filter(Boolean).join(", "),
              page,
              basis: c.basis?.toLowerCase() ?? "",
              period: periodLabel(c.period_key),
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

  const chosenOpt = options.find((o) => o.id === selected) ?? null;
  const next: Array<[NextTone, ReactNode]> = !open
    ? [["ok", `Settled${item.reason ? `. Reason: ${item.reason}` : "."}`]]
    : isReadOnlyAi
      ? [["info", "The AI account can look but cannot choose. A person must make this choice."]]
      : [
          ["warn", "Open each page and see which value the audited table prints."],
          [selected ? "ok" : "info", selected ? `You picked ${chosenOpt?.value ?? "a value"}. Now say why.` : "Pick the right value in the middle column."],
        ];

  return (
    <DetailPanel>
      <PanelCols wide>
        <PanelCol title="Key facts">
          <FactTiles
            items={[
              { icon: "list", hue: "purple", label: "Fact", value: item.title },
              { icon: "layers", hue: "violet", label: "Section", value: item.section || "Not grouped" },
              { icon: "split", hue: "orange", label: "What differs", value: item.what || "The values" },
              { icon: "file", hue: "sky", label: "Readings found", value: optionsLoading ? "Loading…" : String(options.length) },
            ]}
          />
        </PanelCol>
        <PanelCol title="Which value is right?">
          <h3 id="conflict-active-heading" className="sr-only">
            Which value is right for {item.title}?
          </h3>
          {optionsLoading && <Loading>Loading the readings…</Loading>}
          {optError && <Alert title="Could not load the readings">{plainError(optError)}</Alert>}
          {!optionsLoading && options.length === 0 && !optError && <p className="muted u-mb0">The readings for this fact could not be found.</p>}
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
                    <span className="x-row-meta">
                      {pageWords(o.page)}
                      {o.period ? ` · ${o.period}` : ""}
                      {o.basis ? ` · ${o.basis}` : ""}
                    </span>
                    <span className="x-row-meta">{o.source}</span>
                  </div>
                );
              })}
            </div>
          )}
        </PanelCol>
        <PanelCol title="What to do next">
          <NextList items={next} />
          {open && (
            <form className="u-mt" onSubmit={(e) => void handleSubmit(e)} aria-label={`Choose a value for ${item.title}`}>
              <div className="x-field">
                <label htmlFor="conflict-reason">Your reason</label>
                <textarea
                  id="conflict-reason"
                  rows={3}
                  className="text-input sa-text"
                  placeholder="e.g. Page 333 is the audited restated table"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  aria-required="true"
                  aria-invalid={reasonLen > 0 && !reasonValid}
                  aria-describedby="conflict-reason-hint"
                  disabled={isReadOnlyAi}
                />
                <small id="conflict-reason-hint" className={`act-hint ${reasonValid ? "ok" : ""}`} aria-live="polite">
                  {reasonValid ? "Reason is long enough." : `At least ${MIN_REASON} letters (${reasonLen} so far).`}
                </small>
              </div>
              <button type="submit" className="btn btn-primary btn-sm u-mt" disabled={!canSubmit || liveLoading}>
                <Icon name="check" size={14} />
                {liveLoading ? "Saving…" : "Save my choice"}
              </button>
            </form>
          )}
          {liveError && <Alert title="Could not save the choice">{plainError(liveError)}</Alert>}
          {open && !submitted && !liveError && <p className="sr-only">No conflict decision submitted yet.</p>}
          {submitted && <Alert tone="ok">Your choice is saved. The other readings are kept for the record.</Alert>}
        </PanelCol>
      </PanelCols>
    </DetailPanel>
  );
}
