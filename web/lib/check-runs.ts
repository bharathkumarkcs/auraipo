/** Remembers the last bank-check run per deal in this browser, so Home can show its result without running it again. */

const PREFIX = "aura_last_check_run:";

export function rememberCheckRun(dealId: string, runId: string | null | undefined): void {
  if (!dealId || !runId) return;
  try {
    window.localStorage.setItem(PREFIX + dealId, runId);
  } catch {
    // Storage blocked: Home will ask the person to run the checks.
  }
}

export function lastCheckRun(dealId: string | null | undefined): string | null {
  if (!dealId) return null;
  try {
    return window.localStorage.getItem(PREFIX + dealId);
  } catch {
    return null;
  }
}
