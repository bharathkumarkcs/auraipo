import { AppShell } from "../../components/AppShell";
import { ConflictCourtView } from "../../components/ConflictCourtView";

export default function ConflictCourtPage() {
  return (
    <AppShell title="Facts that disagree">
      <ConflictCourtView />
    </AppShell>
  );
}
