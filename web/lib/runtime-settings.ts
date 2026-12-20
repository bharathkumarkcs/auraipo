export const API_BASE_STORAGE_KEY = "aura_api_base_url";
export const FIXTURES_STORAGE_KEY = "aura_synthetic_fixtures";

export function getDefaultApiBaseUrl(): string {
  return normalizeApiBaseUrl(process.env.NEXT_PUBLIC_API_BASE ?? "");
}

export function isFixturesAllowedByEnv(): boolean {
  return (process.env.NEXT_PUBLIC_SYNTHETIC_FIXTURES ?? "true").toLowerCase() !== "false";
}

export function normalizeApiBaseUrl(raw: string): string {
  const trimmed = raw.trim().replace(/\/+$/, "");
  if (trimmed === "") {
    return "";
  }
  if (trimmed.startsWith("/")) {
    return trimmed;
  }
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return `${parsed.origin}${parsed.pathname.replace(/\/+$/, "")}`;
    }
  } catch {
    return "";
  }
  return "";
}

export function isValidApiBaseInput(raw: string): boolean {
  const trimmed = raw.trim();
  if (trimmed === "" || trimmed.startsWith("/")) {
    return !trimmed.includes(" ");
  }
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function readStoredApiBaseUrl(): string {
  if (typeof window === "undefined") {
    return getDefaultApiBaseUrl();
  }
  try {
    const saved = window.localStorage.getItem(API_BASE_STORAGE_KEY);
    if (saved !== null) {
      return normalizeApiBaseUrl(saved);
    }
  } catch {
    // Ignore storage restriction
  }
  return getDefaultApiBaseUrl();
}

export function writeStoredApiBaseUrl(url: string): string {
  const normalized = normalizeApiBaseUrl(url);
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(API_BASE_STORAGE_KEY, normalized);
    } catch {
      // Ignore storage restriction
    }
  }
  return normalized;
}

export function readStoredFixturesEnabled(): boolean {
  if (!isFixturesAllowedByEnv()) {
    return false;
  }
  if (typeof window === "undefined") {
    return false;
  }
  try {
    return window.localStorage.getItem(FIXTURES_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function writeStoredFixturesEnabled(enabled: boolean): boolean {
  const effective = isFixturesAllowedByEnv() ? enabled : false;
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(FIXTURES_STORAGE_KEY, effective ? "true" : "false");
    } catch {
      // Ignore storage restriction
    }
  }
  return effective;
}
