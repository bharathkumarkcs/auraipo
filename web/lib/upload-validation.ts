export const MAX_UPLOAD_MB = 50;
export const ALLOWED_UPLOAD_EXTENSIONS = [".pdf"] as const;

export type UploadValidationResult =
  | { ok: true }
  | { ok: false; error: string };

export function validateUploadFile(
  file: { name: string; size: number },
  maxMb: number = MAX_UPLOAD_MB,
): UploadValidationResult {
  const name = file.name.trim();
  if (!name || name.includes("\0")) {
    return { ok: false, error: "Select a valid PDF file before uploading." };
  }
  if (name.includes("/") || name.includes("\\") || /^[A-Za-z]:/.test(name) || name.includes("..")) {
    return { ok: false, error: "File name cannot contain path separators or traversal sequences." };
  }

  const lower = name.toLowerCase();
  const lastDot = lower.lastIndexOf(".");
  const ext = lastDot >= 0 ? lower.slice(lastDot) : "";
  if (!ALLOWED_UPLOAD_EXTENSIONS.includes(ext as (typeof ALLOWED_UPLOAD_EXTENSIONS)[number])) {
    return {
      ok: false,
      error: `Unsupported file type (${ext || "none"}). Only .pdf files are accepted.`,
    };
  }

  if (file.size <= 0) {
    return { ok: false, error: "Selected file is empty (0 bytes)." };
  }

  const maxBytes = maxMb * 1024 * 1024;
  if (file.size > maxBytes) {
    return {
      ok: false,
      error: `Selected file exceeds the ${maxMb} MB client upload limit.`,
    };
  }

  return { ok: true };
}

export function formatRouteError(httpStatus: number, errorMessage: string | null): string {
  if (httpStatus === 404 || httpStatus === 501) {
    return `route not available (${httpStatus})`;
  }
  if (errorMessage && errorMessage.trim().length > 0) {
    return errorMessage;
  }
  return httpStatus === 0 ? "Network error contacting API" : `HTTP ${httpStatus}`;
}
