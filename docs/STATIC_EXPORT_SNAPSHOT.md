# Static web export snapshot: how to build and view it

The web app is configured for a static export (`web/next.config.ts`: `output: "export"`). The snapshot
contains only the screens and the public pages (sample deal on synthetic data, terms, privacy, licences,
scorecard). It holds no bank data and no API keys. It is a draft for review, not investment advice.

**Do not host it anywhere public without the owner's written OK.** These steps build it and view it on
your own machine only.

## Build
```
cd web
npm ci
npm run typecheck
npm run lint
npm test
npm run build                  # writes the static site to web/out/
npm run check:no-external-hosts
```
Set `NEXT_PUBLIC_SNAPSHOT_MODE=true` before `npm run build` to point the landing page's "Try it" button at the read-only Tonbo reference case (`/tonbo-demo/`). That overview uses public report results; the separate sample screens contain explicitly synthetic data.
`check:no-external-hosts` fails if the export links to any outside host (fonts, scripts, analytics).

## View locally
```
python -m http.server 8080 --bind 127.0.0.1 --directory web/out
```
Open http://127.0.0.1:8080/. Screens that need the API show their "not connected" state unless the
backend runs with `python run.py`. Public mode is enforced by the backend (`PUBLIC_MODE=true`) and is
not part of the static files.

## Hand over a snapshot
Zip `web/out/` with the commit id or working-tree note in the file name, and attach
`reports/public_release.md`. Hosting, a domain and any sharing outside the team need the owner's OK.
