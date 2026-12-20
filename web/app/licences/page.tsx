import { AppShell } from "../../components/AppShell";
import { LegalPending, LegalSection } from "../../components/legal";
import { Badge, PageHead } from "../../components/x";

const CORE_STACK_LICENCES = [
  { component: "FastAPI", licence: "MIT", layer: "Server" },
  { component: "SQLAlchemy", licence: "MIT", layer: "Database access" },
  { component: "Alembic", licence: "MIT", layer: "Database updates" },
  { component: "pdfplumber and pdfminer.six", licence: "MIT", layer: "Reading PDF words and tables" },
  { component: "pypdfium2", licence: "Apache-2.0 or BSD-3-Clause, plus PDFium notices", layer: "Drawing PDF pages" },
  { component: "RapidOCR and onnxruntime", licence: "Apache-2.0 and MIT", layer: "Reading scanned pages" },
  { component: "openpyxl", licence: "MIT", layer: "Excel working" },
  { component: "python-docx", licence: "MIT", layer: "Word note" },
  { component: "reportlab", licence: "BSD", layer: "PDF exception report" },
  { component: "Next.js and React", licence: "MIT", layer: "Web screens" },
  { component: "Inter font", licence: "SIL Open Font License 1.1", layer: "Typeface" },
];

const CARE = [
  {
    what: "certifi, pathspec, tqdm",
    licence: "MPL-2.0",
    note: "Used as installed, not modified. MPL only asks for source of files that are changed.",
  },
  {
    what: "opencv-python",
    licence: "Apache-2.0 (bundles LGPL FFmpeg)",
    note: "FFmpeg is loaded as a separate library and not modified.",
  },
  {
    what: "TAT-QA test data",
    licence: "CC BY 4.0",
    note: "Used for testing only. Credit to the TAT-QA authors is kept in LICENSES/.",
  },
  {
    what: "Docling layout and table models",
    licence: "Apache-2.0 and CDLA-Permissive-2.0",
    note: "Optional second reader. The weights are not shipped in this code.",
  },
];

export default function LicencesPage() {
  return (
    <AppShell title="Licences">
      <PageHead title="Licences" sub="What Aura IPO is built with, and the licence each part comes under." />
      <div className="legal">
        <LegalSection icon="lock" title="Aura IPO's own code">
          <p>
            The project does not have a licence file yet. Until one is chosen, nobody outside the team has permission to copy
            or reuse the code, even though the repository can be read. Choosing a licence is a decision for the legal team.
          </p>
        </LegalSection>

        <LegalSection icon="layers" title="Main open-source parts">
          <div className="table-wrap x-flush">
            <table className="data-table" aria-label="Open-source licences">
              <thead>
                <tr>
                  <th scope="col">Part</th>
                  <th scope="col">Used for</th>
                  <th scope="col">Licence</th>
                </tr>
              </thead>
              <tbody>
                {CORE_STACK_LICENCES.map((row) => (
                  <tr key={row.component}>
                    <td className="u-strong">{row.component}</td>
                    <td>{row.layer}</td>
                    <td>
                      <Badge tone="neutral">{row.licence}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted">
            All 148 Python packages, with versions, are in LICENCES.md. Notices for bundled material are in
            THIRD_PARTY_NOTICES.md and the LICENSES folder.
          </p>
        </LegalSection>

        <LegalSection icon="alert" title="Licences that need care">
          <ul className="legal-list">
            {CARE.map((c) => (
              <li key={c.what}>
                <b>{c.what}</b> <Badge tone="attn">{c.licence}</Badge>
                <br />
                <span className="muted">{c.note}</span>
              </li>
            ))}
          </ul>
        </LegalSection>

        <LegalSection icon="xCircle" title="Never used">
          <p>
            No PyMuPDF, MinerU or docxtpl, and no package under the GPL or AGPL or with an unknown licence. An automatic licence check
            runs on every code change. Code from repositories that have no licence is read for study only and never copied or
            shipped.
          </p>
        </LegalSection>

        <LegalSection icon="file" title="Offer documents">
          <p>
            Sample offer documents are public filings from SEBI, NSE, BSE and lead manager websites, kept for testing only.
            Each host has its own terms of use: check them before sharing the files outside the team. The public copy of
            this project ships without them.
          </p>
        </LegalSection>

        <LegalPending marker="TO BE WRITTEN BY LEGAL" what="licence notice" />
      </div>
    </AppShell>
  );
}
