"use client";

/** Roles and sign-in. No login wall: in a local demo the person picks who to act as with one click.
 *  Password sign-in and the admin settings are kept, folded away under "optional" sections. */
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { fetchApi, loginUser, logoutUser, type AdminConfigItem, type SeededUser } from "../lib/api";
import { useRole } from "../lib/role-context";
import { isValidApiBaseInput } from "../lib/runtime-settings";
import { getRoleBadge } from "../lib/topbar-state";
import { plainRole } from "./AppShell";
import { DataTable, type Column } from "./table";
import { Alert, Badge, Card, Empty, Facts, Loading, PageHead, Tiles, plainError } from "./x";

const ROLE_NOTES: Record<string, string> = {
  ADMIN: "Looks after settings, keys and who can sign in.",
  MAKER: "Uploads documents, reviews facts and prepares the working.",
  CHECKER: "Checks the facts and numbers, and signs off. Cannot check their own work.",
  APPROVER: "Gives the final approval once every check is done.",
  POLICY_OWNER: "Writes and approves the bank's rules.",
  REVIEWER: "Reads and comments.",
  VIEWER: "Can only read.",
  AUDITOR: "Can read the history and replay past states.",
  OPS: "Watches system health and jobs.",
  AI_ACTOR: "Reads and drafts only. Never approves or decides.",
  AI: "Reads and drafts only. Never approves or decides.",
};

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
            <button type="submit" className="btn">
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
                {syntheticEnabled ? "Hide SYNTHETIC example data" : "Show SYNTHETIC example data"}
              </button>
            )}
          </div>
        </form>
        {apiBaseMsg && <p className="muted u-mt">{apiBaseMsg}</p>}
      </Card>
    </>
  );
}

export function RoleSwitchView() {
  const { users, actingUserId, actingUser, setActingUserId, loadingUsers, usersError, refreshUsers } = useRole();

  const columns: Column<SeededUser>[] = [
    { key: "name", label: "Person", render: (u) => <span className="u-strong">{u.name}</span>, sortValue: (u) => u.name },
    { key: "role", label: "Role", render: (u) => plainRole(u.role), sortValue: (u) => plainRole(u.role) },
    {
      key: "write",
      label: "Can change things",
      render: (u) => (canChange(u) ? <Badge tone="ok">Yes</Badge> : <Badge tone="neutral">Read only</Badge>),
      sortValue: (u) => (canChange(u) ? 1 : 0),
    },
    {
      key: "act",
      label: "",
      render: (u) =>
        u.id === actingUserId ? (
          <Badge tone="brand">Acting now</Badge>
        ) : (
          <button
            type="button"
            className="btn btn-sm"
            onClick={(e) => {
              e.stopPropagation();
              setActingUserId(u.id);
            }}
          >
            Act as
          </button>
        ),
    },
  ];

  return (
    <>
      <PageHead
        crumb="Advanced"
        title="Roles and sign-in"
        sub="Choose who you are acting as. Each role can do different things; the AI can only read."
        actions={
          <button type="button" className="btn" onClick={() => void refreshUsers()} disabled={loadingUsers}>
            {loadingUsers ? "Loading…" : "Reload people"}
          </button>
        }
      />

      <Tiles
        label="You"
        items={[
          { label: "Acting as", value: actingUser?.name ?? actingUserId, hint: "Change it in the table below", icon: "user", hue: "purple" },
          { label: "Role", value: plainRole(actingUser?.role), hint: ROLE_NOTES[(actingUser?.role ?? "").toUpperCase()] ?? "", icon: "shield", hue: "teal" },
          { label: "People", value: users.length, hint: "Demo accounts on this server", icon: "folder", hue: "sky" },
        ]}
      />

      <Alert tone="info" title="Local demo mode">
        Switching people works without a password only while the server setting ALLOW_ACTING_USER_HEADER is true. On a shared server, sign in with a password instead.
      </Alert>

      <Card title="People" icon="user" total={users.length}>
        {loadingUsers ? (
          <Loading>Loading people…</Loading>
        ) : usersError ? (
          <Alert title="Could not load people">{plainError(usersError)}</Alert>
        ) : users.length === 0 ? (
          <Empty title="No people found">The server returned no accounts. Check that it is set up, then reload.</Empty>
        ) : (
          <DataTable
            rows={users}
            columns={columns}
            rowKey={(u) => u.id}
            label="People and roles"
            searchPlaceholder="Search people"
            renderDetail={(u) => (
              <Facts
                items={[
                  ["User id", <code key="id">{u.id}</code>],
                  ["What they can do", ROLE_NOTES[u.role.toUpperCase()] ?? "Platform role"],
                  ["All roles", u.roleSet.map((r) => plainRole(r)).join(", ")],
                ]}
              />
            )}
          />
        )}
      </Card>

      <details className="rs-more">
        <summary>Sign in with a password (optional)</summary>
        <Card title="Sign in" icon="lock" pad>
          <SignInForm />
        </Card>
      </details>

      <details className="rs-more">
        <summary>Admin settings (optional)</summary>
        <AdminSettings />
      </details>
    </>
  );
}
