/** Short "what is this page for" notes, one per screen, opened from the "?" next to the page title.
 *  One line of purpose and at most three steps: only what a first-time user needs. */
export interface PageGuideText {
  purpose: string;
  steps: string[];
}

export const PAGE_GUIDES: Readonly<Record<string, PageGuideText>> = {
  "/": {
    purpose: "Where your current deal stands, at a glance.",
    steps: ["Press New deal to start, or pick a deal in the box at the top.", "Drop the offer document (RHP) in the upload box."],
  },
  "/deals": {
    purpose: "Every IPO deal you can see. Open a row to see its details.",
    steps: ["Click a row to open it.", "Press Work on this deal to use it on every page.", "Change the template or bank rule set under Settings."],
  },
  "/deal-room": {
    purpose: "Add the offer document and supporting papers. Aura reads every page.",
    steps: ["Choose a PDF and its document type.", "Press Upload and read, then wait for 100%."],
  },
  "/evidence-map": {
    purpose: "Check each fact Aura read against the page it came from.",
    steps: ["Open a fact to see its value and page.", "Use this value if it is right.", "Otherwise correct it, or mark it Not in document, with a reason."],
  },
  "/conflict-court": {
    purpose: "When the document gives two values for one fact, choose the right one.",
    steps: ["Open a row to compare the values and their pages.", "Choose one and say why."],
  },
  "/calculations": {
    purpose: "The bank's rule checks and the key numbers, worked out from accepted facts.",
    steps: ["Run checks to test every rule.", "Enter the bank's own figures for the exposure checks.", "Open a row to see the facts and pages it used."],
  },
  "/exceptions": {
    purpose: "Everything still missing, disagreeing or failing, in one list.",
    steps: ["Open an item to see what it needs.", "Fix it, or close it with a reason."],
  },
  "/outputs": {
    purpose: "Build and download the Excel working, the note, the exception report and the audit trail.",
    steps: ["Press Build all drafts.", "Download any file.", "The final copy unlocks when every item under Ready for final is done."],
  },
  "/audit": {
    purpose: "Who did what, and when. The record cannot be changed without it showing.",
    steps: ["Check the record is untouched.", "Compare two versions, or look back to a date."],
  },
  "/scorecard": {
    purpose: "How well the reader scores against checked answers.",
    steps: ["Read each score against its target."],
  },
  "/role": {
    purpose: "The people who use Aura, what each role may do, and sign-in.",
    steps: ["Press Act as on a person to work as them.", "The AI account can only read; it never approves."],
  },
  "/sample-deal": {
    purpose: "A read-only tour of a whole deal, step by step.",
    steps: ["Follow the steps in order.", "Each step links to the page where it happens."],
  },
};

/** The guide for a path such as "/deals/" or "/deals". */
export function guideFor(pathname: string | null): PageGuideText | null {
  if (!pathname) return null;
  const key = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return PAGE_GUIDES[key] ?? null;
}
