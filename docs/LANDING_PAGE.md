# Public landing page

The public home route is `/`; the working app home is `/app/`. `NEXT_PUBLIC_APP_URL` overrides the primary "Try it" destination. For a read-only static snapshot, set `NEXT_PUBLIC_SNAPSHOT_MODE=true` before building; the button opens `/tonbo-demo/`, an overview of the Tonbo development case. The separate `/sample-deal/` route uses synthetic values.

## Source and design choices

- The [official AU Small Finance Bank brand guide](https://www.au.bank.in/te/pdf/brand-identity/Brand-Guidelines.pdf) lists orange RGB 200, 68, 24 (`#c84418`) and purple RGB 66, 38, 94 (`#42265e`). Only these swatch colours inform the public page; no bank logo or bank mark is used. AURA's existing logo and purple remain the page's identity.
- Colour tokens are in `web/app/tokens.css`. Main checked contrast pairs: white on orange 4.89:1; white on purple 12.57:1; muted text on white 8.45:1; pale text on purple 9.51:1. All exceed WCAG AA for normal text.
- Inter and Space Grotesk are self-hosted under the SIL Open Font License. Licence texts are in `web/public/fonts/`.
- The original hero WebP was generated with the built-in image tool from this prompt: "Original anime-inspired editorial illustration with clean line art and flat fills. An adult South Asian bank analyst reads an unbranded prospectus while page-cited data cards become a tidy review note; a second adult reviewer checks nearby. Deep purple, orange and lavender palette. No text, logos, bank marks, watermark or named franchise style." Six original small SVG scenes are in `web/public/illustrations/pain-scenes.svg`.
- Walkthrough images come from `reports/walkthrough_screens/`, converted to WebP. They show synthetic demo data.

## Results and checks

`web/lib/landing-data.ts` reads the Markdown reports while Next.js builds. It fails the build when a required report row is missing. The landing page uses `reports/accuracy_unseen_rounds.md`, `accuracy_unseen_w6.md`, `baseline_comparison.md`, `scorecard.md`, `note_fill_samples.md` and `traceability_by_doc.md`. The Tonbo panel labels development results. The unseen panel labels the fresh W6 round and the AI-reviewed answer keys.

Local static export check: `npm run typecheck`, `npm run lint`, `npm test` (81 passed), `npm run build`, and `npm run check:no-external-hosts` passed. A local Chrome Lighthouse run on the static page measured performance 99, accessibility 100 and cumulative layout shift 0. These are local measurements, not a hosting claim.
