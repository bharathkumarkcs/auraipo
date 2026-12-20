"use client";

/** Building blocks shared by every screen:
 *  - PageHead: title, one-line help and the page actions.
 *  - NextStep: one line that says what to do next.
 *  - StepBar: 1 Upload, 2 Facts, 3 Checks, 4 Download.
 *  - Tiles: colourful number tiles.
 *  - Card: a card with a header, at most `limit` rows shown by the caller, and a "View all" link.
 *  - Badge: a soft tinted status pill with an icon and a word.
 *  - Detail: details shown inline, full width, under what was clicked (never a side drawer).
 *  - Tabs: big, easy-to-read tabs.
 *  - Empty, Alert, Loading: short hints, plain errors and progress.
 *  - BrandLogo: the Aura IPO logo. */
import Link from "next/link";
import { useEffect, useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { Icon, type IconName } from "./icons";
import { PageGuide } from "./PageGuide";
import type { Tone } from "../lib/plain-words";

// ------------------------------------------------------------------ brand
export const BRAND = { name: "Aura IPO", tagline: "AI Banks IPO Agent" } as const;

const LOGO_FILE = {
  full: "/brand/aura-logo.png",
  wordmark: "/brand/aura-wordmark.png",
  icon: "/brand/aura-icon-64.png",
} as const;

/** The Aura IPO logo: `full` (mark, name and tagline), `wordmark` (mark beside the name) or the round `icon`.
 *  A plain <img>: the app is a static export with no image optimiser. */
export function BrandLogo({ kind, className = "" }: { kind: keyof typeof LOGO_FILE; className?: string }) {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={LOGO_FILE[kind]} alt={BRAND.name} className={`brand-${kind} ${className}`} decoding="async" />;
}

// ------------------------------------------------------------------ status badge
const BADGE_ICON: Partial<Record<Tone, IconName>> = { ok: "check", attn: "clock", crit: "alert", info: "info" };

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  const icon = BADGE_ICON[tone];
  return (
    <span className={`x-badge ${tone}`} title={title}>
      {icon && <Icon name={icon} size={12} strokeWidth={2.3} />}
      {children}
    </span>
  );
}

// ------------------------------------------------------------------ page header and next step
export function PageHead({ title, sub, actions, crumb }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; crumb?: ReactNode }) {
  return (
    <>
      <header className="x-head">
        <div className="grow">
          {crumb && <span className="x-crumb">{crumb}</span>}
          <h1>{title}</h1>
          {sub && <p className="x-sub">{sub}</p>}
        </div>
        {actions && <div className="x-actions">{actions}</div>}
      </header>
      <PageGuide />
    </>
  );
}

export function NextStep({ children, href, label }: { children: ReactNode; href?: string; label?: string }) {
  return (
    <div className="x-next" role="note">
      <Icon name="arrowRight" size={16} />
      <span className="grow">
        <b>Next: </b>
        {children}
      </span>
      {href && label && (
        <Link href={href} className="btn btn-sm btn-primary">
          {label}
        </Link>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ step bar
export const JOURNEY = [
  { n: 1, label: "Upload", href: "/deal-room/" },
  { n: 2, label: "Facts", href: "/evidence-map/" },
  { n: 3, label: "Checks", href: "/calculations/" },
  { n: 4, label: "Download", href: "/outputs/" },
] as const;

/** `current` is the step this page belongs to (1 to 4); earlier steps show as done. */
export function StepBar({ current }: { current: 1 | 2 | 3 | 4 }) {
  return (
    <nav aria-label="Steps">
      <ol className="x-steps">
        {JOURNEY.map((s) => {
          // Earlier steps are shown as passed on the way, not as finished work.
          const state = s.n < current ? "done" : s.n === current ? "now" : "";
          return (
            <li key={s.n} className={state}>
              <Link href={s.href} aria-current={s.n === current ? "step" : undefined}>
                <span className="dot">{s.n}</span>
                {s.label}
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

// ------------------------------------------------------------------ number tiles
export interface TileItem {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon: IconName;
  hue: "purple" | "teal" | "sky" | "amber" | "pink" | "violet" | "orange";
  href?: string;
}

export function Tiles({ items, label }: { items: TileItem[]; label: string }) {
  return (
    <ul className={`x-tiles x-tiles-${items.length}`} aria-label={label}>
      {items.map((t) => {
        const body = (
          <>
            <span className="x-tile-ic">
              <Icon name={t.icon} size={22} />
            </span>
            <span className="x-tile-t">
              <span className="x-tile-v">{t.value}</span>
              <span className="x-tile-l">{t.label}</span>
              {t.hint && <span className="x-tile-h">{t.hint}</span>}
            </span>
          </>
        );
        return (
          <li key={t.label}>
            {t.href ? (
              <Link href={t.href} className={`x-tile hue-${t.hue}`}>
                {body}
              </Link>
            ) : (
              <div className={`x-tile hue-${t.hue}`}>{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

// ------------------------------------------------------------------ card
interface CardProps {
  title: ReactNode;
  icon?: IconName;
  hue?: TileItem["hue"];
  total?: number;
  href?: string;
  viewLabel?: string;
  extra?: ReactNode;
  pad?: boolean;
  children: ReactNode;
  id?: string;
  className?: string;
}

export function Card({ title, icon, hue, total, href, viewLabel, extra, pad, children, id, className = "" }: CardProps) {
  const hid = useId();
  return (
    <section id={id} className={`x-card ${hue ? `tint hue-${hue}` : ""} ${className}`} aria-labelledby={hid}>
      <header className="x-card-h">
        {icon && (
          <span className="x-ic">
            <Icon name={icon} size={16} />
          </span>
        )}
        <h2 id={hid}>{title}</h2>
        {total != null && <span className="x-count">{total}</span>}
        <span className="grow" />
        {extra}
      </header>
      <div className={`x-card-b ${pad ? "pad" : ""}`}>{children}</div>
      {href && (
        <footer className="x-card-f">
          <Link href={href}>
            {viewLabel || `View all${total != null ? ` (${total})` : ""}`}
            <Icon name="arrowRight" size={14} />
          </Link>
        </footer>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ inline details
export function Detail({ title, onClose, children }: { title: ReactNode; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    const esc = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onClose]);
  return (
    <div ref={ref} className="x-detail" role="region" aria-label="Details">
      <div className="x-detail-h">
        <b>{title}</b>
        <span className="grow" />
        <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
          <Icon name="close" size={14} />
          Close
        </button>
      </div>
      <div className="x-detail-b">{children}</div>
    </div>
  );
}

export function Facts({ items }: { items: Array<[string, ReactNode]> }) {
  return (
    <dl className="x-dl">
      {items.map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{v ?? "Not available"}</dd>
        </div>
      ))}
    </dl>
  );
}

// ------------------------------------------------------------------ tabs
export interface TabItem {
  key: string;
  label: string;
  count?: number;
  alert?: boolean;
}

export function Tabs({ tabs, current, onPick, label, idPrefix = "tab" }: { tabs: TabItem[]; current: string; onPick: (k: string) => void; label: string; idPrefix?: string }) {
  const move = (e: KeyboardEvent<HTMLDivElement>) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    e.preventDefault();
    const i = tabs.findIndex((x) => x.key === current);
    const next = tabs[(i + d + tabs.length) % tabs.length].key;
    onPick(next);
    document.getElementById(`${idPrefix}-${next}`)?.focus();
  };
  return (
    <div className="x-tabs" role="tablist" aria-label={label} onKeyDown={move}>
      {tabs.map((t) => (
        <button
          key={t.key}
          type="button"
          role="tab"
          id={`${idPrefix}-${t.key}`}
          aria-selected={current === t.key}
          tabIndex={current === t.key ? 0 : -1}
          onClick={() => onPick(t.key)}
        >
          {t.label}
          {t.count != null && t.count > 0 && <span className={`x-tab-n ${t.alert ? "alert" : ""}`}>{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ empty, error, loading
export function Empty({ title, children, icon = "info", action }: { title: string; children?: ReactNode; icon?: IconName; action?: ReactNode }) {
  return (
    <div className="x-empty" role="status">
      <span className="x-ic">
        <Icon name={icon} size={16} />
      </span>
      <div className="grow">
        <b>{title}</b>
        {children}
        {action && <div className="u-mt">{action}</div>}
      </div>
    </div>
  );
}

export function Alert({ tone = "crit", title, children }: { tone?: "crit" | "warn" | "ok" | "info"; title?: ReactNode; children?: ReactNode }) {
  const cls = tone === "crit" ? "" : tone;
  const icon: IconName = tone === "ok" ? "check" : tone === "info" ? "info" : "alert";
  return (
    <div className={`x-alert ${cls}`} role={tone === "crit" ? "alert" : "status"}>
      <Icon name={icon} size={16} />
      <div>
        {title && <b>{title}</b>}
        {children && <p>{children}</p>}
      </div>
    </div>
  );
}

export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  return (
    <div className="x-loading" role="status" aria-live="polite">
      <span className="x-spin" aria-hidden="true" />
      {children}
    </div>
  );
}

/** A progress bar in steps of ten (the page CSP forbids inline styles, so widths are classes). */
/** `busy` shows a moving bar when the server does not report how far it has got. */
export function Progress({ pct, label, busy = false }: { pct: number; label: string; busy?: boolean }) {
  const safe = Number.isFinite(pct) ? Math.max(0, Math.min(100, pct)) : 0;
  const step = Math.round(safe / 10) * 10;
  if (busy) {
    return (
      <div className="x-progress x-progress-busy" role="progressbar" aria-label={label} aria-valuetext="Working">
        <span />
      </div>
    );
  }
  return (
    <div className="x-progress" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={safe}>
      <span className={`x-w-${step}`} />
    </div>
  );
}

/** Turns a backend error into one plain sentence plus what to try. */
export function plainError(message: string | null | undefined): string {
  const text = (message || "").trim();
  if (!text) return "Something went wrong. Try again.";
  if (/route not available \((404|501)\)/i.test(text)) return "This part is not switched on in the server yet.";
  if (/network|failed to fetch/i.test(text)) return "Can't reach the server. Check that it is running, then try again.";
  if (/AI_ACTOR_FORBIDDEN/i.test(text)) return "The AI account can only read. Switch to a person's account to make changes.";
  if (/ROLE_FORBIDDEN|403/i.test(text)) return "Your role can't do this. Switch role at the bottom of the menu.";
  if (/REASON_REQUIRED/i.test(text)) return "Please write a reason of at least 10 characters.";
  if (/GATE_OPEN/i.test(text)) return "Final files stay locked until every check is closed. You can still download drafts.";
  if (/NOT_FOUND|404/i.test(text)) return "We could not find that. Check the deal is still there.";
  return text;
}
