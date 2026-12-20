"use client";

/** The bank's own figures for the public regulation checks. A person types them with an as-on date;
 *  each save is a new dated record in the audit trail. Nothing here is filled in by default or by the AI. */
import { useEffect, useState, type FormEvent } from "react";
import { formatRouteError, getBankFigures, saveBankFigures, type BankFigureItem } from "../../lib/api";
import { Alert, Loading, plainError } from "../x";

const PERCENT_PATTERN = /^\d{1,3}(\.\d{1,6})?$/;

export function isValidPercent(text: string): boolean {
  if (!PERCENT_PATTERN.test(text)) return false;
  const [whole, frac = ""] = text.split(".");
  return Number(whole) < 100 || (whole === "100" && /^0*$/.test(frac));
}

/** Give it `key={`${dealId}:${actingUserId}`}` so another deal or user starts from a clean form. */
export function BankFiguresPanel({
  dealId,
  actingUserId,
  isReadOnlyAi,
  onSaved,
}: {
  dealId: string;
  actingUserId: string;
  isReadOnlyAi: boolean;
  onSaved: () => void;
}) {
  const [items, setItems] = useState<BankFigureItem[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [asOn, setAsOn] = useState("");
  const [note, setNote] = useState("");
  const [enteredBy, setEnteredBy] = useState<string | null>(null);
  const [loadedFor, setLoadedFor] = useState("");
  const [reloads, setReloads] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!dealId) return;
    let cancelled = false;
    void getBankFigures(actingUserId, dealId).then((resp) => {
      if (cancelled) return;
      if (resp.httpStatus === 200 && resp.envelope) {
        const result = resp.envelope.result;
        setItems(result.figures);
        setValues(Object.fromEntries(result.figures.map((f) => [f.key, f.value ?? ""])));
        setAsOn(result.as_on_date ?? "");
        setEnteredBy(result.entered_by);
        setError(null);
      } else {
        setError(formatRouteError(resp.httpStatus, resp.errorMessage));
      }
      setLoadedFor(`${dealId}:${reloads}`);
    });
    return () => {
      cancelled = true;
    };
  }, [actingUserId, dealId, reloads]);

  const entered = Object.entries(values).filter(([, v]) => v.trim() !== "");
  const allValid = entered.every(([, v]) => isValidPercent(v.trim()));
  const canSave = !isReadOnlyAi && !saving && asOn !== "" && entered.length > 0 && allValid;

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setSaved(null);
    setSaving(true);
    const resp = await saveBankFigures(actingUserId, dealId, {
      as_on_date: asOn,
      figures: Object.fromEntries(entered.map(([k, v]) => [k, v.trim()])),
      note: note.trim(),
    });
    setSaving(false);
    if (resp.httpStatus === 200 && resp.envelope) {
      setSaved("Saved. Run the checks again to use these figures.");
      setNote("");
      setError(null);
      setReloads((n) => n + 1);
      onSaved();
    } else {
      setError(formatRouteError(resp.httpStatus, resp.errorMessage));
    }
  }

  if (loadedFor === "" && !error) return <Loading>Loading the bank&apos;s figures…</Loading>;

  return (
    <details className="u-mt" aria-label="The bank's own figures" open={saved !== null || undefined}>
      <summary>
        <strong>The bank&apos;s own figures</strong>{" "}
        <span className="muted">
          {enteredBy ? `last entered by ${enteredBy}, as on ${asOn}` : "not entered yet, so those checks say \"can't check yet\""}
        </span>
      </summary>
      <p className="muted">
        Some limits are set by law or by RBI, but the numbers to compare come from the bank&apos;s own books (for example its Tier 1
        capital). Type each figure as a percentage. Leave a box empty if you do not have it. Every save is kept and written to the
        audit trail.
      </p>
      {error && <Alert title="The bank's figures could not be loaded or saved.">{plainError(error)}</Alert>}
      {saved && <Alert tone="ok">{saved}</Alert>}
      <form className="x-form" onSubmit={(e) => void handleSave(e)} aria-label="Enter the bank's figures">
        <div className="x-field">
          <label htmlFor="bank-as-on">As on date</label>
          <input id="bank-as-on" type="date" value={asOn} onChange={(e) => setAsOn(e.target.value)} />
        </div>
        {items.map((item) => {
          const v = values[item.key] ?? "";
          const bad = v.trim() !== "" && !isValidPercent(v.trim());
          return (
            <div className="x-field" key={item.key}>
              <label htmlFor={`bank-${item.key}`}>{item.label} (%)</label>
              <input
                id={`bank-${item.key}`}
                type="text"
                inputMode="decimal"
                placeholder="for example 12.5"
                value={v}
                aria-invalid={bad}
                onChange={(e) => setValues((prev) => ({ ...prev, [item.key]: e.target.value }))}
              />
              {bad && <span className="muted">Use a number from 0 to 100, with at most 6 decimal places.</span>}
            </div>
          );
        })}
        <div className="x-field">
          <label htmlFor="bank-note">Where these figures come from (optional)</label>
          <input id="bank-note" type="text" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
        <div className="x-form-actions">
          <button type="submit" className="btn btn-primary" disabled={!canSave}>
            {saving ? "Saving…" : "Save the bank's figures"}
          </button>
          {isReadOnlyAi && <span className="muted">The AI account can only read.</span>}
        </div>
      </form>
    </details>
  );
}
