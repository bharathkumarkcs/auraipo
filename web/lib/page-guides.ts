/** Short "what is this page for" guides, one per screen, in plain words for a first-time user.
 *  `see` says what the page shows when the preloaded sample deal is chosen. */
export interface PageGuideText {
  purpose: string;
  steps: string[];
  see: string;
}

/** The deal name tools/demo_preload.py gives the preloaded sample. */
export const SAMPLE_DEAL_NAME = "Tonbo Imaging (sample walkthrough)";

export const SAMPLE_DEAL_HINT = `To see a filled-in example, choose "${SAMPLE_DEAL_NAME}" in the deal box at the top.`;

/** The hint is only useful when the guide talks about the sample and the sample is not already open. */
export function sampleHintFor(seeText: string, currentDealName: string | null | undefined): string {
  if (!/sample/i.test(seeText) || currentDealName === SAMPLE_DEAL_NAME) return "";
  return SAMPLE_DEAL_HINT;
}

export const PAGE_GUIDES: Readonly<Record<string, PageGuideText>> = {
  "/": {
    purpose: "Your starting point. It shows where the deal you are working on stands.",
    steps: [
      "Press New deal to start an IPO, or pick one in the deal box at the top.",
      "Read the four number tiles: deals, facts to review, facts that disagree, things to fix.",
      "\"Can the bank invest?\" gives the checks' answer in one line. It is a draft; people decide.",
      "Drop the offer document (RHP) in the upload box to start reading it.",
    ],
    see: "With the sample deal: hundreds of facts read, some already accepted, and an answer from the bank checks.",
  },
  "/deals": {
    purpose: "The list of every IPO deal. Open one to work on it or change its settings.",
    steps: [
      "Search or sort the table. Click a row to open its details under it.",
      "Press \"Work on this deal\" to make it the current deal for every page.",
      "Change the board (Main board or SME) or the bank policy pack in the settings.",
    ],
    see: "With the sample deal: the sample walkthrough row, with its template and status.",
  },
  "/deal-room": {
    purpose: "Step 1. Upload the offer document and any supporting papers, and let Aura read them.",
    steps: [
      "Drop a PDF and choose what kind of document it is (RHP, price band advert and so on).",
      "Watch the progress bar while Aura reads every page.",
      "The table lists each document with its pages and how many facts were found.",
    ],
    see: "With the sample deal: the RHP (554 pages) and the price band advert, both read.",
  },
  "/evidence-map": {
    purpose: "Step 2. Check each fact Aura read, against the page it came from.",
    steps: [
      "Click a fact to see every reading of it and the page number.",
      "Press \"Use this value\" if it is right, or type the correct value with a reason.",
      "Use \"Not in document\" when the document does not give the fact.",
      "Page viewer shows the page itself. Market data keeps outside prices with their source.",
    ],
    see: "With the sample deal: key facts such as the price band, lot size and profit are already accepted (marked as done by the preload script); the rest wait for you.",
  },
  "/conflict-court": {
    purpose: "When the document gives two different values for one fact, you choose the right one here.",
    steps: [
      "Open a row to see both values side by side, each with its page.",
      "Pick the right one and say why (at least 10 letters).",
      "Both values are kept for the record; only your choice is used.",
    ],
    see: "Most real documents agree with themselves, so this list is often empty. Press \"Show SYNTHETIC example\" to see how a choice looks.",
  },
  "/calculations": {
    purpose: "Step 3. The bank's rule checks and the key numbers, worked out exactly from accepted facts.",
    steps: [
      "Bank checks: press Run checks. Each rule says Pass, Fail, Needs review or Can't check yet, with the reason.",
      "Numbers: choose a price (lowest, highest or final) and press Work out numbers.",
      "Click any row to see which facts and pages it used.",
    ],
    see: "With the sample deal: market value at the top price matches the figure in the price band advert. Checks that need the bank's own limits say \"Can't check yet\".",
  },
  "/exceptions": {
    purpose: "Everything still missing, disagreeing or failing, in one list.",
    steps: [
      "Filter by kind or how serious it is.",
      "Open an item to see what it is about and fix it on the page it points to.",
      "Close an item only with a reason; the reason is kept in the history.",
    ],
    see: "With the sample deal: the facts and limits still missing before a final note.",
  },
  "/outputs": {
    purpose: "Step 4. Build and download the Excel working, the Word and PDF note, the exception report and the audit trail.",
    steps: [
      "Press Build all drafts, then Download draft on any file.",
      "The gates show what must be done before a final copy: facts accepted, checks run, sign-offs.",
      "Drafts carry a DRAFT mark. They support a decision; they are not advice.",
    ],
    see: "With the sample deal: all five draft files are built and ready to download.",
  },
  "/audit": {
    purpose: "Who did what, and when. The history cannot be changed without it showing.",
    steps: ["Check the history is unbroken.", "Compare two versions of the deal, or replay it as it was."],
    see: "With the sample deal: each upload, accepted fact and run, in order.",
  },
  "/health": {
    purpose: "Is the system working? Queues, failed jobs and the AI setting.",
    steps: ["Look for failed or stuck jobs.", "Confirm AI reading is off or on, as expected."],
    see: "Shows the live state of this computer's server.",
  },
  "/scorecard": {
    purpose: "How well the reader does against checked answers.",
    steps: ["Read each score against its target.", "Low scores show where reading needs work."],
    see: "Scores come from the evaluation runs, not from the sample deal.",
  },
  "/role": {
    purpose: "Choose who you are acting as: analyst, checker, approver and so on.",
    steps: ["Pick a person to see what they may do.", "The AI account can only read; it never approves."],
    see: "For local demos only. A real sign-in comes later.",
  },
  "/sample-deal": {
    purpose: "A short tour of a whole deal, step by step, using public sample papers.",
    steps: ["Follow the steps in order.", "Each step links to the page where it happens."],
    see: "Use it with the preloaded sample deal.",
  },
};

/** The guide for a path such as "/deals/" or "/deals". */
export function guideFor(pathname: string | null): PageGuideText | null {
  if (!pathname) return null;
  const key = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return PAGE_GUIDES[key] ?? null;
}
