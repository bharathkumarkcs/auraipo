"use client";

/** The app frame, laid out like QUVI: a white sidebar (logo, the main steps, an "Advanced" group and the
 *  person's profile at the bottom), a slim top bar (current deal, AI mode, readiness, theme) and the page. */
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { getDealReadiness } from "../lib/api";
import { useTheme } from "../lib/theme";
import { useDeal } from "../lib/deal-context";
import { useRole } from "../lib/role-context";
import { buildAiStatus, buildGateLights, getRoleBadge, type GateInput } from "../lib/topbar-state";
import { plainGateName, readGates } from "./checks/words";
import { Icon, type IconName } from "./icons";
import { BrandLogo, BRAND } from "./x";

interface NavItem {
  href: string;
  label: string;
  icon: IconName;
  step?: number;
  hint: string;
}

const WORK: NavItem[] = [
  { href: "/app/", label: "Home", icon: "home", hint: "What needs you today" },
  { href: "/deals/", label: "Deals", icon: "folder", hint: "Every IPO you are reviewing" },
  { href: "/deal-room/", label: "Upload document", icon: "upload", step: 1, hint: "Add the offer document (RHP)" },
  { href: "/evidence-map/", label: "Review facts", icon: "list", step: 2, hint: "Check each fact against its page" },
  { href: "/conflict-court/", label: "Facts that disagree", icon: "split", hint: "Choose one value when pages disagree" },
  { href: "/calculations/", label: "Numbers and checks", icon: "checks", step: 3, hint: "Ratios and the 7 bank checks" },
  { href: "/exceptions/", label: "Things to fix", icon: "alert", hint: "Missing, unreadable or failing items" },
  { href: "/outputs/", label: "Download", icon: "download", step: 4, hint: "Excel working, Word note, reports" },
  { href: "/sample-deal/", label: "Sample deal", icon: "book", hint: "A read-only example to explore" },
];

const ADVANCED: NavItem[] = [
  { href: "/audit/", label: "History and audit", icon: "history", hint: "Every action, versions and replay" },
  { href: "/scorecard/", label: "Quality scorecard", icon: "award", hint: "How well reading works against drafts" },
  { href: "/health/", label: "System health", icon: "activity", hint: "Server, queue and AI status" },
  { href: "/role/", label: "Roles and sign-in", icon: "user", hint: "Switch role or sign in" },
  { href: "/licences/", label: "Licences", icon: "file", hint: "Open-source notices" },
];

const ROLE_WORDS: Record<string, string> = {
  MAKER: "Analyst",
  CHECKER: "Checker",
  APPROVER: "Approver",
  REVIEWER: "Reviewer",
  POLICY_OWNER: "Policy owner",
  ADMIN: "Admin",
  AUDITOR: "Auditor",
  AI_ACTOR: "AI (read only)",
  AI: "AI (read only)",
};

export function plainRole(role?: string | null): string {
  return ROLE_WORDS[(role || "").toUpperCase()] ?? (role || "Unknown role");
}

const isActive = (path: string, href: string): boolean =>
  href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, ""));

const initials = (name: string): string =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w.charAt(0).toUpperCase()).join("") || "A";

function NavLinks({ items, path }: { items: NavItem[]; path: string }) {
  return (
    <ul>
      {items.map((item) => {
        const active = isActive(path, item.href);
        return (
          <li key={item.href}>
            <Link href={item.href} className={active ? "active" : ""} aria-current={active ? "page" : undefined} title={item.hint}>
              <Icon name={item.icon} size={18} />
              <span>{item.label}</span>
              {item.step && <span className="step-no" aria-label={`step ${item.step}`}>{item.step}</span>}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** Live readiness for the current deal, shown as six plain-word gates. */
function useGates(dealId: string | null, actingUserId: string) {
  const [result, setResult] = useState<{ dealId: string; inputs: GateInput[] | undefined } | null>(null);
  useEffect(() => {
    if (!dealId) return;
    let alive = true;
    getDealReadiness(actingUserId, dealId).then((resp) => {
      if (!alive) return;
      const rows = resp.httpStatus === 200 ? readGates(resp.envelope?.result) : [];
      const inputs: GateInput[] | undefined = rows.length
        ? rows.map((g) => ({ name: g.name, status: g.closed ? "CLOSED" : "OPEN", detail: g.blockers.join(", ") || undefined }))
        : undefined;
      setResult({ dealId, inputs });
    });
    return () => {
      alive = false;
    };
  }, [dealId, actingUserId]);
  return buildGateLights(result && result.dealId === dealId ? result.inputs : undefined);
}

function ReadinessPop({ dealId }: { dealId: string | null }) {
  const { actingUserId } = useRole();
  const gateLights = useGates(dealId, actingUserId);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const off = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", off);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", off);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  const closed = gateLights.filter((g) => g.status === "CLOSED").length;
  const tone = closed === gateLights.length ? "ok" : "warn";
  return (
    <div className="pop-wrap" ref={ref}>
      <button type="button" className={`tb-pill ${tone}`} aria-expanded={open} onClick={() => setOpen(!open)} aria-label="Six readiness gates">
        <Icon name={tone === "ok" ? "check" : "clock"} size={14} />
        Ready: {closed} of {gateLights.length}
      </button>
      {open && (
        <div className="pop" role="dialog" aria-label="Readiness">
          <h3>Ready for final files?</h3>
          <ul>
            {gateLights.map((gate) => (
              <li key={gate.name} aria-label={gate.ariaLabel} title={gate.detail}>
                <span className="sr-only">{gate.symbol}</span>
                <span className="grow">{plainGateName(gate.name)}</span>
                <span className={`pill ${gate.toneClass}`}>
                  {gate.status === "CLOSED" ? "Done" : gate.status === "OPEN" ? "Open" : "Not yet"}
                </span>
              </li>
            ))}
          </ul>
          <p>{dealId ? "Final files unlock when all six are done. Drafts are always available." : "Choose a deal to see its readiness."}</p>
        </div>
      )}
    </div>
  );
}

function Profile() {
  const { users, actingUserId, actingUser, setActingUserId, loadingUsers, usersError } = useRole();
  const roleBadge = getRoleBadge(actingUser?.role);
  const name = actingUser?.name || actingUserId;
  return (
    <div className="sf">
      <div className="sf-me">
        <span className="avatar" aria-hidden="true">
          {initials(name)}
        </span>
        <span className="sf-who">
          <b>{loadingUsers ? "Loading…" : name}</b>
          <span title={roleBadge.badgeText}>{usersError ? "Server not reachable" : plainRole(actingUser?.role)}</span>
        </span>
      </div>
      <label htmlFor="topbar-role-select" className="sr-only">
        Acting as
      </label>
      <select
        id="topbar-role-select"
        value={actingUserId}
        onChange={(e) => setActingUserId(e.target.value)}
        disabled={loadingUsers || users.length === 0}
        aria-label="Select acting user role"
      >
        {users.length === 0 ? (
          <option value={actingUserId}>{loadingUsers ? "Loading people…" : "No people found"}</option>
        ) : (
          users.map((u) => (
            <option key={u.id} value={u.id}>
              Act as {u.name} · {plainRole(u.role)}
            </option>
          ))
        )}
      </select>
    </div>
  );
}

export function AppShell({ title, children }: { title: string; breadcrumb?: string; children: ReactNode }) {
  const path = usePathname() || "/";
  const { apiMeta } = useRole();
  const { deal } = useDeal();
  const [dark, toggleTheme] = useTheme();
  const aiStatus = buildAiStatus(apiMeta?.mode);
  const advancedOpen = ADVANCED.some((i) => isActive(path, i.href));

  useEffect(() => {
    document.title = title ? `${title} · ${BRAND.name}` : BRAND.name;
  }, [title]);

  return (
    <div className="shell">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <aside className="side" aria-label="Sidebar">
        <div className="side-brand">
          <Link href="/app/" title={`${BRAND.name}: ${BRAND.tagline}`}>
            <BrandLogo kind="wordmark" />
          </Link>
        </div>
        <nav className="nav" aria-label="Primary navigation">
          <div className="side-label">Work</div>
          <NavLinks items={WORK} path={path} />
          <details open={advancedOpen}>
            <summary>
              <span className="side-label">Advanced</span>
              <Icon name="chevronRight" size={14} />
            </summary>
            <NavLinks items={ADVANCED} path={path} />
          </details>
        </nav>
        <Profile />
      </aside>

      <header className="topbar" role="banner">
        <div className="tb-left">
          <Link href="/deals/" className="deal-chip" title="Current deal. Click to choose another.">
            <span className="pdot" aria-hidden="true">
              {initials(deal?.name || "Deal")}
            </span>
            {deal ? (
              <span className="ellipsis">{deal.name}</span>
            ) : (
              <span className="ellipsis">
                Choose a deal <small>(none selected)</small>
              </span>
            )}
            <Icon name="chevronDown" size={14} />
          </Link>
        </div>
        <div className="tb-right">
          <span className="tb-pill" title={aiStatus.bannerTitle}>
            <Icon name="sparkles" size={14} />
            {aiStatus.mode === "off" ? "AI reading: off" : aiStatus.chipText}
          </span>
          <ReadinessPop dealId={deal?.id ?? null} />
          <button
            type="button"
            className="icon-btn"
            onClick={toggleTheme}
            aria-label={dark ? "Use light theme" : "Use dark theme"}
            title={dark ? "Light theme" : "Dark theme"}
          >
            <Icon name={dark ? "sun" : "moon"} size={17} />
          </button>
        </div>
      </header>

      <div className="content">
        <main className="page" id="main-content" tabIndex={-1}>
          {aiStatus.showBanner && (path === "/" || aiStatus.bannerToneClass === "ai-banner-error") && (
            <div className={`ai-banner ${aiStatus.bannerToneClass}`} role="status" aria-live="polite">
              <Icon name="sparkles" size={15} />
              <span>
                {aiStatus.mode === "off"
                  ? "AI is switched off. Facts are read by fixed rules, numbers are worked out exactly, and people approve."
                  : `${aiStatus.bannerTitle}. ${aiStatus.bannerMessage}`}
              </span>
            </div>
          )}
          {children}
        </main>
      </div>

      <footer className="footer" role="contentinfo">
        <span>
          <b>A draft for review, not investment advice.</b> AI reads, code calculates, people approve.
        </span>
        <span className="legend" aria-label="Provenance classification legend">
          <span className="pill pill-ok">verified fact</span>
          <span className="pill pill-accent">system calculation</span>
          <span className="pill pill-warn">AI narrative</span>
          <span className="pill pill-neutral">reviewer judgement</span>
        </span>
        <span className="grow" />
        <nav aria-label="Public mode links">
          <Link href="/sample-deal/">Sample deal</Link>
          <Link href="/terms/">Terms</Link>
          <Link href="/privacy/">Privacy</Link>
          <Link href="/licences/">Licences</Link>
        </nav>
      </footer>
    </div>
  );
}
