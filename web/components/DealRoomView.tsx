"use client";

/** Step 1, "Upload document": add the offer document to the current deal, read it, and see what was found. */
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  extractDocument,
  fetchApi,
  formatRouteError,
  getDocumentExtraction,
  listDealDocuments,
  uploadDealDocument,
  type ExtractJobResult,
  type VaultDocumentRecord,
} from "../lib/api";
import { useDeal } from "../lib/deal-context";
import { plainJobStatus } from "../lib/plain-words";
import { useRole } from "../lib/role-context";
import { SYNTHETIC_DOCUMENTS } from "../lib/synthetic-fixtures";
import { MAX_UPLOAD_MB, validateUploadFile } from "../lib/upload-validation";
import { DOC_TYPES, docTypeLabel, isAiRole } from "./facts/labels";
import { Icon } from "./icons";
import { DataTable, type Column } from "./table";
import { Alert, Badge, Card, Empty, Facts, Loading, NextStep, PageHead, Progress, StepBar, plainError } from "./x";

interface JobStatusResult {
  job_id: string;
  deal_id: string | null;
  event_type: string;
  handler: string;
  status: string;
  attempts: number;
  progress_pct: number;
  error_message: string | null;
  updated_at: string;
}

interface MandatoryWarning {
  field_key: string;
  bank_field?: string;
  severity?: string;
  message?: string;
}

type ExtractionInfo = ExtractJobResult & { mandatory_warnings?: MandatoryWarning[] };
type AnyJob = JobStatusResult | ExtractJobResult;

const POLL_MS = 1500;
const docIdOf = (d: VaultDocumentRecord): string => d.doc_id ?? d.document_id ?? d.sha256;
const isFinished = (status?: string) => ["DONE", "FAILED", "SUCCEEDED", "COMPLETED", "ERROR"].includes((status || "").toUpperCase());

function summaryText(info: ExtractionInfo | undefined, key: string): string {
  const v = info?.summary?.[key];
  return typeof v === "number" || typeof v === "string" ? String(v) : "Not available";
}

export function DealRoomView() {
  const { actingUserId, actingUser, setApiMeta, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const { deal } = useDeal();
  const useSynthetic = fixturesAllowed && syntheticEnabled;
  const isReadOnlyAi = isAiRole(actingUser?.role);
  const dealId = deal?.id ?? "";
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [docType, setDocType] = useState("RHP");
  const [confidentiality, setConfidentiality] = useState("PUBLIC");
  const [licenceNote, setLicenceNote] = useState("Public regulatory filing");
  const [docs, setDocs] = useState<VaultDocumentRecord[]>([]);
  const [docsFor, setDocsFor] = useState("");
  const [docsError, setDocsError] = useState<string | null>(null);
  const [reloads, setReloads] = useState(0);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [extractions, setExtractions] = useState<Record<string, ExtractionInfo>>({});
  const [extractError, setExtractError] = useState<string | null>(null);
  const [activeJob, setActiveJob] = useState<{ docId: string; job: AnyJob } | null>(null);

  // Check one reading job by its id (advanced)
  const [jobIdInput, setJobIdInput] = useState("");
  const [jobLoading, setJobLoading] = useState(false);
  const [jobError, setJobError] = useState<string | null>(null);
  const [jobData, setJobData] = useState<JobStatusResult | null>(null);

  const docsLoading = Boolean(dealId) && docsFor !== `${dealId}:${reloads}`;

  const loadExtraction = useCallback(
    async (docId: string) => {
      const resp = await getDocumentExtraction(actingUserId, docId);
      if (resp.httpStatus === 200 && resp.envelope) {
        const info = resp.envelope.result as ExtractionInfo;
        setExtractions((prev) => ({ ...prev, [docId]: info }));
      }
    },
    [actingUserId],
  );

  // Load the deal's documents, and how far each was read, whenever the deal changes.
  useEffect(() => {
    if (!dealId) return;
    let alive = true;
    const tag = `${dealId}:${reloads}`;
    void listDealDocuments(actingUserId, dealId).then((resp) => {
      if (!alive) return;
      if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
      if (resp.httpStatus === 200 && resp.envelope) {
        const items = resp.envelope.result.items ?? [];
        setDocs(items);
        setDocsError(null);
        items.forEach((d) => void loadExtraction(docIdOf(d)));
      } else {
        setDocs([]);
        setDocsError(formatRouteError(resp.httpStatus, resp.errorMessage));
      }
      setDocsFor(tag);
    });
    return () => {
      alive = false;
    };
  }, [actingUserId, dealId, reloads, setApiMeta, loadExtraction]);

  // Follow the reading job until it finishes.
  const activeJobId = activeJob?.job.job_id;
  const activeDocId = activeJob?.docId;
  const activeDone = isFinished(activeJob?.job.status);
  useEffect(() => {
    if (!activeJobId || !activeDocId || activeDone) return;
    const timer = window.setInterval(() => {
      void fetchApi<JobStatusResult>(`/api/v1/jobs/${encodeURIComponent(activeJobId)}`, { actingUser: actingUserId }).then((resp) => {
        if (resp.httpStatus !== 200 || !resp.envelope) {
          setExtractError(formatRouteError(resp.httpStatus, resp.errorMessage));
          return;
        }
        const job = resp.envelope.result;
        setActiveJob({ docId: activeDocId, job });
        if (isFinished(job.status)) void loadExtraction(activeDocId);
      });
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [activeJobId, activeDocId, activeDone, actingUserId, loadExtraction]);

  function pickFile(file: File | null) {
    setUploadError(null);
    setUploadSuccess(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const validation = validateUploadFile(file, MAX_UPLOAD_MB);
    if (!validation.ok) {
      setSelectedFile(null);
      setUploadError(validation.error);
      return;
    }
    setSelectedFile(file);
  }

  function onDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragOver(false);
    pickFile(e.dataTransfer.files?.[0] ?? null);
  }

  async function startReading(docId: string) {
    setExtractError(null);
    const resp = await extractDocument(actingUserId, docId);
    if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
    if ((resp.httpStatus === 200 || resp.httpStatus === 202) && resp.envelope) {
      setActiveJob({ docId, job: resp.envelope.result });
      setJobIdInput(resp.envelope.result.job_id);
      if (isFinished(resp.envelope.result.status)) void loadExtraction(docId);
    } else {
      setExtractError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
  }

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    setUploadError(null);
    setUploadSuccess(null);
    if (!dealId) return;
    if (!selectedFile) {
      setUploadError("Choose a PDF file first.");
      return;
    }
    const validation = validateUploadFile(selectedFile, MAX_UPLOAD_MB);
    if (!validation.ok) {
      setUploadError(validation.error);
      return;
    }
    setUploadLoading(true);
    const resp = await uploadDealDocument(actingUserId, dealId, selectedFile, {
      docType: docType || undefined,
      confidentiality,
      licenceNote,
    });
    if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
    if ((resp.httpStatus === 200 || resp.httpStatus === 201) && resp.envelope) {
      const rec = resp.envelope.result;
      const docKey = docIdOf(rec);
      setUploadSuccess(
        rec.duplicate
          ? `${rec.filename} was already added. Reading it again.`
          : `${rec.filename} added (${rec.page_count} pages). Reading it now.`,
      );
      setDocs((prev) => [rec, ...prev.filter((d) => docIdOf(d) !== docKey)]);
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await startReading(docKey);
    } else {
      setUploadError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
    setUploadLoading(false);
  }

  async function handleJobLookup(e: FormEvent) {
    e.preventDefault();
    const id = jobIdInput.trim();
    if (!id) {
      setJobError("Enter a job id.");
      return;
    }
    setJobLoading(true);
    setJobError(null);
    const resp = await fetchApi<JobStatusResult>(`/api/v1/jobs/${encodeURIComponent(id)}`, { actingUser: actingUserId });
    if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
    if (resp.envelope && resp.httpStatus === 200) {
      setJobData(resp.envelope.result);
    } else {
      setJobData(null);
      setJobError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
    setJobLoading(false);
  }

  const statusOf = (d: VaultDocumentRecord): AnyJob | undefined =>
    activeJob?.docId === docIdOf(d) ? activeJob.job : extractions[docIdOf(d)];

  const columns: Column<VaultDocumentRecord>[] = [
    { key: "file", label: "File", render: (d) => <span className="u-strong">{d.filename}</span>, sortValue: (d) => d.filename },
    { key: "type", label: "Type", render: (d) => docTypeLabel(d.doc_type), sortValue: (d) => docTypeLabel(d.doc_type) },
    { key: "pages", label: "Pages", num: true, render: (d) => d.page_count, sortValue: (d) => d.page_count },
    {
      key: "status",
      label: "Reading",
      render: (d) => {
        const info = statusOf(d);
        const s = plainJobStatus(info?.status);
        return info ? <Badge tone={s.tone}>{s.word}</Badge> : <Badge>Not read yet</Badge>;
      },
      sortValue: (d) => statusOf(d)?.status ?? "",
    },
    {
      key: "facts",
      label: "Facts found",
      num: true,
      render: (d) => summaryText(extractions[docIdOf(d)], "candidates"),
      sortValue: (d) => summaryText(extractions[docIdOf(d)], "candidates"),
    },
  ];

  const header = (
    <>
      <PageHead
        title="Upload document"
        sub="Add the IPO offer document (RHP). Aura reads every page and finds the facts, each with its page."
        actions={
          fixturesAllowed && (
            <button
              type="button"
              className="btn btn-sm"
              aria-pressed={syntheticEnabled}
              aria-label="Toggle synthetic document example"
              onClick={() => setSyntheticEnabled(!syntheticEnabled)}
            >
              {syntheticEnabled ? "Hide SYNTHETIC example" : "Show SYNTHETIC example"}
            </button>
          )
        }
      />
      <StepBar current={1} />
    </>
  );

  if (useSynthetic) {
    return (
      <div>
        {header}
        <div className="synthetic-banner" role="note">
          <b>SYNTHETIC example.</b> Made-up documents to show the layout. Nothing here is a real filing.
        </div>
        <Card title="Documents (SYNTHETIC)" icon="file" hue="violet" total={SYNTHETIC_DOCUMENTS.length} className="u-mt">
          <ul className="x-rows">
            {SYNTHETIC_DOCUMENTS.map((d) => (
              <li key={d.id} className="x-row">
                <span className="x-ic">
                  <Icon name="file" size={16} />
                </span>
                <span className="x-row-t">
                  <span className="x-row-title">{d.title}</span>
                  <span className="x-row-meta">
                    {d.docType} · {d.licenceNote}
                  </span>
                </span>
                <Badge tone={d.missingMandatory ? "crit" : "ok"}>{d.missingMandatory ? "Missing" : "Added"}</Badge>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    );
  }

  if (!deal) {
    return (
      <div>
        {header}
        <Card title="Choose a deal first" icon="folder" hue="purple">
          <Empty title="No deal is selected" icon="folder" action={<Link href="/deals/" className="btn btn-primary">Go to deals</Link>}>
            Pick a deal, or create a new one, then come back here to add its offer document.
          </Empty>
        </Card>
      </div>
    );
  }

  const job = activeJob?.job;
  const jobWord = plainJobStatus(job?.status);
  const doneInfo = activeJob ? extractions[activeJob.docId] : undefined;
  const anyRead = Object.values(extractions).some((x) => isFinished(x.status));
  const jobPct = typeof job?.progress_pct === "number" ? job.progress_pct : 0;

  return (
    <div>
      {header}
      {anyRead ? (
        <NextStep href="/evidence-map/" label="Review facts">
          The document has been read. Check the facts it found.
        </NextStep>
      ) : (
        <NextStep>Drop the RHP below. A long document takes about a minute to read.</NextStep>
      )}

      <Card title="Add a document" icon="upload" hue="purple" pad>
        <form onSubmit={(e) => void handleUpload(e)} aria-label="Upload a document">
          <label
            className={`up-drop ${dragOver ? "over" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={onDrop}
          >
            <span className="x-ic">
              <Icon name="upload" size={20} />
            </span>
            <span>
              <b>{selectedFile ? selectedFile.name : "Drop the PDF here, or click to choose"}</b>
              <small>PDF only, up to {MAX_UPLOAD_MB} MB. Public filings only.</small>
            </span>
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              aria-label="Choose a PDF document"
              onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
            />
          </label>

          <details className="sa-more">
            <summary>More options</summary>
            <div className="x-form u-mt">
              <div className="x-field">
                <label htmlFor="ul-doc-type">Document type</label>
                <select id="ul-doc-type" value={docType} onChange={(e) => setDocType(e.target.value)}>
                  {DOC_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="x-field">
                <label htmlFor="ul-conf">Who may see it</label>
                <select id="ul-conf" value={confidentiality} onChange={(e) => setConfidentiality(e.target.value)}>
                  <option value="PUBLIC">Public</option>
                  <option value="INTERNAL">Internal</option>
                  <option value="CONFIDENTIAL">Confidential</option>
                  <option value="RESTRICTED">Restricted</option>
                </select>
              </div>
              <div className="x-field">
                <label htmlFor="ul-licence">Source note</label>
                <input id="ul-licence" type="text" value={licenceNote} onChange={(e) => setLicenceNote(e.target.value)} />
              </div>
            </div>
          </details>

          <div className="u-gap u-mt">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={uploadLoading || !selectedFile || isReadOnlyAi}
              aria-label="Upload and read the document"
            >
              <Icon name="upload" size={16} />
              {uploadLoading ? "Uploading…" : "Upload and read"}
            </button>
            {isReadOnlyAi && <span className="muted">The AI account can only read. Switch role to upload.</span>}
          </div>
        </form>

        {uploadError && <Alert title="Could not add the file">{plainError(uploadError)}</Alert>}
        {uploadSuccess && <Alert tone="ok">{uploadSuccess}</Alert>}
        {extractError && <Alert title="Could not read the file">{plainError(extractError)}</Alert>}

        {job && (
          <div className="sa-progress" aria-live="polite">
            <div className="u-gap">
              <b>Reading the document</b>
              <Badge tone={jobWord.tone}>{jobWord.word}</Badge>
              <span className="muted u-right">{jobPct}%</span>
            </div>
            <Progress pct={jobPct} label="Reading progress" />
            {job.error_message && <Alert title="Reading stopped">{plainError(job.error_message)}</Alert>}
            {isFinished(job.status) && doneInfo && (
              <p className="muted u-mt u-mb0">
                Read {summaryText(doneInfo, "pdf_pages")} pages and found {summaryText(doneInfo, "candidates")} facts.
                {doneInfo.mandatory_warnings && doneInfo.mandatory_warnings.length > 0 && (
                  <> {doneInfo.mandatory_warnings.length} key facts were not found. Open the document below to see them.</>
                )}
              </p>
            )}
          </div>
        )}
      </Card>

      <Card
        title="Documents in this deal"
        icon="file"
        hue="sky"
        total={docs.length}
        extra={
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setReloads((n) => n + 1)} aria-label="Refresh documents">
            <Icon name="refresh" size={14} />
            Refresh
          </button>
        }
      >
        {docsLoading && <Loading>Loading documents…</Loading>}
        {docsError && (
          <div className="x-card-b pad">
            <Alert title="Could not load documents">{plainError(docsError)}</Alert>
          </div>
        )}
        {!docsLoading && !docsError && docs.length === 0 && (
          <Empty title="No documents yet" icon="upload">
            Add the RHP above to get started.
          </Empty>
        )}
        {!docsLoading && docs.length > 0 && (
          <DataTable
            rows={docs}
            columns={columns}
            rowKey={docIdOf}
            label="Documents in this deal"
            searchPlaceholder="Search documents"
            renderDetail={(d) => (
              <DocumentDetail
                doc={d}
                info={extractions[docIdOf(d)]}
                busy={activeJob?.docId === docIdOf(d) && !isFinished(activeJob.job.status)}
                readOnly={isReadOnlyAi}
                onRead={() => void startReading(docIdOf(d))}
                onCheck={() => void loadExtraction(docIdOf(d))}
              />
            )}
          />
        )}
      </Card>

      <details className="sa-more x-card">
        <summary className="x-card-h">Advanced: check a reading job by its id</summary>
        <div className="x-card-b pad">
          <form onSubmit={(e) => void handleJobLookup(e)} className="inline-form" aria-label="Check a job">
            <label htmlFor="job-id-input" className="sr-only">
              Job id
            </label>
            <input id="job-id-input" type="text" className="text-input" placeholder="Job id" value={jobIdInput} onChange={(e) => setJobIdInput(e.target.value)} />
            <button type="submit" className="btn" disabled={jobLoading}>
              {jobLoading ? "Checking…" : "Check job"}
            </button>
          </form>
          {jobLoading && <Loading>Checking the job…</Loading>}
          {jobError && <Alert title="Could not check the job">{plainError(jobError)}</Alert>}
          {!jobLoading && !jobError && !jobData && <p className="muted u-mt u-mb0">No job queried yet.</p>}
          {jobData && (
            <div className="u-mt">
              <Facts
                items={[
                  ["Status", <Badge key="s" tone={plainJobStatus(jobData.status).tone}>{plainJobStatus(jobData.status).word}</Badge>],
                  ["Progress", `${jobData.progress_pct}%`],
                  ["Tries", String(jobData.attempts)],
                  ["Last update", jobData.updated_at],
                  ["Problem", jobData.error_message ?? "None"],
                ]}
              />
            </div>
          )}
        </div>
      </details>
    </div>
  );
}

function DocumentDetail({
  doc,
  info,
  busy,
  readOnly,
  onRead,
  onCheck,
}: {
  doc: VaultDocumentRecord;
  info: ExtractionInfo | undefined;
  busy: boolean;
  readOnly: boolean;
  onRead: () => void;
  onCheck: () => void;
}) {
  const warnings = info?.mandatory_warnings ?? [];
  return (
    <div className="row-detail">
      <Facts
        items={[
          ["Type", docTypeLabel(doc.doc_type)],
          ["Pages", String(doc.page_count)],
          ["Who may see it", doc.confidentiality],
          ["Source note", doc.licence_note || "Not given"],
          ["Added by", doc.uploaded_by || "Not recorded"],
          ["File fingerprint", <code key="sha">{doc.sha256.slice(0, 16)}…</code>],
          ["Pages read", summaryText(info, "pdf_pages")],
          ["Facts found", summaryText(info, "candidates")],
        ]}
      />
      {warnings.length > 0 && (
        <div className="u-mt">
          <b>Key facts not found ({warnings.length})</b>
          <ul className="sa-warn">
            {warnings.slice(0, 12).map((w) => (
              <li key={w.field_key}>
                <Badge tone={w.severity === "CRITICAL" ? "crit" : "attn"}>{w.severity === "CRITICAL" ? "Must have" : "Should have"}</Badge>
                <span>{w.bank_field || w.field_key}</span>
              </li>
            ))}
          </ul>
          {warnings.length > 12 && <p className="muted">And {warnings.length - 12} more. See Things to fix.</p>}
        </div>
      )}
      <div className="u-gap u-mt">
        <button type="button" className="btn btn-sm" onClick={onRead} disabled={busy || readOnly} aria-label={`Read ${doc.filename} again`}>
          <Icon name="refresh" size={14} />
          {busy ? "Reading…" : info ? "Read again" : "Read now"}
        </button>
        <button type="button" className="btn btn-sm btn-ghost" onClick={onCheck} aria-label={`Check reading status of ${doc.filename}`}>
          Check status
        </button>
        <Link href="/evidence-map/" className="btn btn-sm btn-ghost">
          See its facts
        </Link>
      </div>
    </div>
  );
}
