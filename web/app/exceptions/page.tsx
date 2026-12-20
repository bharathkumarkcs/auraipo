import { AppShell } from "../../components/AppShell";
import { ExceptionsView } from "../../components/ExceptionsView";

export default function Page() {
  return (
    <AppShell title="Things to fix">
      <ExceptionsView />
    </AppShell>
  );
}
