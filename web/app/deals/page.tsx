import { AppShell } from "../../components/AppShell";
import { DealListView } from "../../components/DealListView";

export default function DealsPage() {
  return (
    <AppShell title="Deals">
      <DealListView />
    </AppShell>
  );
}
