"use client";

/** The app frame: a white sidebar (logo, the work pages, an "Advanced" group with history, scorecard
 *  and the legal pages, and the person's profile at the bottom), a slim top bar (current deal, theme) and the page. */
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useTheme } from "../lib/theme";
import { useDeal } from "../lib/deal-context";
import { useRole } from "../lib/role-context";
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
  { href: "/deal-room/", label: "Upload document", icon: "upload", hint: "Add the offer document (RHP)" },
  { href: "/evidence-map/", label: "Review facts", icon: "list", hint: "Check each fact against its page" },
  { href: "/conflict-court/", label: "Facts that disagree", icon: "split", hint: "Choose one value when pages disagree" },
  { href: "/calculations/", label: "Numbers and checks", icon: "checks", hint: "Ratios and the 7 bank checks" },
  { href: "/exceptions/", label: "Things to fix", icon: "alert", hint: "Missing, unreadable or failing items" },
  { href: "/outputs/", label: "Download", icon: "download", hint: "Excel working, Word note, reports" },
  { href: "/sample-deal/", label: "Sample deal", icon: "book", hint: "A read-only example to explore" },
];

const ADVANCED: NavItem[] = [
  { href: "/audit/", label: "History and audit", icon: "history", hint: "Every action, versions and replay" },
  { href: "/scorecard/", label: "Quality scorecard", icon: "award", hint: "How well reading scores against checked answers" },
  { href: "/licences/", label: "Licences", icon: "file", hint: "Open-source licences we use" },
  { href: "/privacy/", label: "Privacy", icon: "lock", hint: "What data Aura keeps and where" },
  { href: "/terms/", label: "Terms of use", icon: "scale", hint: "The rules for using Aura" },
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
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function Profile() {
  const { actingUserId, actingUser, loadingUsers, usersError } = useRole();
  const name = actingUser?.name || actingUserId;
  return (
    <div className="sf">
      <div className="sf-me">
        <span className="avatar" aria-hidden="true">
          {initials(name)}
        </span>
        <span className="sf-who">
          <b>{loadingUsers ? "Loading…" : name}</b>
          {usersError && <span>Server not reachable</span>}
        </span>
      </div>
    </div>
  );
}

export function AppShell({ title, children }: { title: string; breadcrumb?: string; children: ReactNode }) {
  const path = usePathname() || "/";
  const { deal } = useDeal();
  const [dark, toggleTheme] = useTheme();
  const advancedOpen = ADVANCED.some((i) => isActive(path, i.href));
  const { sessionUser, sessionChecked, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const showingExample = fixturesAllowed && syntheticEnabled;
  const signedOut = sessionChecked && !sessionUser && !path.startsWith("/role");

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
          {signedOut && (
            <div className="signin-banner" role="status">
              You are not signed in, so deals and documents cannot load.{" "}
              <Link href="/role/">Sign in</Link>
            </div>
          )}
          {showingExample && (
            <div className="example-bar" role="status">
              <Icon name="info" size={16} />
              <span className="grow">
                <b>You are looking at example data.</b> It is made up to show how the desk works. Nothing here is real or saved.
              </span>
              <button type="button" className="btn btn-sm" onClick={() => setSyntheticEnabled(false)}>
                Back to live data
              </button>
            </div>
          )}
          {children}
        </main>
      </div>

    </div>
  );
}
