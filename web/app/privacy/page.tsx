import { AppShell } from "../../components/AppShell";
import { Badge, Card, Empty, PageHead } from "../../components/x";

export default function PrivacyPage() {
  return (
    <AppShell title="Privacy">
      <PageHead crumb="Public" title="Privacy" sub="How Aura IPO handles personal data. The legal team will write this page." />
      <Card title="Privacy policy" icon="shield" extra={<Badge tone="attn">Not written yet</Badge>}>
        <Empty title="TO BE WRITTEN BY LEGAL" icon="shield">
          Aura IPO prepares a draft for review. It is not investment advice.
        </Empty>
      </Card>
    </AppShell>
  );
}
