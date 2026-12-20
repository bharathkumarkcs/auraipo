"use client";

/** Start a new deal: name, company, board. The new deal becomes the current deal. */
import { useState, type FormEvent } from "react";
import { createDeal, formatRouteError, type DealRecord } from "../../lib/api";
import { useDeal } from "../../lib/deal-context";
import { useRole } from "../../lib/role-context";
import { Alert, plainError } from "../x";

export function NewDealForm({ onCreated, onCancel }: { onCreated?: (deal: DealRecord) => void; onCancel?: () => void }) {
  const { actingUserId, actingUser, setApiMeta } = useRole();
  const { setDeal } = useDeal();
  const isReadOnlyAi = actingUser?.role === "AI_ACTOR" || actingUser?.role === "AI";
  const [name, setName] = useState("");
  const [issuer, setIssuer] = useState("");
  const [board, setBoard] = useState<"MAINBOARD" | "SME">("MAINBOARD");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim() || !issuer.trim()) {
      setError("Please fill in the deal name and the company name.");
      return;
    }
    setBusy(true);
    setError(null);
    const resp = await createDeal(actingUserId, { name: name.trim(), issuer: issuer.trim(), board });
    if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
    setBusy(false);
    if ((resp.httpStatus === 200 || resp.httpStatus === 201) && resp.envelope) {
      const created = resp.envelope.result;
      setDeal({ id: created.deal_id, name: created.name });
      setName("");
      setIssuer("");
      onCreated?.(created);
    } else {
      setError(plainError(formatRouteError(resp.httpStatus, resp.errorMessage)));
    }
  }

  return (
    <form className="x-form" onSubmit={submit} aria-label="Create new deal">
      <div className="x-field">
        <label htmlFor="new-deal-name">Deal name</label>
        <input id="new-deal-name" type="text" placeholder="e.g. Example Ltd IPO" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="x-field">
        <label htmlFor="new-deal-issuer">Company name</label>
        <input
          id="new-deal-issuer"
          type="text"
          placeholder="e.g. Tonbo Imaging India Limited"
          value={issuer}
          onChange={(e) => setIssuer(e.target.value)}
        />
      </div>
      <div className="x-field">
        <label htmlFor="new-deal-board">Template</label>
        <select id="new-deal-board" value={board} onChange={(e) => setBoard(e.target.value as "MAINBOARD" | "SME")} aria-label="Select IPO template and board">
          <option value="MAINBOARD">Main board IPO</option>
          <option value="SME">SME IPO</option>
        </select>
      </div>
      <div className="x-form-actions">
        <button type="submit" className="btn btn-primary" disabled={busy || isReadOnlyAi} aria-label="Create deal">
          {busy ? "Creating…" : "Create deal"}
        </button>
        {onCancel && (
          <button type="button" className="btn btn-ghost" onClick={onCancel}>
            Cancel
          </button>
        )}
        {isReadOnlyAi && <span className="muted">The AI account can only read. Switch to a person to create deals.</span>}
      </div>
      {error && (
        <div className="x-field wide">
          <Alert title="Could not create the deal">{error}</Alert>
        </div>
      )}
    </form>
  );
}
