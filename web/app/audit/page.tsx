import { AppShell } from "../../components/AppShell";
import { AuditView } from "../../components/AuditView";

export default function AuditPage() {
  return (
    <AppShell title="History and audit">
      <AuditView />
    </AppShell>
  );
}
