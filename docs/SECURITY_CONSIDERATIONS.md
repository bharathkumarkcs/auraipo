# Security considerations

How AURA-IPO protects deals, documents and decisions. For the reporting address and the short control list, see `SECURITY.md`.

## Login and roles

| Control | How it works |
|---|---|
| Accounts | Local accounts. Passwords are hashed with salted `scrypt` from the Python standard library and are never logged or returned |
| Sessions | Signed, short-lived tokens (HMAC-SHA-256) in an `HttpOnly`, `SameSite=Strict` cookie, or as `Authorization: Bearer` for API clients |
| Failed logins | Rate limited and audited; the account locks after repeated failures |
| Header identity | `X-Acting-User` is honoured only when `ALLOW_ACTING_USER_HEADER` is on (tests and local demo); otherwise a request without a valid session gets 401 |
| Roles | Maker, checker, approver, reviewer, policy owner, admin, auditor and AI. Each route names the action it needs |
| Separation of duties | A checker cannot sign their own work. A conflict is resolved by a different user from the one who raised it, and needs a reason |
| AI account | Cannot log in with a password; read-only; can never approve, resolve, edit an accepted value or set a verdict |
| Single sign-on | Not built. The `Authenticator` interface in `backend/app/security/auth.py` is where it plugs in |

## Audit chain

- Every change to a deal writes an audit event: who, what, before, after and why.
- Each event carries the hash of the one before it, so editing or deleting a row breaks the chain. `GET /api/v1/deals/{deal_id}/audit/verify` recomputes it.
- Writers on one deal are serialised by a per-deal lock, so two people saving at once cannot fork the chain. A security test covers both tampering and concurrent writers.
- `POST /api/v1/deals/{deal_id}/replay` rebuilds the deal as it stood at an earlier moment, using only records that existed then.

## Confidentiality labels and the cloud rule

| Label | Who may see a document with it |
|---|---|
| `PUBLIC` | Every role |
| `INTERNAL` | Every human role |
| `CONFIDENTIAL` | Checker, approver, policy owner, admin, auditor |
| `RESTRICTED` | Treated as `CONFIDENTIAL` or higher |

- A document a user may not see is hidden. A deal they may not open returns "not found", so its existence is not revealed.
- **Cloud rule:** a document labelled `CONFIDENTIAL` or `RESTRICTED` is never sent to an AI provider of kind `cloud`. The privacy gate in `backend/app/llm/privacy.py` lets a provider see only the labels the console approved for it.
- AI is off by default (`LLM_MODE=off`). Every calculation, policy check and output works without it.

## Secrets

- Secrets come from the environment or from the encrypted secret store (`SECRET_MASTER_KEY`). Keys are write-only: the console can set, test or delete a key but never read it back, and a log-capture test checks that no key reaches the logs.
- `python tools/secret_scan.py` scans the tree; `python tools/public_release_check.py` treats any match not on the reviewed synthetic list as blocking.
- `.env` files, databases and generated outputs are ignored by Git.

## Private folders

- Organiser and bank material lives only in `bank_package/` (`BANK_PACKAGE_DIR`). The real policy clause references live only in `policy/packs/local/` (`POLICY_PACK_DIR`). Git ignores both folders.
- `python tools/confidential_guard.py` fails if a file from those folders, a new office or PDF file, or a phrase that only organiser documents carry, is tracked. It runs before every push (`make hooks`), in the pull request workflow over the full history, and nightly.

## Uploads and outbound calls

- Uploads are checked for size, page count, file type by content (not by name), path traversal, compressed bombs and active PDF content. Stored names are generated, never taken from the upload.
- Any outbound fetch goes through an SSRF guard that refuses private, loopback and link-local addresses, including after a redirect.
- Every route carries security headers and a rate limit; a test walks the whole API schema to confirm it.

## Third-party models and libraries

| What | What we record |
|---|---|
| AI providers | Provider kind (`local` or `cloud`), model id, prompt version, the labels it may see, and spend against a daily cap. Every AI call is metered; an output built with AI says so |
| Libraries | The software bill of materials (`docs/SBOM.json`, `python tools/gen_sbom.py`) and the licence list (`LICENCES.md`). `python tools/licence_gate.py` refuses banned and unknown-licence packages |
| Adapted code | Recorded in `THIRD_PARTY_NOTICES.md` |
| Known vulnerabilities | `pip-audit` and `npm audit --omit=dev` run in the security workflow |
