"use client";

/** Home upload panel: drop the offer document (PDF), it uploads to the current deal and reading starts. */
import Link from "next/link";
import { useEffect, useState, type ChangeEvent, type DragEvent } from "react";
import { extractDocument, fetchApi, formatRouteError, uploadDealDocument } from "../../lib/api";
import { useDeal } from "../../lib/deal-context";
import { plainJobStatus } from "../../lib/plain-words";
import { useRole } from "../../lib/role-context";
import { validateUploadFile } from "../../lib/upload-validation";
import { Icon } from "../icons";
import { Alert, Badge, Card, Progress, plainError } from "../x";

interface JobState {
  job_id: string;
  status: string;
  progress_pct?: number;
  error_message?: string | null;
}

const POLL_MS = 2000;

export function UploadPanel({ onFinished }: { onFinished?: () => void } = {}) {
  const { actingUserId, actingUser } = useRole();
  const { deal } = useDeal();
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [job, setJob] = useState<JobState | null>(null);

  const running = !!job && !["DONE", "FAILED"].includes(job.status.toUpperCase());
  useEffect(() => {
    if (!job || !running) return;
    const t = window.setTimeout(async () => {
      const resp = await fetchApi<JobState>(`/api/v1/jobs/${encodeURIComponent(job.job_id)}`, { actingUser: actingUserId });
      if (resp.httpStatus === 200 && resp.envelope) {
        setJob(resp.envelope.result);
        if (resp.envelope.result.status.toUpperCase() === "DONE") onFinished?.();
      } else setError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
    }, POLL_MS);
    return () => window.clearTimeout(t);
  }, [job, running, actingUserId, onFinished]);

  async function send(file: File) {
    if (!deal) return;
    const check = validateUploadFile(file);
    if (!check.ok) {
      setError(check.error);
      return;
    }
    setBusy(true);
    setError(null);
    setJob(null);
    setFileName(file.name);
    const up = await uploadDealDocument(actingUserId, deal.id, file, { docType: "RHP", confidentiality: "PUBLIC", licenceNote: "Public regulatory filing" });
    const docId = up.envelope?.result.document_id || up.envelope?.result.doc_id;
    if ((up.httpStatus !== 200 && up.httpStatus !== 201) || !docId) {
      setBusy(false);
      setError(plainError(formatRouteError(up.httpStatus, up.errorMessage)));
      return;
    }
    const ex = await extractDocument(actingUserId, docId);
    setBusy(false);
    if ((ex.httpStatus === 200 || ex.httpStatus === 202) && ex.envelope) setJob(ex.envelope.result);
    else setError(plainError(formatRouteError(ex.httpStatus, ex.errorMessage)));
  }

  const onPick = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (f) void send(f);
  };
  const onDrop = (e: DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) void send(f);
  };

  const status = job ? plainJobStatus(job.status) : null;
  return (
    <Card title="Upload the IPO document" icon="upload" hue="violet" pad>
      {!deal ? (
        <p className="muted u-mb0">
          Pick or start a deal first, then drop its offer document (RHP) here. <Link href="/deals/">Go to deals</Link>
        </p>
      ) : (
        <>
          <label
            className={`up-drop ${over ? "over" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={onDrop}
          >
            <span className="x-ic">
              <Icon name="upload" size={20} />
            </span>
            <span>
              <b>{busy ? "Uploading…" : "Drop the PDF here, or click to choose"}</b>
              <small>Offer document (RHP) for {deal.name}. PDF only, up to 50 MB.</small>
            </span>
            <input type="file" accept="application/pdf,.pdf" onChange={onPick} disabled={busy || isReadOnlyAi} aria-label="Choose the offer document PDF" />
          </label>
          {isReadOnlyAi && <p className="muted u-mt">The AI account can only read. Switch to a person to upload.</p>}
          {error && <Alert title="Upload problem">{error}</Alert>}
          {job && status && (
            <div className="u-mt">
              <div className="u-gap">
                <span className="u-strong ellipsis">{fileName}</span>
                <Badge tone={status.tone}>{status.word}</Badge>
                <span className="grow" />
                {!running && job.status.toUpperCase() === "DONE" && (
                  <Link href="/evidence-map/" className="btn btn-sm btn-primary">
                    Review the facts
                  </Link>
                )}
              </div>
              <div className="u-mt">
                <Progress pct={job.progress_pct ?? (running ? 0 : 100)} busy={running && !job.progress_pct} label="Reading progress" />
              </div>
              {job.error_message && <Alert title="Reading stopped">{job.error_message}</Alert>}
            </div>
          )}
        </>
      )}
    </Card>
  );
}
