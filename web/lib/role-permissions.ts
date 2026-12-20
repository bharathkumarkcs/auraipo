/** What each role may do, in plain words. A copy of the backend PERMISSION_MATRIX
 *  (backend/app/review/roles.py); tests/role_permissions.test.mjs fails if the two drift apart.
 *  The server is the one that enforces it: this table only explains it. */

export type RoleKey = "MAKER" | "CHECKER" | "APPROVER" | "REVIEWER" | "POLICY_OWNER" | "ADMIN" | "AUDITOR" | "AI";

export const ROLE_ORDER: RoleKey[] = ["MAKER", "CHECKER", "APPROVER", "REVIEWER", "POLICY_OWNER", "ADMIN", "AUDITOR", "AI"];

export interface RoleInfo {
  short: string;
  summary: string;
  cannot: string;
}

export const ROLE_INFO: Record<RoleKey, RoleInfo> = {
  MAKER: {
    short: "Analyst",
    summary: "Creates deals, uploads the offer document, reviews the facts and sends the working for checking.",
    cannot: "Cannot sign as checker, approve, or see other analysts' deals.",
  },
  CHECKER: {
    short: "Checker",
    summary: "Checks the facts and numbers, settles disagreements and signs off the working.",
    cannot: "Cannot sign off work they prepared themselves, or give final approval.",
  },
  APPROVER: {
    short: "Approver",
    summary: "Gives the final approval once every check and sign-off is done.",
    cannot: "Cannot change facts or numbers.",
  },
  REVIEWER: {
    short: "Reviewer",
    summary: "Risk and compliance: reads every deal and the history.",
    cannot: "Cannot change anything.",
  },
  POLICY_OWNER: {
    short: "Policy owner",
    summary: "Approves the bank's investment rule set.",
    cannot: "Cannot approve a rule set they wrote, or change deal facts.",
  },
  ADMIN: {
    short: "Admin",
    summary: "Looks after server settings and keys, and can create deals and run the reading.",
    cannot: "Cannot accept facts, sign off or approve: those stay with the deal team.",
  },
  AUDITOR: {
    short: "Auditor",
    summary: "Reads the history, replays past states and exports the record.",
    cannot: "Cannot change anything.",
  },
  AI: {
    short: "AI (read only)",
    summary: "Reads pages and drafts suggestions and note text for a person to check.",
    cannot: "Never accepts a value, settles a disagreement, signs, approves or sees a deal list.",
  },
};

export interface Permission {
  action: string;
  label: string;
  roles: RoleKey[];
}

export const PERMISSIONS: Permission[] = [
  { action: "CREATE_DEAL_OR_UPLOAD", label: "Create a deal or upload a document", roles: ["MAKER", "CHECKER", "ADMIN"] },
  { action: "RUN_PIPELINE", label: "Run the reading of a document", roles: ["MAKER", "CHECKER", "ADMIN", "AI"] },
  { action: "WRITE_CANDIDATES", label: "Suggest values read from the document", roles: ["MAKER", "CHECKER", "AI"] },
  { action: "ACCEPT_OR_CORRECT_VALUE", label: "Accept or correct a fact", roles: ["MAKER", "CHECKER"] },
  { action: "RESOLVE_CONFLICT", label: "Settle facts that disagree", roles: ["MAKER", "CHECKER"] },
  { action: "DRAFT_NOTE_SECTIONS", label: "Draft note text", roles: ["MAKER", "CHECKER", "AI"] },
  { action: "SUBMIT_MAKER", label: "Send the working for checking", roles: ["MAKER"] },
  { action: "SIGN_CHECKER", label: "Sign off as checker", roles: ["CHECKER"] },
  { action: "APPROVE_IC_READY", label: "Give final approval", roles: ["APPROVER"] },
  { action: "APPROVE_POLICY_PACK", label: "Approve the bank's rule set", roles: ["POLICY_OWNER"] },
  { action: "CHANGE_CONFIG_OR_KEYS", label: "Change server settings and keys", roles: ["ADMIN"] },
  {
    action: "READ_AUDIT_REPLAY_EXPORT",
    label: "Read, replay and export the history",
    roles: ["MAKER", "CHECKER", "APPROVER", "REVIEWER", "POLICY_OWNER", "ADMIN", "AUDITOR"],
  },
];

/** Who sees which deals and documents (backend/app/vault/access.py and CONFIDENTIALITY_MIN_ROLES). */
export const VISIBILITY: Array<{ label: string; roles: RoleKey[] }> = [
  { label: "Sees every deal (others see only their own)", roles: ["CHECKER", "APPROVER", "REVIEWER", "POLICY_OWNER", "ADMIN", "AUDITOR"] },
  { label: "Opens Internal documents", roles: ["MAKER", "CHECKER", "APPROVER", "REVIEWER", "POLICY_OWNER", "ADMIN", "AUDITOR"] },
  { label: "Opens Confidential documents", roles: ["CHECKER", "APPROVER", "POLICY_OWNER", "ADMIN", "AUDITOR"] },
];
