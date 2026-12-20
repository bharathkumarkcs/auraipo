"use client";
/** Motion helpers for the public landing page. Auto-play stops when the visitor asks the OS for reduced motion. */
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

const CALM_QUERY = "(prefers-reduced-motion: reduce)";

function subscribeCalm(onChange: () => void): () => void {
  const media = window.matchMedia(CALM_QUERY);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}

/** True when the visitor prefers reduced motion; false during the static (server) render. */
function usePrefersCalm(): boolean {
  return useSyncExternalStore(subscribeCalm, () => window.matchMedia(CALM_QUERY).matches, () => false);
}

/**
 * Advances through `count` scenes every `intervalMs` while the block is on screen and not hovered or focused.
 * `playing` is false while paused, so progress bars can pause with it.
 */
export function useAutoAdvance<T extends HTMLElement>(count: number, intervalMs: number) {
  const ref = useRef<T>(null);
  const [active, setActive] = useState(0);
  const [held, setHeld] = useState(false);
  const [visible, setVisible] = useState(true);
  const calm = usePrefersCalm();

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => setVisible(entries.some((e) => e.isIntersecting)), { threshold: 0.2 });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const playing = visible && !held && !calm;

  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => setActive((i) => (i + 1) % count), intervalMs);
    return () => window.clearTimeout(timer);
  }, [playing, active, count, intervalMs]);

  const holdProps = {
    onPointerEnter: () => setHeld(true),
    onPointerLeave: () => setHeld(false),
    onFocus: () => setHeld(true),
    onBlur: () => setHeld(false),
  };

  return { ref, active, setActive, playing, holdProps };
}
