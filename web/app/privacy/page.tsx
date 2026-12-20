import { AppShell } from "../../components/AppShell";
import { LegalPending, LegalSection } from "../../components/legal";
import { PageHead } from "../../components/x";

export default function PrivacyPage() {
  return (
    <AppShell title="Privacy">
      <PageHead title="Privacy" sub="What Aura IPO stores, where it keeps it, and what can leave the server." />
      <div className="legal">
        <LegalPending marker="TO BE WRITTEN BY LEGAL" what="privacy policy" />

        <LegalSection icon="folder" title="What is stored">
          <ul className="legal-list">
            <li>The offer documents you upload, and what is read from them.</li>
            <li>Your decisions: accepted and corrected values, reasons, sign-offs and approvals.</li>
            <li>A history of every action, with who did it and when. Entries are chained so a change can be detected.</li>
            <li>Account names, roles and password hashes. Passwords themselves are never stored.</li>
          </ul>
        </LegalSection>

        <LegalSection icon="bank" title="Where it is kept">
          <p>
            Everything stays in the server&rsquo;s own data folder and database. Nothing is sent to an outside analytics or
            tracking service. Your browser keeps only small settings such as the colour theme and who you are acting as.
          </p>
        </LegalSection>

        <LegalSection icon="sparkles" title="AI reading">
          <p>
            AI reading is off unless the server is set up for it. When it is on, it sends only the text of the two to five
            pages it needs, and only from documents marked Public, to the AI service the server is set up with. Only the
            AI&rsquo;s short answer is stored, never the key.
          </p>
        </LegalSection>

        <LegalSection icon="shield" title="Who can see what">
          <p>
            Analysts see only their own deals. Checkers, approvers, reviewers, policy owners, admins and auditors see every
            deal. Confidential documents open only for checkers, approvers, policy owners, admins and auditors, and Restricted
            documents open for nobody. The AI account cannot see any deal list. Roles and access has the full table.
          </p>
        </LegalSection>
      </div>
    </AppShell>
  );
}
