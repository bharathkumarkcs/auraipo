"use client";

/** The deal the person is working on. Every screen reads it, so the deal id is typed once, not on every page.
 *  Kept in the browser's local storage and read with useSyncExternalStore, so the static page and the
 *  browser agree on the first render. */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useSyncExternalStore, type ReactNode } from "react";
import { listDeals } from "./api";
import { useRole } from "./role-context";

const STORAGE_KEY = "aura_current_deal";
const CHANGE_EVENT = "aura-deal-change";

export interface CurrentDeal {
  id: string;
  name: string;
}

interface DealContextValue {
  deal: CurrentDeal | null;
  setDeal: (deal: CurrentDeal | null) => void;
}

const DealContext = createContext<DealContextValue | null>(null);

let cachedRaw: string | null = null;
let cachedDeal: CurrentDeal | null = null;

export function parseSavedDeal(raw: string | null): CurrentDeal | null {
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && typeof (parsed as CurrentDeal).id === "string") {
      const id = (parsed as CurrentDeal).id.trim();
      const name = String((parsed as CurrentDeal).name ?? "").trim();
      return id ? { id, name: name || id } : null;
    }
  } catch {
    // A broken saved value is ignored; the person picks a deal again.
  }
  return null;
}

function readSnapshot(): CurrentDeal | null {
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(STORAGE_KEY);
  } catch {
    raw = null;
  }
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedDeal = parseSavedDeal(raw);
  }
  return cachedDeal;
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

export function DealProvider({ children }: { children: ReactNode }) {
  const deal = useSyncExternalStore(subscribe, readSnapshot, () => null);

  const setDeal = useCallback((next: CurrentDeal | null) => {
    const clean = next && next.id.trim() ? { id: next.id.trim(), name: (next.name || next.id).trim() } : null;
    try {
      if (clean) window.localStorage.setItem(STORAGE_KEY, JSON.stringify(clean));
      else window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Storage can be blocked; nothing else to do.
    }
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }, []);

  // Once per page load, check the saved deal against this person's own deals: a deal from another
  // workspace (or a removed one) is forgotten. With nothing chosen and exactly one deal on file,
  // that deal is picked, so a first visit lands on real content. Several deals: the person chooses.
  const { actingUserId } = useRole();
  const checked = useRef(false);
  useEffect(() => {
    if (checked.current) return;
    checked.current = true;
    void listDeals(actingUserId).then((resp) => {
      if (resp.httpStatus !== 200) return;
      const items = resp.envelope?.result.items ?? [];
      const saved = readSnapshot();
      if (saved && items.some((d) => d.deal_id === saved.id)) return;
      setDeal(items.length === 1 ? { id: items[0].deal_id, name: items[0].name } : null);
    });
  }, [actingUserId, setDeal]);

  const value = useMemo(() => ({ deal, setDeal }), [deal, setDeal]);
  return <DealContext.Provider value={value}>{children}</DealContext.Provider>;
}

export function useDeal(): DealContextValue {
  const ctx = useContext(DealContext);
  if (!ctx) throw new Error("useDeal must be used inside DealProvider");
  return ctx;
}
