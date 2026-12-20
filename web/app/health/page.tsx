import { AppShell } from "../../components/AppShell";
import { HealthMetricsView } from "../../components/HealthMetricsView";

export default function HealthPage() {
  return (
    <AppShell title="System health">
      <HealthMetricsView />
    </AppShell>
  );
}
