"use client";

/** "Download": what is ready for a final copy, build each file as a draft, download it, record sign-offs,
 *  and unlock the final copy only when every gate is closed. Drafts carry a DRAFT mark inside the file. */
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  buildDealOutput,
  downloadOutputAsset,
  formatRouteError,
  getDealReadiness,
  getOutputMetadata,
  listLatestDealOutputs,
  recordDealReview,
  type OutputBuildResult,
  type ReadinessResult,
} from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { NOTE_LABEL_LEGEND, SYNTHETIC_NOTE_PREVIEW, type NoteFieldLabel } from "../lib/note-preview";
import { isFinalDownloadAllowed } from "../lib/p11-logic";
import { useRole } from "../lib/role-context";
import { SYNTHETIC_OUTPUTS } from "../lib/synthetic-fixtures";
import { NoDeal, ReadOnlyNote } from "./checks/parts";
import { useDealProgress } from "./deals/useDealProgress";
import { downloadDraftAsset, plainBlocker, plainGateName, readGates, saveBlob, shortDate, type GateRow } from "./checks/words";
import { Icon } from "./icons";
import { FactTiles, StatStrip } from "./ui";
import { Alert, Badge, Card, Loading, PageHead, plainError } from "./x";
import { DataTable, type Column } from "./table";

type Kind = "excel" | "note_docx" | "note_pdf" | "exceptions" | "audit";
type Build = { output_id: string; version: number; sha256?: string; cross_check_status?: string };
type Builds = Partial<Record<Kind, Build>>;

const FILES: Array<{ kind: Kind; name: string; what: string; icon: "table" | "file" | "alert" | "history" }> = [
  { kind: "excel", name: "Excel working", what: "Every number with its formula and source page.", icon: "table" },
  { kind: "note_docx", name: "Word note", what: "The appraisal note to edit and sign.", icon: "file" },
  { kind: "note_pdf", name: "PDF note", what: "The same note, ready to print.", icon: "file" },
  { kind: "exceptions", name: "Exception report", what: "Everything still open or closed with a reason.", icon: "alert" },
  { kind: "audit", name: "Audit trail", what: "Who did what, and when.", icon: "history" },
];

const storeKey = (dealId: string) => `aura.outputs.${dealId}`;

function readStoredBuilds(dealId: string): Builds {
  try {
    const raw = window.localStorage.getItem(storeKey(dealId));
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? (parsed as Builds) : {};
  } catch {
    return {};
  }
}

function pickBuilds(result: OutputBuildResult | undefined): Builds {
  const out: Builds = {};
  for (const [k, v] of Object.entries(result?.builds ?? {})) {
    if (FILES.some((f) => f.kind === k) && v?.output_id) out[k as Kind] = v as Build;
  }
  return out;
}

type Live = { dealId: string; readiness: ReadinessResult | null; error: string | null; builds: Builds };
type Row = (typeof FILES)[number] & { build?: Build };

export function OutputsView() {
  const { actingUserId, actingUser, setApiMeta, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const { deal } = useDeal();
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";
  const dealId = deal?.id ?? "";

  const [live, setLive] = useState<Live | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const { progress } = useDealProgress(actingUserId, dealId);
  const fewAccepted = Boolean(progress && progress.facts > 0 && progress.factsAccepted * 2 < progress.facts);

  const fetchReadiness = useCallback(
    async (id: string): Promise<Pick<Live, "readiness" | "error">> => {
      const resp = await getDealReadiness(actingUserId, id);
      if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
      return resp.httpStatus === 200 && resp.envelope
        ? { readiness: resp.envelope.result, error: null }
        : { readiness: null, error: formatRouteError(resp.httpStatus, resp.errorMessage) };
    },
    [actingUserId, setApiMeta],
  );

  useEffect(() => {
    let alive = true;
    if (!dealId) return;
    Promise.all([fetchReadiness(dealId), listLatestDealOutputs(actingUserId, dealId)]).then(([r, listed]) => {
      if (!alive) return;
      const fromServer = listed.httpStatus === 200 ? pickBuilds(listed.envelope?.result as OutputBuildResult) : {};
      setLive({ dealId, builds: { ...readStoredBuilds(dealId), ...fromServer }, ...r });
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId, fetchReadiness]);

  const current = live && live.dealId === dealId ? live : null;
  const gates: GateRow[] = readGates(current?.readiness);
  const finalAllowed =
    isFinalDownloadAllowed(gates.map((g) => ({ name: g.name, status: g.closed ? "CLOSED" : "OPEN" }))) &&
    current?.readiness?.can_export_final === true;
  const openGates = gates.filter((g) => !g.closed);

  async function refreshWith(builds: Builds) {
    const r = await fetchReadiness(dealId);
    setLive({ dealId, builds, ...r });
  }

  async function handleBuild(kind: Kind | "all") {
    setBusy(`build:${kind}`);
    setMsg(null);
    const resp = await buildDealOutput(actingUserId, dealId, kind);
    if (resp.httpStatus === 200 && resp.envelope) {
      const merged = { ...(current?.builds ?? {}), ...pickBuilds(resp.envelope.result) };
      try {
        window.localStorage.setItem(storeKey(dealId), JSON.stringify(merged));
      } catch {
        // Storage blocked or full: the file ids stay in memory for this visit.
      }
      await refreshWith(merged);
      const built = Object.keys(pickBuilds(resp.envelope.result)).length;
      setMsg({ ok: true, text: kind === "all" ? `All ${built} draft files are ready. Download them below.` : "Draft built. Download it below." });
    } else {
      setMsg({ ok: false, text: plainError(formatRouteError(resp.httpStatus, resp.errorMessage)) });
    }
    setBusy(null);
  }

  async function handleDownload(kind: Kind, build: Build, final: boolean) {
    setBusy(`dl:${kind}`);
    setMsg(null);
    const dl = final ? await downloadOutputAsset(actingUserId, build.output_id, true) : await downloadDraftAsset(actingUserId, build.output_id);
    if (dl.blob) {
      saveBlob(dl.blob, `${deal?.name ?? "deal"}_${kind}_v${build.version}${final ? "_final" : "_draft"}`);
      setMsg({ ok: true, text: final ? "Final copy downloaded." : "Draft downloaded. It is marked as a draft for review." });
    } else {
      setMsg({ ok: false, text: plainError(formatRouteError(dl.httpStatus, dl.errorMessage)) });
    }
    setBusy(null);
  }

  const rows: Row[] = FILES.map((f) => ({ ...f, build: current?.builds[f.kind] }));
  const columns: Column<Row>[] = [
    {
      key: "file",
      label: "File",
      sortValue: (r) => r.name,
      render: (r) => (
        <span className="u-gap">
          <span className="x-ic hue-sky" aria-hidden="true">
            <Icon name={r.icon} size={16} />
          </span>
          <span className="x-row-t">
            <span className="x-row-title">{r.name}</span>
            <span className="x-row-meta">{r.what}</span>
          </span>
        </span>
      ),
    },
    {
      key: "state",
      label: "State",
      sortValue: (r) => (r.build ? 1 : 0),
      render: (r) => (r.build ? <Badge tone="ok">Ready · version {r.build.version}</Badge> : <Badge>Not built yet</Badge>),
    },
    {
      key: "actions",
      label: "Actions",
      render: (r) => (
        <span className="b-actions" onClick={(e) => e.stopPropagation()}>
          {r.build && (
            <button
              type="button"
              className="btn btn-sm btn-primary"
              aria-label={`Download draft ${r.name}`}
              disabled={!!busy}
              onClick={() => r.build && void handleDownload(r.kind, r.build, false)}
            >
              <Icon name="download" size={14} />
              Download draft
            </button>
          )}
          <button
            type="button"
            className={`btn btn-sm ${r.build ? "btn-ghost" : ""}`}
            aria-label={`Build draft ${r.name}`}
            disabled={!!busy || isReadOnlyAi}
            onClick={() => void handleBuild(r.kind)}
          >
            {busy === `build:${r.kind}` ? "Building…" : r.build ? "Rebuild" : "Build draft"}
          </button>
          {r.build && finalAllowed && (
            <button
              type="button"
              className="btn btn-sm btn-primary"
              aria-label={`Download final ${r.name}`}
              disabled={!!busy || isReadOnlyAi}
              onClick={() => r.build && void handleDownload(r.kind, r.build, true)}
            >
              Download final
            </button>
          )}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHead
        title="Download"
        sub="Build and download the Excel working, the note, the exception report and the audit trail."
        actions={
          <>
            {fixturesAllowed && (
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                aria-pressed={useSynthetic}
                aria-label="Toggle synthetic outputs"
                onClick={() => setSyntheticEnabled(!useSynthetic)}
              >
                {useSynthetic ? "Back to live data" : "Try example data"}
              </button>
            )}
            {deal && !useSynthetic && (
              <button type="button" className="btn btn-primary" disabled={!!busy || isReadOnlyAi} onClick={() => void handleBuild("all")}>
                <Icon name="layers" size={15} />
                {busy === "build:all" ? "Building…" : "Build all drafts"}
              </button>
            )}
          </>
        }
      />
      <ReadOnlyNote isReadOnlyAi={isReadOnlyAi} />
      {msg && <Alert tone={msg.ok ? "ok" : "crit"}>{msg.text}</Alert>}
      {deal && !useSynthetic && progress && fewAccepted && (
        <Alert tone="warn" title={`Only ${progress.factsAccepted} of ${progress.facts} facts are accepted`}>
          The files are built from accepted facts only. Every fact you have not accepted shows as Not available in the Excel and the note.{" "}
          <Link href="/evidence-map/">Review facts first</Link>, then build the drafts again.
        </Alert>
      )}

      {useSynthetic ? (
        <SyntheticOutputs />
      ) : !deal ? (
        <NoDeal what="build and download files" />
      ) : !current ? (
        <Loading>Checking what is ready…</Loading>
      ) : (
        <>
          <Card title="Files" icon="download" hue="sky">
            <DataTable
              label="Output files table"
              rows={rows}
              columns={columns}
              rowKey={(r) => r.kind}
              searchPlaceholder="Search files"
              renderDetail={(r) =>
                r.build ? (
                  <div className="dp">
                    <div className="dp-b">
                      <OutputMeta actingUserId={actingUserId} outputId={r.build.output_id} />
                    </div>
                  </div>
                ) : (
                  <p className="u-mb0 muted">Not built yet. Press Build draft to make it.</p>
                )
              }
            />
          </Card>

          <Card
            title="Ready for the final copy?"
            icon="lock"
            hue="amber"
            extra={
              <StatStrip
                label="Readiness"
                items={[{ label: `of ${gates.length} done`, value: gates.length - openGates.length, tone: openGates.length ? "attn" : "ok", icon: openGates.length ? "clock" : "check" }]}
              />
            }
            pad
          >
            {current.error && <Alert title="Readiness could not load.">{plainError(current.error)}</Alert>}
            <ul className="b-gates" aria-label="Readiness gates">
              {gates.map((g) => (
                <li key={g.name}>
                  {g.closed ? <span className="pill pill-ok">Done</span> : <span className="pill pill-warn">Open</span>}
                  <span className="grow">
                    <span className="u-strong">{plainGateName(g.name)}</span>
                    {!g.closed && g.blockers.length > 0 && <span className="muted">{g.blockers.map(plainBlocker).join(" ")}</span>}
                  </span>
                </li>
              ))}
            </ul>
            {!finalAllowed && (
              <p className="b-lock" aria-live="polite">
                <Icon name="lock" size={14} />
                The final copy unlocks when every item is done. Until then, files carry a &ldquo;DRAFT&rdquo; mark.
              </p>
            )}
          </Card>

          <Card title="Sign-offs" icon="checks" hue="purple" pad>
            <p className="muted small u-mt0">The maker sends the draft, the checker signs it, and the approver approves it. One person cannot do two of these.</p>
            <SignOff actingUserId={actingUserId} dealId={dealId} isReadOnlyAi={isReadOnlyAi} onDone={() => void refreshWith(current.builds)} />
          </Card>
        </>
      )}
    </div>
  );
}

type MetaState = { id: string; data: OutputBuildResult | null; error: string | null };

function OutputMeta({ actingUserId, outputId }: { actingUserId: string; outputId: string }) {
  const [meta, setMeta] = useState<MetaState | null>(null);
  useEffect(() => {
    let alive = true;
    getOutputMetadata(actingUserId, outputId).then((resp) => {
      if (!alive) return;
      setMeta(
        resp.httpStatus === 200 && resp.envelope
          ? { id: outputId, data: resp.envelope.result, error: null }
          : { id: outputId, data: null, error: formatRouteError(resp.httpStatus, resp.errorMessage) },
      );
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, outputId]);

  if (!meta || meta.id !== outputId) return <Loading>Loading file details…</Loading>;
  if (meta.error) return <Alert>{plainError(meta.error)}</Alert>;
  const d = meta.data;
  return (
    <FactTiles
      items={[
        { icon: "layers", hue: "violet", label: "Version", value: String(d?.version ?? "Not available") },
        { icon: "check", hue: "teal", label: "Excel and note agree", value: d?.cross_check_status === "PASS" ? "Yes, cross-check passed" : d?.cross_check_status ?? "Not checked" },
        { icon: "shield", hue: "sky", label: "Fingerprint (SHA-256)", value: d?.sha256 ? `${d.sha256.slice(0, 16)}…` : "Not available" },
        { icon: "lock", hue: "amber", label: "Final copy", value: d?.can_export_final ? "Allowed" : "Locked until every item is done" },
      ]}
    />
  );
}

type SignOffProps = { actingUserId: string; dealId: string; isReadOnlyAi: boolean; onDone: () => void };

function SignOff({ actingUserId, dealId, isReadOnlyAi, onDone }: SignOffProps) {
  const [role, setRole] = useState<"MAKER" | "CHECKER" | "APPROVER">("MAKER");
  const [decision, setDecision] = useState<"APPROVED" | "REJECTED">("APPROVED");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (comment.trim().length < 5) {
      setResult({ ok: false, text: "Please write a short comment (at least 5 characters)." });
      return;
    }
    setBusy(true);
    const resp = await recordDealReview(actingUserId, dealId, { role, decision, comment: comment.trim() });
    setBusy(false);
    if (resp.httpStatus === 200 || resp.httpStatus === 201) {
      setResult({ ok: true, text: `Sign-off recorded as ${role.toLowerCase()}.` });
      setComment("");
      onDone();
    } else {
      setResult({ ok: false, text: plainError(formatRouteError(resp.httpStatus, resp.errorMessage)) });
    }
  }

  return (
    <form className="b-resolve" onSubmit={handleSubmit} aria-label="Record sign-off">
      <div className="x-field">
        <label htmlFor="so-role">Signing as</label>
        <select id="so-role" value={role} onChange={(e) => setRole(e.target.value as typeof role)}>
          <option value="MAKER">Maker</option>
          <option value="CHECKER">Checker</option>
          <option value="APPROVER">Approver</option>
        </select>
      </div>
      <div className="x-field">
        <label htmlFor="so-dec">Decision</label>
        <select id="so-dec" value={decision} onChange={(e) => setDecision(e.target.value as typeof decision)}>
          <option value="APPROVED">Approve the draft</option>
          <option value="REJECTED">Send back</option>
        </select>
      </div>
      <div className="x-field">
        <label htmlFor="so-comment">Comment</label>
        <textarea id="so-comment" value={comment} onChange={(e) => setComment(e.target.value)} placeholder="What you checked." />
      </div>
      {result && <Alert tone={result.ok ? "ok" : "crit"}>{result.text}</Alert>}
      <div className="x-form-actions">
        <button type="submit" className="btn btn-primary" disabled={busy || isReadOnlyAi}>
          {busy ? "Saving…" : "Record sign-off"}
        </button>
        {isReadOnlyAi && <span className="muted">The AI account can only read. It never approves.</span>}
      </div>
    </form>
  );
}

const NOTE_PILL_BY_LABEL: Record<NoteFieldLabel, string> = {
  Fact: "pill pill-ok",
  Calculated: "pill pill-accent",
  Reviewer: "pill pill-neutral",
  "AI-draft": "pill pill-warn",
};

function NotePreviewCard() {
  return (
    <Card title="Note preview (example)" icon="file" hue="purple" pad className="u-mt">
      <p className="muted">
        Every line in the appraisal note carries one of four labels so a reader always knows its source. This is an example layout.
      </p>
      <div className="u-gap u-mb" role="region" aria-label="Note field label legend">
        {NOTE_LABEL_LEGEND.map((item) => (
          <span key={item.label} title={item.meaning}>
            <span className={item.pillClass}>{item.label}</span>{" "}
            <span className="muted">{item.meaning}</span>
          </span>
        ))}
      </div>
      <div className="table-wrap">
        <table className="data-table" aria-label="Note preview fields">
          <thead>
            <tr>
              <th scope="col">Section</th>
              <th scope="col">Field</th>
              <th scope="col">Label</th>
              <th scope="col">Value</th>
              <th scope="col">Source</th>
            </tr>
          </thead>
          <tbody>
            {SYNTHETIC_NOTE_PREVIEW.map((row) => (
              <tr key={`${row.section}-${row.field}`}>
                <td>{row.section}</td>
                <td className="u-strong">{row.field}</td>
                <td>
                  <span className={NOTE_PILL_BY_LABEL[row.label]}>{row.label}</span>
                </td>
                <td>{row.value}</td>
                <td className="muted">{row.citation ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function SyntheticOutputs() {
  return (
    <>
      <Card title="SYNTHETIC example files" icon="download" hue="amber" pad>
        <Alert tone="warn" title="SYNTHETIC example data.">
          These rows are made up to show the layout. They are not real files.
        </Alert>
        <ul className="b-gates" aria-label="Synthetic outputs">
          {SYNTHETIC_OUTPUTS.map((o) => (
            <li key={o.id}>
              <span className="pill pill-warn">SYNTHETIC</span>
              <span className="u-strong">{o.title}</span>
              <span className="muted">
                {o.version} · {shortDate(o.builtAt)} · cross-check {o.crossCheckStatus}
              </span>
            </li>
          ))}
        </ul>
      </Card>
      <NotePreviewCard />
    </>
  );
}
