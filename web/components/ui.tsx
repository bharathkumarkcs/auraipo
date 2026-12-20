"use client";

/** Small shared pieces for the redesigned desk: a "?" help pop-up, icon fact tiles,
 *  titled detail sections and a "what to do next" list. */
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Icon, type IconName } from "./icons";

export type Hue = "purple" | "teal" | "sky" | "amber" | "pink" | "violet" | "orange";

// ------------------------------------------------------------------ "?" help pop-up
/** A round "?" button. Clicking it opens a short note that closes with ×, Escape or a click outside. */
export function HelpTip({ title, children, label = "What is this?" }: { title: string; children: ReactNode; label?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  return (
    <span className="tip" ref={ref}>
      <button
        type="button"
        className={`tip-btn ${open ? "on" : ""}`}
        aria-label={label}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
      >
        ?
      </button>
      {open && (
        <span className="tip-pop" id={id} role="dialog" aria-label={title}>
          <span className="tip-h">
            <b>{title}</b>
            <button type="button" className="tip-x" aria-label="Close help" onClick={() => setOpen(false)}>
              <Icon name="close" size={14} />
            </button>
          </span>
          <span className="tip-b">{children}</span>
        </span>
      )}
    </span>
  );
}

// ------------------------------------------------------------------ fact tiles
export interface FactTile {
  icon: IconName;
  hue: Hue;
  label: string;
  value: ReactNode;
  hint?: ReactNode;
}

/** A grid of small tiles: coloured icon, a label and a value. Used inside opened rows. */
export function FactTiles({ items, label = "Key facts" }: { items: FactTile[]; label?: string }) {
  return (
    <ul className="ft" aria-label={label}>
      {items.map((t) => (
        <li key={t.label} className={`ft-i hue-${t.hue}`}>
          <span className="ft-ic" aria-hidden="true">
            <Icon name={t.icon} size={16} />
          </span>
          <span className="ft-t">
            <span className="ft-l">{t.label}</span>
            <span className="ft-v">{t.value ?? "Not available"}</span>
            {t.hint && <span className="ft-h">{t.hint}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ detail panel and sections
/** The body of an opened row: an optional header line (title, status), the content, and a footer with actions.
 *  Leave the title out when the row above already names the thing (most tables do). */
export function DetailPanel({ title, sub, status, children, actions }: { title?: ReactNode; sub?: ReactNode; status?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="dp" onClick={(e) => e.stopPropagation()}>
      {(title || status) && (
        <header className="dp-h">
          <div className="grow">
            {title && <h3 className="dp-title">{title}</h3>}
            {sub && <p className="dp-sub">{sub}</p>}
          </div>
          {status}
        </header>
      )}
      <div className="dp-b">{children}</div>
      {actions && <footer className="dp-f">{actions}</footer>}
    </div>
  );
}

export function Section({ title, children, extra }: { title: string; children: ReactNode; extra?: ReactNode }) {
  return (
    <section className="dp-sec">
      <h4>
        <span className="grow">{title}</span>
        {extra}
      </h4>
      {children}
    </section>
  );
}

// ------------------------------------------------------------------ what to do next
export type NextTone = "ok" | "info" | "warn" | "bad";
const NEXT_ICON: Record<NextTone, IconName> = { ok: "check", info: "info", warn: "alert", bad: "xCircle" };

export function NextList({ items }: { items: Array<[NextTone, ReactNode]> }) {
  return (
    <ul className="nx">
      {items.map(([tone, text], i) => (
        <li key={i} className={tone}>
          <Icon name={NEXT_ICON[tone]} size={15} />
          <span>{text}</span>
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ summary strip
export interface StatItem {
  label: string;
  value: ReactNode;
  tone: "ok" | "attn" | "crit" | "info" | "neutral";
  icon: IconName;
}

/** A row of small coloured counts, e.g. 3 pass · 1 fail · 10 need review. */
export function StatStrip({ items, label }: { items: StatItem[]; label: string }) {
  return (
    <ul className="ss" aria-label={label}>
      {items.map((s) => (
        <li key={s.label} className={`ss-i ${s.tone}`}>
          <Icon name={s.icon} size={16} />
          <b>{s.value}</b>
          <span>{s.label}</span>
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ three-column panel
/** The body of an opened row: columns split by thin lines (e.g. progress · key facts · what to do next). */
export function PanelCols({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return <div className={`pc ${wide ? "pc-wide" : ""}`}>{children}</div>;
}

export function PanelCol({ title, children, extra }: { title: string; children: ReactNode; extra?: ReactNode }) {
  return (
    <section className="pc-col">
      <h4 className="pc-h">
        <span className="grow">{title}</span>
        {extra}
      </h4>
      {children}
    </section>
  );
}

// ------------------------------------------------------------------ progress stepper
export interface JourneyStep {
  label: string;
  done: boolean;
  hint?: string;
}

const RING_R = 30;
const RING_C = 2 * Math.PI * RING_R;

/** A ring with "3/5" and a vertical list of steps: done (green tick), the next one (amber clock), later (grey). */
export function Journey({ steps, noun = "steps" }: { steps: JourneyStep[]; noun?: string }) {
  const done = steps.filter((s) => s.done).length;
  const next = steps.findIndex((s) => !s.done);
  const dash = steps.length ? (RING_C * done) / steps.length : 0;
  return (
    <div className="jr">
      <svg className="jr-ring" viewBox="0 0 76 76" role="img" aria-label={`${done} of ${steps.length} ${noun} done`}>
        <circle cx="38" cy="38" r={RING_R} className="jr-track" />
        <circle cx="38" cy="38" r={RING_R} className="jr-fill" strokeDasharray={`${dash} ${RING_C}`} transform="rotate(-90 38 38)" />
        <text x="38" y="37" textAnchor="middle" className="jr-n">
          {done}/{steps.length}
        </text>
        <text x="38" y="51" textAnchor="middle" className="jr-u">
          {noun}
        </text>
      </svg>
      <ol className="jr-list">
        {steps.map((s, i) => {
          const state = s.done ? "done" : i === next ? "now" : "later";
          return (
            <li key={s.label} className={`jr-s ${state}`}>
              <span className="jr-dot" aria-hidden="true">
                <Icon name={s.done ? "check" : "clock"} size={12} strokeWidth={2.6} />
              </span>
              <span className="jr-t">
                <span className="jr-l">{s.label}</span>
                {s.hint && <span className="jr-hint">{s.hint}</span>}
              </span>
              <span className="sr-only">{s.done ? "done" : i === next ? "next" : "not started"}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

// ------------------------------------------------------------------ plain page words
/** "Page 93" (or "Page 93 of Tonbo RHP.pdf"), never "p. 93". */
export function pageWords(page: number | null | undefined, doc?: string | null): string {
  if (!page) return "Page not recorded";
  return doc ? `Page ${page} of ${doc}` : `Page ${page}`;
}

/** Turns a reader's source note like "RHP p.333 Restated Consolidated Statement of Profit & Loss" into plain words. */
export function plainSource(text: string): string {
  const cleaned = text.replace(/^\s*(rhp|drhp|udrhp)\s+p\.?\s*\d+\s*/i, "").trim();
  if (!cleaned) return "The offer document";
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1).toLowerCase().replace(/&/g, "and");
}
