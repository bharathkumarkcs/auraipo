import { AppShell } from "../../components/AppShell";
import { LegalPending, LegalSection } from "../../components/legal";
import { PageHead } from "../../components/x";

export default function TermsPage() {
  return (
    <AppShell title="Terms of use">
      <PageHead title="Terms of use" sub="What Aura IPO is for, and what it is not." />
      <div className="legal">
        <LegalPending marker="TO BE WRITTEN BY LEGAL" what="terms of use" />

        <LegalSection icon="info" title="What it is">
          <p>
            A tool that helps a bank&rsquo;s team appraise an IPO. It reads the offer document, links every number to its
            page, does the sums in code, checks the bank&rsquo;s rules and drafts the working files.
          </p>
        </LegalSection>

        <LegalSection icon="alert" title="What it is not">
          <ul className="legal-list">
            <li>It is not investment advice, and it never makes an investment decision.</li>
            <li>Every file it makes is a draft for review until the named people have signed it off.</li>
            <li>The AI only reads and drafts. It never accepts a value, signs, approves or sets a verdict.</li>
          </ul>
        </LegalSection>

        <LegalSection icon="users" title="Your part">
          <ul className="legal-list">
            <li>Check each value against its page before you accept it.</li>
            <li>Act only in the role you were given. Nobody can check or approve their own work.</li>
            <li>Upload only documents you are allowed to handle, and mark their confidentiality correctly.</li>
          </ul>
        </LegalSection>

        <LegalSection icon="scale" title="Example data">
          <p>Values marked SYNTHETIC are made up for demonstration. Never use them for a real appraisal.</p>
        </LegalSection>
      </div>
    </AppShell>
  );
}
