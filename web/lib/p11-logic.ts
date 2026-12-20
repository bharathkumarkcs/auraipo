export interface GateStatusItem {
  name: string;
  status: "CLOSED" | "OPEN" | "PENDING" | "NOT_MEASURED";
}

export function canDecideConflict(
  selectedCandidateId: string | null,
  reason: string,
): boolean {
  if (!selectedCandidateId) {
    return false;
  }
  return reason.trim().length >= 10;
}

export function canCorrectField(reason: string): boolean {
  return reason.trim().length >= 5;
}

export function isFinalDownloadAllowed(gates: GateStatusItem[]): boolean {
  if (gates.length === 0) {
    return false;
  }
  return gates.every((g) => g.status === "CLOSED");
}

export function formatIndianNumber(rawDecimal: string): string {
  const trimmed = rawDecimal.trim();
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) {
    return rawDecimal;
  }
  const negative = trimmed.startsWith("-");
  const unsigned = negative ? trimmed.slice(1) : trimmed;
  const [intPart, fracPart] = unsigned.split(".");

  if (intPart.length <= 3) {
    return `${negative ? "-" : ""}${intPart}${fracPart !== undefined ? `.${fracPart}` : ""}`;
  }

  const lastThree = intPart.slice(-3);
  const rest = intPart.slice(0, -3);
  const groupedRest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  const formatted = `${groupedRest},${lastThree}`;
  return `${negative ? "-" : ""}${formatted}${fracPart !== undefined ? `.${fracPart}` : ""}`;
}
