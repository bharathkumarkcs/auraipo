/**
 * Bulk upload: pick many files at once and give each the document type its reader needs.
 *
 * The type comes from the file name first (scanned adverts and exchange pages have no text on
 * page one for the server to classify). An empty type means "let the server work it out from the
 * content".
 */

type NameRule = { pattern: RegExp; docType: string };

// Order matters: the more specific rule comes first (DRHP before RHP, post-anchor before anchor).
const NAME_RULES: NameRule[] = [
  { pattern: /post[\s_-]*anchor/i, docType: "POST_ANCHOR_PARAMETERS" },
  { pattern: /anchor/i, docType: "ANCHOR_ALLOCATION" },
  { pattern: /price[\s_-]*band|advert/i, docType: "PRICE_BAND_AD" },
  { pattern: /rating/i, docType: "RATING_RATIONALE" },
  { pattern: /issue[\s_-]*info/i, docType: "EXCHANGE_ISSUE_INFO" },
  { pattern: /(^|[^a-z])u?drhp([^a-z]|$)|draft[\s_-]*red[\s_-]*herring/i, docType: "DRHP" },
  { pattern: /(^|[^a-z])rhp([^a-z]|$)|red[\s_-]*herring/i, docType: "RHP" },
  { pattern: /abridged|announcement|reg[\s_-]*30|intimation|exchange[\s_-]*filing/i, docType: "EXCHANGE_FILING" },
];

// Upload order: the main offer document first, slow scanned adverts last.
const ORDER: Record<string, number> = {
  RHP: 0,
  DRHP: 1,
  EXCHANGE_ISSUE_INFO: 2,
  ANCHOR_ALLOCATION: 3,
  POST_ANCHOR_PARAMETERS: 4,
  RATING_RATIONALE: 5,
  EXCHANGE_FILING: 6,
  "": 7,
  PRICE_BAND_AD: 9,
};

export function guessDocType(fileName: string): string {
  const hit = NAME_RULES.find((rule) => rule.pattern.test(fileName));
  return hit ? hit.docType : "";
}

export type BulkFileLike = { name: string; size: number };
export type BulkItem<F extends BulkFileLike> = { file: F; docType: string };
export type BulkSkip = { name: string; reason: string };

export function planBulkUpload<F extends BulkFileLike>(
  files: readonly F[],
  maxMb: number,
): { accepted: BulkItem<F>[]; skipped: BulkSkip[] } {
  const seen = new Set<string>();
  const accepted: BulkItem<F>[] = [];
  const skipped: BulkSkip[] = [];
  for (const file of files) {
    const key = `${file.name}:${file.size}`;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      skipped.push({ name: file.name, reason: "not a PDF" });
    } else if (file.size > maxMb * 1024 * 1024) {
      skipped.push({ name: file.name, reason: `over ${maxMb} MB` });
    } else if (seen.has(key)) {
      skipped.push({ name: file.name, reason: "chosen twice" });
    } else {
      seen.add(key);
      accepted.push({ file, docType: guessDocType(file.name) });
    }
  }
  accepted.sort((a, b) => (ORDER[a.docType] ?? 8) - (ORDER[b.docType] ?? 8));
  return { accepted, skipped };
}
