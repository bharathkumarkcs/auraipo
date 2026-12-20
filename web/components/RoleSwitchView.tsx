"use client";

/** Roles and sign-in. No login wall: in a local demo the person picks who to act as with one click.
 *  Password sign-in and the admin settings are kept, folded away under "optional" sections. */
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { fetchApi, loginUser, logoutUser, type AdminConfigItem, type SeededUser } from "../lib/api";
import { useRole } from "../lib/role-context";
import { isValidApiBaseInput } from "../lib/runtime-settings";
import { getRoleBadge } from "../lib/topbar-state";
import { plainRole } from "./AppShell";
import { ROLE_INFO, ROLE_ORDER, PERMISSIONS, VISIBILITY, type RoleKey } from "../lib/role-permissions";
import { Icon } from "./icons";
import { DataTable, type Column } from "./table";
import { FactTiles, HelpTip } from "./ui";
import { Alert, Badge, Card, Empty, Facts, Loading, PageHead, Tabs, plainError } from "./x";

const CONFIG_COLUMNS: Column<AdminConfigItem>[] = [
  { key: "key", label: "Setting", render: (r) => <code>{r.key}</code>, sortValue: (r) => r.key },
  { key: "value", label: "Value", render: (r) => <code>{String(r.value)}</code>, sortValue: (r) => String(r.value) },
  { key: "source", label: "Set by", render: (r) => r.source, sortValue: (r) => r.source },
];

function canChange(u: SeededUser): boolean {
  return !getRoleBadge(u.role).readOnly && !["AUDITOR", "VIEWER", "REVIEWER"].includes(u.role.toUpperCase());
}

function SignInForm() {
  const { sessionUser, loginWithPassword, signOut, actingUserId } = useRole();
  const [loginUserId, setLoginUserId] = useState<string>("u-maker");
  const [loginPassword, setLoginPassword] = useState<string>("");
  const [loginBusy, setLoginBusy] = useState<boolean>(false);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loginMessage, setLoginMessage] = useState<string | null>(null);

  async function handlePasswordLogin(e: FormEvent) {
    e.preventDefault();
    const uid = loginUserId.trim();
    if (!uid || !loginPassword) {
      setLoginError("Enter both a user id and a password.");
      return;
    }
    setLoginBusy(true);
    setLoginError(null);
    setLoginMessage(null);
    const outcome =
      typeof loginWithPassword === "function"
        ? await loginWithPassword(uid, loginPassword)
        : await loginUser(uid, loginPassword).then((r) => ({ ok: r.httpStatus === 200, error: r.errorMessage }));
    if (outcome.ok) {
      setLoginPassword("");
      setLoginMessage(`Signed in as ${uid}.`);
    } else {
      setLoginError(plainError(outcome.error ?? "Sign-in failed. Check the user id and password."));
    }
    setLoginBusy(false);
  }

  async function handleSignOut() {
    setLoginBusy(true);
    setLoginError(null);
    if (typeof signOut === "function") await signOut();
    else await logoutUser(actingUserId);
    setLoginMessage("Signed out.");
    setLoginBusy(false);
  }

  return (
    <div className="rs-signin">
      <p className="muted">
        For a shared server, sign in with your own account. The AI account has no password and can only read.
      </p>
      {sessionUser && (
        <div className="u-gap rs-session">
          <Badge tone="ok">Signed in as {sessionUser.name || sessionUser.id}</Badge>
          <button type="button" className="btn btn-sm" onClick={() => void handleSignOut()} disabled={loginBusy}>
            Sign out
          </button>
        </div>
      )}
      <form onSubmit={handlePasswordLogin} className="x-form">
        <div className="x-field">
          <label htmlFor="login-user-id">User id</label>
          <input id="login-user-id" type="text" value={loginUserId} onChange={(e) => setLoginUserId(e.target.value)} placeholder="u-maker" autoComplete="username" />
        </div>
        <div className="x-field">
          <label htmlFor="login-password">Password</label>
          <input id="login-password" type="password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} placeholder="Password" autoComplete="current-password" />
        </div>
        <div className="x-form-actions">
          <button type="submit" className="btn btn-primary" disabled={loginBusy}>
            {loginBusy ? "Signing in…" : "Sign in"}
          </button>
        </div>
      </form>
      {loginError && <Alert>{loginError}</Alert>}
      {loginMessage && <Alert tone="ok">{loginMessage}</Alert>}
    </div>
  );
}

function AdminSettings() {
  const { actingUserId, setApiMeta, apiBaseUrl, setApiBaseUrl, resetApiBaseUrl, fixturesAllowed, syntheticEnabled, setSyntheticEnabled } = useRole();
  const [configItems, setConfigItems] = useState<AdminConfigItem[]>([]);
  const [configError, setConfigError] = useState<string | null>(null);
  const [loadingConfig, setLoadingConfig] = useState<boolean>(true);
  const [apiBaseInput, setApiBaseInput] = useState<string | null>(null);
  const [apiBaseMsg, setApiBaseMsg] = useState<string | null>(null);
  const shownBase = apiBaseInput ?? apiBaseUrl;

  const loadAdminConfig = useCallback(async () => {
    setLoadingConfig(true);
    setConfigError(null);
    const resp = await fetchApi<{ items: AdminConfigItem[] }>("/api/v1/admin/config", { actingUser: actingUserId });
    if (resp.envelope?.meta) setApiMeta(resp.envelope.meta);
    if (resp.envelope && resp.httpStatus === 200) {
      setConfigItems(resp.envelope.result.items ?? []);
    } else {
      setConfigItems([]);
      setConfigError(resp.httpStatus === 403 ? "Only the Admin role can see the settings. Act as Platform Admin to view them." : plainError(resp.errorMessage));
    }
    setLoadingConfig(false);
  }, [actingUserId, setApiMeta]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadAdminConfig();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadAdminConfig]);

  function handleSaveApiBase(e: FormEvent) {
    e.preventDefault();
    if (!isValidApiBaseInput(shownBase)) {
      setApiBaseMsg("That address is not valid. Leave it empty to use this server.");
      return;
    }
    setApiBaseUrl(shownBase);
    setApiBaseMsg("Saved.");
  }

  return (
    <>
      <Card title="Server settings (Admin only)" icon="shield">
        {loadingConfig ? (
          <Loading>Checking your access…</Loading>
        ) : configError ? (
          <Empty title="Settings hidden" icon="lock">
            {configError}
          </Empty>
        ) : configItems.length === 0 ? (
          <Empty title="No configuration items returned">The server sent no settings.</Empty>
        ) : (
          <DataTable
            rows={configItems}
            columns={CONFIG_COLUMNS}
            rowKey={(r) => r.key}
            label="Server settings"
            searchPlaceholder="Search settings"
            renderDetail={(r) => <Facts items={[["Type", r.type], ["What it does", r.description ?? "No description"]]} />}
          />
        )}
      </Card>
      <Card title="This browser" icon="edit" pad>
        <form onSubmit={handleSaveApiBase} className="x-form">
          <div className="x-field">
            <label htmlFor="api-base-input">Server address</label>
            <input id="api-base-input" type="text" placeholder="Empty means this server" value={shownBase} onChange={(e) => setApiBaseInput(e.target.value)} />
          </div>
          <div className="x-form-actions">
            <button type="submit" className="btn btn-primary">
              Save address
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => {
                resetApiBaseUrl();
                setApiBaseInput(null);
                setApiBaseMsg("Back to the default.");
              }}
            >
              Reset
            </button>
            {fixturesAllowed && (
              <button type="button" className="btn btn-ghost" aria-pressed={syntheticEnabled} onClick={() => setSyntheticEnabled(!syntheticEnabled)}>
                {syntheticEnabled ? "Hide examples" : "Show examples"}
              </button>
            )}
          </div>
        </form>
        {apiBaseMsg && <p className="muted u-mt">{apiBaseMsg}</p>}
      </Card>
    </>
  );
}

const initials = (name: string): string =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w.charAt(0).toUpperCase()).join("") || "A";

const asKey = (role: string): RoleKey | null => {
  const r = role.toUpperCase() === "AI_ACTOR" ? "AI" : role.toUpperCase();
  return (ROLE_ORDER as string[]).includes(r) ? (r as RoleKey) : null;
};

function PeopleCards() {
  const { users, actingUserId, setActingUserId, loadingUsers, usersError } = useRole();
  if (loadingUsers) return <Loading>Loading people…</Loading>;
  if (usersError) return <Alert title="Could not load people">{plainError(usersError)}</Alert>;
  if (users.length === 0) return <Empty title="No people found">The server returned no accounts. Check that it is set up, then reload.</Empty>;
  return (
    <ul className="role-cards" aria-label="People">
      {users.map((u) => {
        const keys = u.roleSet.map(asKey).filter((k): k is RoleKey => k !== null);
        const info = keys.length ? ROLE_INFO[keys[0]] : null;
        const on = u.id === actingUserId;
        return (
          <li key={u.id} className={`role-card ${on ? "on" : ""}`}>
            <div className="role-card-h">
              <span className="avatar" aria-hidden="true">{initials(u.name)}</span>
              <span className="grow">
                <b>{u.name}</b>
                <br />
                <code className="small">{u.id}</code>
              </span>
              {on ? (
                <Badge tone="brand">Acting now</Badge>
              ) : (
                <button type="button" className="btn btn-sm" onClick={() => setActingUserId(u.id)}>
                  Act as
                </button>
              )}
            </div>
            <div className="u-gap">
              {u.roleSet.map((r) => (
                <Badge key={r} tone={canChange(u) ? "ok" : "neutral"}>
                  {plainRole(r)}
                </Badge>
              ))}
            </div>
            {info && <p>{keys.length > 1 ? "Holds more than one role; the server still stops them checking their own work." : info.summary}</p>}
          </li>
        );
      })}
    </ul>
  );
}

const Tick = ({ yes }: { yes: boolean }) => (
  <td className={yes ? "yes" : "no"} aria-label={yes ? "Yes" : "No"}>
    {yes ? "✓" : "✗"}
  </td>
);

function PermissionTable() {
  return (
    <>
      <div className="perm-wrap">
        <table className="data-table perm">
          <caption className="sr-only">What each role can do</caption>
          <thead>
            <tr>
              <th scope="col">Action</th>
              {ROLE_ORDER.map((r) => (
                <th key={r} scope="col">{ROLE_INFO[r].short}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {PERMISSIONS.map((p) => (
              <tr key={p.action}>
                <th scope="row">{p.label}</th>
                {ROLE_ORDER.map((r) => (
                  <Tick key={r} yes={p.roles.includes(r)} />
                ))}
              </tr>
            ))}
            {VISIBILITY.map((v) => (
              <tr key={v.label}>
                <th scope="row">{v.label}</th>
                {ROLE_ORDER.map((r) => (
                  <Tick key={r} yes={v.roles.includes(r)} />
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="role-cards" aria-label="Role summaries">
        {ROLE_ORDER.map((r) => (
          <li key={r} className="role-card">
            <b>{ROLE_INFO[r].short}</b>
            <p>{ROLE_INFO[r].summary}</p>
            <p>
              <Icon name="xCircle" size={13} /> {ROLE_INFO[r].cannot}
            </p>
          </li>
        ))}
      </ul>
      <p className="muted small perm-foot">
        The server enforces these rules on every request. Nobody can check or approve their own work, and Restricted
        documents open for no role.
      </p>
    </>
  );
}

type TabKey = "people" | "can" | "signin" | "admin";

export function RoleSwitchView() {
  const { users, actingUserId, actingUser, loadingUsers, refreshUsers } = useRole();
  const [tab, setTab] = useState<TabKey>("people");
  const key = asKey(actingUser?.role ?? "");
  const isAdmin = (actingUser?.roleSet ?? []).some((r) => r.toUpperCase() === "ADMIN");

  return (
    <>
      <PageHead
        title="Roles and access"
        sub="Who can do what. Pick a person to act as; the server checks every action against their role."
        actions={
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => void refreshUsers()} disabled={loadingUsers}>
            <Icon name="refresh" size={14} /> {loadingUsers ? "Loading…" : "Reload"}
          </button>
        }
      />

      <FactTiles
        label="You"
        items={[
          { icon: "user", hue: "purple", label: "Acting as", value: actingUser?.name ?? actingUserId },
          { icon: "shield", hue: "teal", label: "Role", value: plainRole(actingUser?.role), hint: key ? ROLE_INFO[key].summary : undefined },
          { icon: "users", hue: "sky", label: "People on this server", value: users.length },
        ]}
      />

      <Tabs
        label="Roles and access"
        idPrefix="roles"
        current={tab}
        onPick={(k) => setTab(k as TabKey)}
        tabs={[
          { key: "people", label: "People", count: users.length },
          { key: "can", label: "What each role can do" },
          { key: "signin", label: "Sign in" },
          { key: "admin", label: "Admin settings" },
        ]}
      />

      {tab === "people" && (
        <Card
          title="People"
          icon="users"
          extra={
            <HelpTip title="Switching people">
              In a local demo you can act as anyone with one click. This works only while the server setting
              ALLOW_ACTING_USER_HEADER is true. On a shared server, people sign in with a password instead.
            </HelpTip>
          }
        >
          <PeopleCards />
        </Card>
      )}

      {tab === "can" && (
        <Card title="What each role can do" icon="checks">
          <PermissionTable />
        </Card>
      )}

      {tab === "signin" && (
        <Card title="Sign in with a password" icon="lock" pad>
          <SignInForm />
        </Card>
      )}

      {tab === "admin" &&
        (isAdmin ? (
          <AdminSettings />
        ) : (
          <Card title="Admin settings" icon="lock" pad>
            <Empty title="Only the Admin can change settings" icon="lock">
              Act as Platform Admin on the People tab to see and change server settings.
            </Empty>
          </Card>
        ))}
    </>
  );
}
