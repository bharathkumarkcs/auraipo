export type GateState = "CLOSED" | "OPEN" | "PENDING" | "NOT_MEASURED";

export interface GateInput {
  name: string;
  status: GateState;
  detail?: string;
}

export interface GateLightView {
  name: string;
  status: GateState;
  symbol: string;
  badgeText: string;
  toneClass: string;
  ariaLabel: string;
  detail: string;
}

export const DEFAULT_GATE_NAMES = [
  "Evidence",
  "Conflicts",
  "Calculations",
  "Policy",
  "Exceptions",
  "Review",
] as const;

export function buildGateLights(inputs?: GateInput[]): GateLightView[] {
  const source: GateInput[] =
    inputs && inputs.length > 0
      ? inputs
      : DEFAULT_GATE_NAMES.map((name) => ({
          name,
          status: "PENDING",
          detail: "Awaiting deal evaluation",
        }));

  return source.map((g) => {
    if (g.status === "CLOSED") {
      return {
        name: g.name,
        status: g.status,
        symbol: "[OK]",
        badgeText: "CLOSED",
        toneClass: "gate-closed",
        ariaLabel: `Gate ${g.name}: CLOSED`,
        detail: g.detail ?? "Ready",
      };
    }
    if (g.status === "OPEN") {
      return {
        name: g.name,
        status: g.status,
        symbol: "[!]",
        badgeText: "OPEN",
        toneClass: "gate-open",
        ariaLabel: `Gate ${g.name}: OPEN`,
        detail: g.detail ?? "Blocking issue open",
      };
    }
    if (g.status === "NOT_MEASURED") {
      return {
        name: g.name,
        status: g.status,
        symbol: "[--]",
        badgeText: "NOT_MEASURED",
        toneClass: "gate-pending",
        ariaLabel: `Gate ${g.name}: NOT_MEASURED`,
        detail: g.detail ?? "Not measured",
      };
    }
    return {
      name: g.name,
      status: "PENDING",
      symbol: "[..]",
      badgeText: "PENDING",
      toneClass: "gate-pending",
      ariaLabel: `Gate ${g.name}: PENDING`,
      detail: g.detail ?? "Pending",
    };
  });
}

export interface AiStatusBannerView {
  mode: string;
  chipText: string;
  chipSymbol: string;
  chipToneClass: string;
  showBanner: boolean;
  bannerBadge: string;
  bannerTitle: string;
  bannerMessage: string;
  bannerToneClass: string;
}

export function buildAiStatus(rawMode?: string | null): AiStatusBannerView {
  const mode = (rawMode || "off").trim().toLowerCase();

  if (mode === "primary_up" || mode === "cloud") {
    return {
      mode,
      chipText: `AI: ${mode === "primary_up" ? "PRIMARY" : "CLOUD"}`,
      chipSymbol: "[AI-OK]",
      chipToneClass: "pill-ok",
      showBanner: false,
      bannerBadge: "AI PRIMARY",
      bannerTitle: "Primary AI provider active",
      bannerMessage: "Cloud AI router is operating normally.",
      bannerToneClass: "ai-banner-info",
    };
  }

  if (mode === "local") {
    return {
      mode,
      chipText: "AI: LOCAL",
      chipSymbol: "[LOCAL]",
      chipToneClass: "pill-accent",
      showBanner: true,
      bannerBadge: "LOCAL MODE",
      bannerTitle: "Offline local model mode active",
      bannerMessage:
        "No document text leaves this host. Narrative drafts remain labelled AI DRAFT and checked by the numeric guard.",
      bannerToneClass: "ai-banner-warn",
    };
  }

  if (
    mode === "degraded" ||
    mode === "quota_out" ||
    mode === "budget_out" ||
    mode === "open" ||
    mode === "down"
  ) {
    const upper = mode.toUpperCase();
    return {
      mode,
      chipText: `AI: ${upper}`,
      chipSymbol: "[FAILOVER]",
      chipToneClass: "pill-error",
      showBanner: true,
      bannerBadge: `FAILOVER: ${upper}`,
      bannerTitle: `AI provider state is ${upper} — not on primary`,
      bannerMessage:
        "Deterministic-first extraction and exact Decimal calculations remain active; AI assistance is degraded or paused.",
      bannerToneClass: "ai-banner-error",
    };
  }

  return {
    mode: mode || "off",
    chipText: `AI: ${(mode || "off").toUpperCase()}`,
    chipSymbol: "[OFF]",
    chipToneClass: "pill-warn",
    showBanner: true,
    bannerBadge: `AI ${(mode || "off").toUpperCase()}`,
    bannerTitle: "AI router is OFF (Deterministic-First)",
    bannerMessage:
      "AI calls are disabled. Deterministic readers, exact Decimal formulas, and human review remain fully operational.",
    bannerToneClass: "ai-banner-warn",
  };
}

export interface RoleBadgeView {
  role: string;
  readOnly: boolean;
  badgeText: string;
  toneClass: string;
}

export function getRoleBadge(role?: string | null): RoleBadgeView {
  const normalized = (role || "UNKNOWN").trim().toUpperCase();
  if (normalized === "AI_ACTOR" || normalized === "AI") {
    return {
      role: normalized,
      readOnly: true,
      badgeText: "AI_ACTOR · READ-ONLY",
      toneClass: "pill-warn",
    };
  }
  if (normalized === "VIEWER" || normalized === "AUDITOR") {
    return {
      role: normalized,
      readOnly: true,
      badgeText: `${normalized} · READ-ONLY`,
      toneClass: "pill-neutral",
    };
  }
  return {
    role: normalized,
    readOnly: false,
    badgeText: `${normalized} · WRITE`,
    toneClass: "pill-accent",
  };
}
