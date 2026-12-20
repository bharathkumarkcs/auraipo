"use client";

/** "What is this page for?" panel shown under each page title. It can be hidden for good with
 *  one button, and shown again from the same place; the choice is saved in the browser. */
import { usePathname } from "next/navigation";
import { useCallback, useSyncExternalStore } from "react";
import { useDeal } from "../lib/deal-context";
import { guideFor, sampleHintFor } from "../lib/page-guides";
import { Icon } from "./icons";

const STORAGE_KEY = "aura_hide_guides";
const CHANGE_EVENT = "aura-guides-change";

function readHidden(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "yes";
  } catch {
    return false;
  }
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function useGuidesHidden(): [boolean, (hide: boolean) => void] {
  const hidden = useSyncExternalStore(subscribe, readHidden, () => false);
  const set = useCallback((hide: boolean) => {
    try {
      window.localStorage.setItem(STORAGE_KEY, hide ? "yes" : "no");
    } catch {
      // Storage blocked: the choice lasts until the page reloads.
    }
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }, []);
  return [hidden, set];
}

export function PageGuide() {
  const guide = guideFor(usePathname());
  const [hidden, setHidden] = useGuidesHidden();
  const { deal } = useDeal();
  if (!guide) return null;
  if (hidden) {
    return (
      <p className="x-guide-off">
        <button type="button" className="btn-link" onClick={() => setHidden(false)}>
          <Icon name="info" size={14} /> Show what this page is for
        </button>
      </p>
    );
  }
  return (
    <section className="x-guide" aria-label="What this page is for">
      <div className="x-guide-head">
        <Icon name="book" size={16} />
        <b className="grow">What this page is for</b>
        <button type="button" className="btn btn-sm btn-ghost" onClick={() => setHidden(true)}>
          Hide guides
        </button>
      </div>
      <p className="x-guide-purpose">{guide.purpose}</p>
      <ol className="x-guide-steps">
        {guide.steps.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <p className="x-guide-see">
        <Icon name="eye" size={14} /> {guide.see} {sampleHintFor(guide.see, deal?.name)}
      </p>
    </section>
  );
}
