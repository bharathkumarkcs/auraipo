"use client";

/** The "?" next to each page title. Clicking it opens a short note on what the page is for. */
import { usePathname } from "next/navigation";
import { guideFor } from "../lib/page-guides";
import { HelpTip } from "./ui";

export function PageGuide() {
  const guide = guideFor(usePathname());
  if (!guide) return null;
  return (
    <HelpTip title="What this page is for" label="What this page is for">
      <span className="tip-p">{guide.purpose}</span>
      {guide.steps.length > 0 && (
        <ol className="tip-steps">
          {guide.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      )}
    </HelpTip>
  );
}
