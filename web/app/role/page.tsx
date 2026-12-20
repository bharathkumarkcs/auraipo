import { AppShell } from "../../components/AppShell";
import { RoleSwitchView } from "../../components/RoleSwitchView";

export default function RolePage() {
  return (
    <AppShell title="Roles and sign-in">
      <RoleSwitchView />
    </AppShell>
  );
}
