import { AppShell } from "../../components/AppShell";
import { Badge, Card, Empty, PageHead } from "../../components/x";

export default function TermsPage() {
  return (
    <AppShell title="Terms of use">
      <PageHead crumb="Public" title="Terms of use" sub="The rules for using Aura IPO. The legal team will write this page." />
      <Card title="Terms of use" icon="file" extra={<Badge tone="attn">Not written yet</Badge>}>
        <Empty title="TO BE WRITTEN BY LEGAL" icon="file">
          Aura IPO prepares a draft for review. It is not investment advice.
        </Empty>
      </Card>
    </AppShell>
  );
}
