# ADR-0039: Public regulatory pack used while bank policy is unavailable

- **Status:** Accepted
- **Source:** Spec Section 3 (policy as code) and Annex C (policy pack format); the bank will not
  supply its investment policy (`bank_package/` will not arrive)

## Context
Every bank rule in `mainboard.yaml` and `sme.yaml` is `TO_BE_MAPPED`, and the brief-stated pack
uses values from the problem statement. Without the bank's policy, most checks can only say
"can't check yet". Many limits that matter for an IPO decision are not bank choices: they are set
by SEBI (ICDR Regulations), the Securities Contracts (Regulation) Rules, the Banking Regulation
Act and RBI Directions. Those texts are public and official.

## Decision
1. **New pack status `PUBLIC_REFERENCE`.** It means "public regulation reference, not
   bank-approved". The engine evaluates its rules (like `BRIEF_STATED`), but:
   - the pack can never be approved (the approval route refuses it, and a file that names an
     approver is refused);
   - the overall result is never `COMPLIANT`: at best `CONDITIONAL`; any failed rule gives
     `BREACHED`; open items give `MANUAL_REVIEW`;
   - the run says "public regulation reference, not the bank's approved policy".
2. **Every number has a primary source.** `clause_ref` is a source id (`PUB.*`) from
   `policy/sources/public_regulatory_sources.yaml`, which records the URL, document title and
   official number, clause, exact quoted words and in-force status. The loader refuses a public
   pack that cites an unknown id, and refuses any `TO_BE_MAPPED` rule that carries a number.
   Secondary sources (news, law firms) are never cited.
3. **Two packs:** `public_regulatory.yaml` (`AU_IPO_MAINBOARD_PUBLIC`) and
   `public_regulatory_sme.yaml` (`AU_IPO_SME_PUBLIC`), because ICDR Chapter IX differs from
   Chapter II.
4. **Selection.** The default pack for a board is unchanged (`AU_IPO_<board>`; `mainboard.yaml`
   is untouched), so a bank pack from `POLICY_PACK_DIR` still replaces the default as before.
   The public packs appear in the existing pack selector (`GET /policy-packs` registers them) and
   are chosen there. A board's default never picks a public pack.
5. **Derived inputs.** Some regulatory tests need simple ratios that are not Annex B formulas
   (cap as a percent of floor, lot value at floor and cap, offer size and value, anchor bid gap,
   EBITDA by year). `app/policy/derived_inputs.py` works them out with `Decimal` from accepted
   facts, names every fact used, and passes on the weakest review state. When fresh shares are
   not extracted, offer shares use post-offer minus pre-offer shares (the change in share count).
6. **Two small engine features**, both generic: market-cap `tiers` (SCRR rule 19(2)(b) has six
   bands) and the scope `AT_LEAST_2_OF_LAST_3_FULL_YEARS` (ICDR regulation 229(6)).
7. **Bank figures.** Bank-side limits (BR Act s.19(2), RBI capital market exposure and large
   exposure limits) read `bank.*` inputs. Until a person enters them they show
   `NOT_YET_TESTABLE` / `BANK_FIGURE_REQUIRED`; they are never defaulted. For now they are read
   from the dated exposure snapshot rows (`{"key": "bank.…", "value": "…"}`); an entry screen is
   remaining work.
8. **Bank appetite stays `TO_BE_MAPPED`** (minimum rating, minimum market cap, stop-loss, issuer
   and annual limits, sector concentration). No regulation sets them; "industry practice" values
   are not used.

## Consequences
- Checks now give real pass or fail answers for public rules, each with a quoted source.
- Reviewers must read results as a reference. The UI badge says "Public regulation reference,
  not bank-approved". The AI still approves nothing.
- When the bank's policy arrives, it goes into `POLICY_PACK_DIR` (or `mainboard.yaml`); the
  public packs can stay as a second reference or be removed without code changes.
- The source register must be re-checked when SEBI or RBI amend a cited clause; each entry
  states the consolidated version it was read from.
- Tests: `tests/unit/policy/test_public_regulatory_pack.py`,
  `tests/unit/policy/test_public_derived_inputs.py`, route tests in
  `tests/unit/policy/test_policy_route.py`, and `web/tests/public_policy_pack.test.mjs`.
