"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  fetchApi,
  getCurrentUser,
  loginUser,
  logoutUser,
  normalizeSeededUser,
  type ApiMeta,
  type RawSeededUser,
  type SeededUser,
} from "./api";
import {
  getDefaultApiBaseUrl,
  isFixturesAllowedByEnv,
  readStoredApiBaseUrl,
  writeStoredApiBaseUrl,
  writeStoredFixturesEnabled,
} from "./runtime-settings";

const STORAGE_KEY = "aura_acting_user_id";

interface RoleContextValue {
  users: SeededUser[];
  sessionUser: SeededUser | null;
  /** True once the first sign-in check with the server has answered. */
  sessionChecked: boolean;
  actingUserId: string;
  actingUser: SeededUser | null;
  setActingUserId: (id: string) => void;
  loginWithPassword: (userId: string, password: string) => Promise<{ ok: boolean; error: string | null }>;
  signOut: () => Promise<void>;
  loadingUsers: boolean;
  usersError: string | null;
  apiMeta: ApiMeta | null;
  setApiMeta: (meta: ApiMeta | null) => void;
  refreshUsers: () => Promise<void>;
  apiBaseUrl: string;
  setApiBaseUrl: (nextUrl: string) => void;
  resetApiBaseUrl: () => void;
  fixturesAllowed: boolean;
  syntheticEnabled: boolean;
  setSyntheticEnabled: (enabled: boolean) => void;
}

const RoleContext = createContext<RoleContextValue | null>(null);

function readSavedUserId(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function RoleProvider({ children }: { children: ReactNode }) {
  const [users, setUsers] = useState<SeededUser[]>([]);
  const [sessionUser, setSessionUser] = useState<SeededUser | null>(null);
  const [sessionChecked, setSessionChecked] = useState<boolean>(false);
  const [actingUserId, setActingUserIdState] = useState<string>("u-maker");
  const [loadingUsers, setLoadingUsers] = useState<boolean>(true);
  const [usersError, setUsersError] = useState<string | null>(null);
  const [apiMeta, setApiMeta] = useState<ApiMeta | null>(null);
  const [apiBaseUrl, setApiBaseUrlState] = useState<string>(() => getDefaultApiBaseUrl());
  const [fixturesAllowed] = useState<boolean>(() => isFixturesAllowedByEnv());
  const [syntheticEnabled, setSyntheticEnabledState] = useState<boolean>(false);

  const setActingUserId = useCallback((id: string) => {
    setActingUserIdState(id);
    try {
      window.localStorage.setItem(STORAGE_KEY, id);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const fetchAndApplyUsers = useCallback(async (restoreSaved: boolean, overrideBase?: string) => {
    const resp = await fetchApi<{ items: RawSeededUser[] }>("/api/v1/users", {
      baseUrl: overrideBase,
    });
    if (resp.envelope && resp.httpStatus === 200) {
      const items = (resp.envelope.result.items ?? []).map(normalizeSeededUser);
      setUsers(items);
      setApiMeta(resp.envelope.meta ?? null);
      setUsersError(null);
      if (items.length > 0) {
        const saved = restoreSaved ? readSavedUserId() : null;
        setActingUserIdState((current) => {
          const preferred = saved ?? current;
          if (items.some((u) => u.id === preferred)) {
            return preferred;
          }
          const fallback = items[0].id;
          try {
            window.localStorage.setItem(STORAGE_KEY, fallback);
          } catch {
            // Ignore
          }
          return fallback;
        });
      }
    } else {
      setUsers([]);
      setUsersError(resp.errorMessage ?? "Unable to load users from P1 API");
    }
    setLoadingUsers(false);
  }, []);

  const refreshSession = useCallback(async () => {
    const me = await getCurrentUser();
    if (me.httpStatus === 200 && me.envelope?.result?.user) {
      const normalized = normalizeSeededUser(me.envelope.result.user);
      setSessionUser(normalized);
      setActingUserId(normalized.id);
    } else {
      setSessionUser(null);
    }
    setSessionChecked(true);
  }, [setActingUserId]);

  const loginWithPassword = useCallback(
    async (userId: string, password: string) => {
      const resp = await loginUser(userId, password);
      if (resp.envelope?.meta) {
        setApiMeta(resp.envelope.meta);
      }
      if (resp.httpStatus === 200 && resp.envelope?.result?.user) {
        const normalized = normalizeSeededUser(resp.envelope.result.user);
        setSessionUser(normalized);
        setActingUserId(normalized.id);
        return { ok: true, error: null };
      }
      return { ok: false, error: resp.errorMessage ?? "Login failed" };
    },
    [setActingUserId],
  );

  const signOut = useCallback(async () => {
    await logoutUser(actingUserId);
    setSessionUser(null);
  }, [actingUserId]);

  const refreshUsers = useCallback(async () => {
    setLoadingUsers(true);
    setUsersError(null);
    await fetchAndApplyUsers(false);
    await refreshSession();
  }, [fetchAndApplyUsers, refreshSession]);

  const setApiBaseUrl = useCallback(
    (nextUrl: string) => {
      const normalized = writeStoredApiBaseUrl(nextUrl);
      setApiBaseUrlState(normalized);
      setLoadingUsers(true);
      void fetchAndApplyUsers(false, normalized);
    },
    [fetchAndApplyUsers],
  );

  const resetApiBaseUrl = useCallback(() => {
    const def = getDefaultApiBaseUrl();
    writeStoredApiBaseUrl(def);
    setApiBaseUrlState(def);
    setLoadingUsers(true);
    void fetchAndApplyUsers(false, def);
  }, [fetchAndApplyUsers]);

  // Example (SYNTHETIC) data is a choice for this visit only: live data shows by default on every load.
  const setSyntheticEnabled = useCallback((enabled: boolean) => {
    setSyntheticEnabledState(enabled && isFixturesAllowedByEnv());
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const storedBase = readStoredApiBaseUrl();
      setApiBaseUrlState(storedBase);
      writeStoredFixturesEnabled(false); // forget an example choice saved by an older version
      void fetchAndApplyUsers(true, storedBase);
      void refreshSession();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [fetchAndApplyUsers, refreshSession]);

  const actingUser = useMemo(
    () => sessionUser ?? users.find((u) => u.id === actingUserId) ?? null,
    [sessionUser, users, actingUserId],
  );

  const value = useMemo<RoleContextValue>(
    () => ({
      users,
      sessionUser,
      sessionChecked,
      actingUserId,
      actingUser,
      setActingUserId,
      loginWithPassword,
      signOut,
      loadingUsers,
      usersError,
      apiMeta,
      setApiMeta,
      refreshUsers,
      apiBaseUrl,
      setApiBaseUrl,
      resetApiBaseUrl,
      fixturesAllowed,
      syntheticEnabled,
      setSyntheticEnabled,
    }),
    [
      users,
      sessionUser,
      sessionChecked,
      actingUserId,
      actingUser,
      setActingUserId,
      loginWithPassword,
      signOut,
      loadingUsers,
      usersError,
      apiMeta,
      refreshUsers,
      apiBaseUrl,
      setApiBaseUrl,
      resetApiBaseUrl,
      fixturesAllowed,
      syntheticEnabled,
      setSyntheticEnabled,
    ],
  );

  return <RoleContext.Provider value={value}>{children}</RoleContext.Provider>;
}

export function useRole(): RoleContextValue {
  const ctx = useContext(RoleContext);
  if (!ctx) {
    throw new Error("useRole must be used inside RoleProvider");
  }
  return ctx;
}
