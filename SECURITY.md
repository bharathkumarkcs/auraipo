# Security Policy

## Reporting a Vulnerability
Do not open a public issue for security vulnerabilities. Report privately to the repository owner.

## Security Controls
- Secrets are stored in environment variables or the encrypted secret store (`SECRET_MASTER_KEY`). Never commit secrets.
- Uploaded PDFs and spreadsheets are validated for size, page count, MIME/magic bytes, path traversal, EICAR, and active PDF content.
- Document text is untrusted data and never executed as instructions; the AI actor cannot approve deals or mutate accepted values.
- All outputs carry the mandatory disclaimer: "Decision support only. Not investment advice."

## Confidential Material

**What is confidential.** Files supplied by the organiser and the bank (policy documents, filled workings, internal notes), the real policy clause references and thresholds, and any evaluation answers built from them. Public offer documents are not confidential, but they are downloaded, not stored in Git.

**Where it lives.** Only in folders that Git ignores, on the local machine:

| Folder | Setting | Holds |
|---|---|---|
| `bank_package/` | `BANK_PACKAGE_DIR` | Organiser files, read in place |
| `policy/packs/local/` | `POLICY_PACK_DIR` | Policy overlay packs with the real clause references |
| `eval/scoring/local/` | (none) | Local scores built from private answers |

Both settings appear in the admin console as read-only paths; change them only through the environment. Committed policy packs keep `TO_BE_MAPPED` clauses and synthetic numbers.

**What the guard checks.** `python tools/confidential_guard.py` fails when a tracked file sits in one of the folders above, when a new office or PDF file is tracked without an entry in `tools/confidential_allowlist.txt`, or when a tracked text file contains a phrase that only organiser documents carry. `--history` repeats the check over every commit. It runs:

- before every push, once `make hooks` has set `core.hooksPath` to `tools/githooks`;
- in the pull request workflow (`licence-gate` job, with full history);
- in the nightly workflow.

**Cloud rule.** A document labelled `CONFIDENTIAL` or `RESTRICTED` is never sent to an AI provider of kind `cloud`. The provider privacy gate in `backend/app/llm/privacy.py` enforces the label per provider; `backend/tests/security/test_confidential_controls.py` covers the rule over HTTP.
