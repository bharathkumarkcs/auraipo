import { AppShell } from "../../components/AppShell";
import { Badge, Card, Empty, PageHead } from "../../components/x";

const CORE_STACK_LICENCES = [
  { component: "FastAPI", licence: "MIT", layer: "Server" },
  { component: "SQLAlchemy", licence: "MIT", layer: "Database access" },
  { component: "Alembic", licence: "MIT", layer: "Database updates" },
  { component: "pypdfium2", licence: "Apache-2.0 / BSD-3-Clause", layer: "Drawing PDF pages" },
  { component: "pdfplumber", licence: "MIT", layer: "Reading PDF words and tables" },
  { component: "RapidOCR (onnxruntime)", licence: "Apache-2.0 / MIT", layer: "Reading scanned pages" },
  { component: "Next.js & React", licence: "MIT", layer: "Web screens" },
  { component: "Inter font", licence: "SIL Open Font License 1.1", layer: "Typeface" },
];

export default function LicencesPage() {
  return (
    <AppShell title="Licences">
      <PageHead crumb="Advanced" title="Licences" sub="The open-source parts Aura IPO is built with, and their licences." />
      <Card title="Open-source parts" icon="file" total={CORE_STACK_LICENCES.length}>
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
      </Card>
      <Card title="Full notice text" icon="book" extra={<Badge tone="attn">Not written yet</Badge>}>
        <Empty title="TO BE WRITTEN BY LEGAL" icon="book">
          The full list is kept in LICENCES.md and THIRD_PARTY_NOTICES.md in the code.
        </Empty>
      </Card>
    </AppShell>
  );
}
