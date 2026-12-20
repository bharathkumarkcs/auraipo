"use client";

/** Light or dark theme. Light is the default; the choice is saved in the browser. */
import { useCallback, useSyncExternalStore } from "react";

const STORAGE_KEY = "aura_theme";
const CHANGE_EVENT = "aura-theme-change";

function isDark(): boolean {
  return document.documentElement.getAttribute("data-theme") === "dark";
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => window.removeEventListener(CHANGE_EVENT, onChange);
}

export function useTheme(): [boolean, () => void] {
  const dark = useSyncExternalStore(subscribe, isDark, () => false);
  const toggle = useCallback(() => {
    const next = !isDark();
    if (next) document.documentElement.setAttribute("data-theme", "dark");
    else document.documentElement.removeAttribute("data-theme");
    try {
      window.localStorage.setItem(STORAGE_KEY, next ? "dark" : "light");
    } catch {
      // Storage blocked: the theme still applies until the page reloads.
    }
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }, []);
  return [dark, toggle];
}
