/** Plain words used by the upload, facts and "facts that disagree" screens. Codes stay unchanged in the API. */

const GROUPS: Record<string, string> = {
  bs: "Balance sheet",
  cf: "Cash flow",
  fin: "Profit and loss",
  issue: "Issue details",
  issuer: "Company",
  offer: "Offer",
  holding: "Shareholding",
  capital: "Share capital",
  cap: "Capital structure",
  legal: "Legal",
  lockin: "Lock-in",
  objects: "Use of money raised",
  ratio: "Ratios",
  valuation: "Valuation",
  anchor: "Anchor investors",
  financials: "Profit and loss",
};

export function groupLabel(fieldKeyOrGroup: string): string {
  const head = fieldKeyOrGroup.split(".")[0];
  if (GROUPS[head]) return GROUPS[head];
  const text = head.replace(/[_-]+/g, " ").trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "Other";
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function shortDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return iso;
  const month = MONTHS[Number(m[2]) - 1] ?? m[2];
  return `${Number(m[3])} ${month} ${m[1]}`;
}

/** "FULL_YEAR:2025-03-31" -> "Year to 31 Mar 2025"; "STATIC" -> "" (no period). */
export function periodLabel(periodKey: string | null | undefined): string {
  const key = (periodKey || "").trim();
  if (!key || key === "STATIC") return "";
  const [kind, date] = key.split(":");
  const when = date ? shortDate(date) : "";
  switch (kind) {
    case "FULL_YEAR":
      return `Year to ${when}`;
    case "POINT":
      return `As at ${when}`;
    case "STUB":
      return `Part year to ${when}`;
    case "UNKNOWN":
      return when ? `Period ending ${when}` : "Period not clear";
    default:
      return when ? `${kind.toLowerCase()} ${when}` : key;
  }
}

const SCALES: Record<string, string> = {
  "1": "",
  "1000": "thousand",
  "100000": "lakh",
  "1000000": "million",
  "10000000": "crore",
};

/** The value as text with its scale word, for example "856.74 million". Never converts the number. */
const LIST_PREVIEW = 3;

/** A stored list (for example anchor investors) is shown as a short summary, not as raw JSON. */
function listSummary(v: string): string | null {
  if (!v.startsWith("[")) return null;
  let items: unknown;
  try {
    items = JSON.parse(v);
  } catch {
    return null;
  }
  if (!Array.isArray(items)) return null;
  if (items.length === 0) return "No entries";
  const names = items.map((item) =>
    item && typeof item === "object" ? String((item as { name?: unknown }).name ?? "entry") : String(item),
  );
  const more = names.length > LIST_PREVIEW ? `, and ${names.length - LIST_PREVIEW} more` : "";
  return `${names.length} entries: ${names.slice(0, LIST_PREVIEW).join(", ")}${more}`;
}

export function valueText(value: string | null | undefined, scale?: string | null, unit?: string | null): string {
  const v = (value ?? "").trim();
  if (!v) return "";
  const list = listSummary(v);
  if (list !== null) return list;
  const word = scale ? (SCALES[scale.trim()] ?? `x ${scale}`) : "";
  const tail = [word, unit && unit !== "INR" ? unit : ""].filter(Boolean).join(" ");
  return tail ? `${v} ${tail}` : v;
}

export function readerLabel(reader?: string | null): string {
  const r = (reader || "").toUpperCase();
  if (r === "A" || r === "RULE") return "Rule reader";
  if (r === "B") return "AI reader (suggestion)";
  if (r === "OCR") return "Read from a scanned page (check it)";
  if (r === "HUMAN") return "Person";
  return r || "Unknown";
}

export const DOC_TYPES: Array<{ value: string; label: string }> = [
  { value: "", label: "Work it out from the file" },
  { value: "RHP", label: "Red herring prospectus (RHP)" },
  { value: "DRHP", label: "Draft red herring prospectus (DRHP)" },
  { value: "PRICE_BAND_AD", label: "Price band advert" },
  { value: "ANCHOR_ALLOCATION", label: "Anchor allocation" },
  { value: "EXCHANGE_ISSUE_INFO", label: "Exchange issue information (NSE / BSE)" },
  { value: "POST_ANCHOR_PARAMETERS", label: "Post-anchor parameters" },
  { value: "EXCHANGE_FILING", label: "Exchange filing" },
  { value: "RATING_RATIONALE", label: "Rating rationale" },
  { value: "OTHER", label: "Other" },
];

export function docTypeLabel(code?: string | null): string {
  const hit = DOC_TYPES.find((d) => d.value && d.value === (code || "").toUpperCase());
  return hit ? hit.label.replace(/ \(.*\)$/, "") : code || "Not set";
}

/** Reads a downloaded image as a data: URL, because the page CSP allows data: images but not blob: URLs. */
export function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(reader.error ?? new Error("Could not read the page image"));
    reader.readAsDataURL(blob);
  });
}

export const isAiRole = (role?: string | null): boolean => role === "AI_ACTOR" || role === "AI";
