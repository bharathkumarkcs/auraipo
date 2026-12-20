import { AppShell } from "../../components/AppShell";
import { CalculationSheetView } from "../../components/CalculationSheetView";

export default function Page() {
  return (
    <AppShell title="Numbers and checks">
      <CalculationSheetView />
    </AppShell>
  );
}
