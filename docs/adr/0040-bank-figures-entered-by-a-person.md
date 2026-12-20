# ADR-0040: The bank's own figures are entered by a person

- **Status:** Accepted
- **Source:** Spec Section 3 (exposure snapshot for CME, issuer and annual limits); ADR-0039
  (public regulatory pack)

## Context
The public regulatory pack (ADR-0039) checks limits set by the Banking Regulation Act s.19(2) and
by RBI (capital market exposure, single and group exposure). Each check compares a limit with a
percentage that only the bank knows, for example its capital market exposure as a share of its
Tier 1 capital. The Spec expects these figures in a dated exposure snapshot fed from bank systems.
No feed exists and the bank package will not arrive, so no code path wrote these figures.

## Decision
1. A new route `PUT /api/v1/deals/{deal_id}/bank-figures` lets a person (maker or checker, never
   the AI) type the figures with an as-on date. `GET` on the same path lists the figures the loaded
   packs need and the latest values entered.
2. Only the `bank.*` inputs that the loaded packs read are accepted. Each value is a plain decimal
   percentage from 0 to 100 with at most six decimal places, stored as text and read as `Decimal`.
   The as-on date cannot be in the future (in Indian time), and cannot be older than the figures
   already entered, so the newest entry is always the one the checks use.
3. Every save is a **new** dated exposure snapshot; earlier snapshots are never changed. Each row
   records who entered it and when. The save is written to the audit trail
   (`BANK_FIGURES_ENTERED`) with the earlier and new values.
4. Bank figures and the exposure summary share the snapshot table but are read apart: `bank.*`
   rows come from the newest snapshot that has them; other rows from the newest snapshot that has
   those. Saving one never hides the other.
5. A figure counts as accepted only when its snapshot has the matching audit event, written by an
   active person, with the same value. Any other `bank.*` row (a script, an import, a direct
   database write) goes to manual review.
6. Nothing is defaulted; the screen shows only values a person entered before. A figure not entered keeps its check at "can't check yet"
   (`BANK_FIGURE_REQUIRED`). The public pack is still never `COMPLIANT` (ADR-0039).

## Consequences
- The five bank-figure checks in the public pack can now give a result once a person enters the
  figures. The figures are the bank's responsibility; the screen says so.
- A later feed from bank systems can write the same rows; the checks do not change.
- The latest entry holds only what was entered in that save; the screen pre-fills the earlier
  values so a person re-saves them. A figure left empty goes back to "can't check yet".
- No age limit is set on the figures: regulation gives none, and inventing one is not allowed.
  The as-on date is shown with every result so a reviewer can judge it; the bank can add a limit
  (`stale_after_days`) in its own pack.
