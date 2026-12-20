import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const OPENAPI_PATH = path.join(WEB_ROOT, "tests", "fixtures", "openapi.json");
const API_TS_PATH = path.join(WEB_ROOT, "lib", "api.ts");
const API_NEEDS_PATH = path.join(WEB_ROOT, "docs", "API_NEEDS.md");

/**
 * Calls intentionally served from client-side synthetic fixtures (never expected in openapi.json).
 * Format: "<METHOD> <normalized_path>": "SYNTHETIC"
 */
const SYNTHETIC_CALLS = new Map([
  // Currently all synthetic previews use in-memory fixtures (web/lib/synthetic-fixtures.ts)
  // rather than synthetic HTTP routes; mark any future synthetic route here as "SYNTHETIC".
]);

function normalizePath(rawPath) {
  const withoutBase = rawPath
    .replace(/^\$\{(?:baseUrl|activeBase)\}/, "")
    .split("?")[0]
    .trim();
  return withoutBase.replace(/\$\{[^}]+\}/g, "{param}").replace(/\{[^}]+\}/g, "{param}");
}

function loadOpenApiOperations() {
  const raw = JSON.parse(fs.readFileSync(OPENAPI_PATH, "utf8"));
  const ops = new Map();
  for (const [routePath, methods] of Object.entries(raw.paths ?? {})) {
    const norm = normalizePath(routePath);
    if (!ops.has(norm)) {
      ops.set(norm, new Set());
    }
    const set = ops.get(norm);
    for (const method of Object.keys(methods)) {
      set.add(method.toUpperCase());
    }
  }
  return ops;
}

function extractDirectFetchCallsFromApiTs(source) {
  const calls = [];
  const fetchRe = /fetch\(\s*(`[^`]+`|"[^"]+"|'[^']+')\s*(?:,\s*\{([\s\S]*?)\})?\s*\)/g;
  for (const match of source.matchAll(fetchRe)) {
    const rawArg = match[1].slice(1, -1);
    const opts = match[2] ?? "";
    // Skip generic wrapper fetch(`${baseUrl}${path}`, ...) inside fetchApi/fetchBinaryAsset
    if (rawArg.endsWith("${path}")) {
      continue;
    }
    const methodMatch = opts.match(/\bmethod\s*:\s*["']([A-Z]+)["']/);
    const method = methodMatch ? methodMatch[1].toUpperCase() : "GET";
    const norm = normalizePath(rawArg);
    if (norm.startsWith("/")) {
      calls.push({ method, path: norm, raw: rawArg, source: "lib/api.ts" });
    }
  }
  return calls;
}

function extractWrapperCallsFromFile(filePath, relLabel) {
  const source = fs.readFileSync(filePath, "utf8");
  const calls = [];
  const wrapperRe =
    /\b(fetchApi|fetchBinaryAsset|fetchMetricsPrometheus)\s*(?:<[\s\S]*?>)?\s*\(\s*(`[^`]+`|"[^"]+"|'[^']+')?(?:\s*,\s*\{([\s\S]*?)\})?\s*\)/g;
  for (const match of source.matchAll(wrapperRe)) {
    const fnName = match[1];
    if (fnName === "fetchMetricsPrometheus") {
      calls.push({
        method: "GET",
        path: "/metrics",
        raw: "/metrics?format=prometheus",
        source: relLabel,
      });
      continue;
    }
    if (!match[2]) {
      continue;
    }
    const rawArg = match[2].slice(1, -1);
    const opts = match[3] ?? "";
    let method = "GET";
    const methodMatch = opts.match(/\bmethod\s*:\s*["']([A-Z]+)["']/);
    if (methodMatch) {
      method = methodMatch[1].toUpperCase();
    } else if (/\bbody\s*:/.test(opts)) {
      method = "POST";
    }
    const norm = normalizePath(rawArg);
    if (norm.startsWith("/")) {
      calls.push({ method, path: norm, raw: rawArg, source: relLabel });
    }
  }
  return calls;
}

function collectAllWebSourceFiles() {
  const dirs = ["lib", "components", "app"].map((d) => path.join(WEB_ROOT, d));
  const files = [];
  function walk(dir) {
    if (!fs.existsSync(dir)) return;
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(full);
      } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
        files.push(full);
      }
    }
  }
  for (const d of dirs) walk(d);
  return files;
}

test("Contract: every HTTP call in web/lib/api.ts and web/ UI exists in OpenAPI schema", () => {
  assert.equal(fs.existsSync(OPENAPI_PATH), true, "openapi.json fixture must exist");
  const openApiOps = loadOpenApiOperations();
  const apiSource = fs.readFileSync(API_TS_PATH, "utf8");

  const directCalls = extractDirectFetchCallsFromApiTs(apiSource);
  assert.ok(directCalls.length >= 1, "Expected direct fetch call(s) in web/lib/api.ts");

  const wrapperCalls = [];
  for (const file of collectAllWebSourceFiles()) {
    const rel = path.relative(WEB_ROOT, file).replace(/\\/g, "/");
    if (rel === "lib/api.ts") continue;
    wrapperCalls.push(...extractWrapperCallsFromFile(file, rel));
  }
  assert.ok(wrapperCalls.length >= 10, "Expected at least 10 wired API calls across web/");

  const allCalls = [...directCalls, ...wrapperCalls];
  const missing = [];
  for (const call of allCalls) {
    const key = `${call.method} ${call.path}`;
    if (SYNTHETIC_CALLS.get(key) === "SYNTHETIC") {
      continue;
    }
    const methods = openApiOps.get(call.path);
    if (!methods || !methods.has(call.method)) {
      missing.push(`${key} (from ${call.source}: ${call.raw})`);
    }
  }

  assert.deepEqual(
    missing,
    [],
    `Web API calls missing from OpenAPI schema:\n${missing.join("\n")}`,
  );
});

test("Contract: web/docs/API_NEEDS.md tracks all unimplemented backend endpoints under Missing heading", () => {
  const md = fs.readFileSync(API_NEEDS_PATH, "utf8");
  assert.match(md, /^##\s+Missing in backend/m);

  const openApiOps = loadOpenApiOperations();
  const sectionIdx = md.search(/^##\s+Missing in backend/m);
  const missingSection = md.slice(sectionIdx);

  // Extract every backticked `METHOD /path` in the Missing table and verify it is truly absent from openapi.json
  const rows = [...missingSection.matchAll(/\|\s*`(GET|POST|PUT|PATCH|DELETE)\s+([^`\s?]+)(?:\?[^`]*)?`\s*\|/g)];

  for (const [, method, rawPath] of rows) {
    const norm = normalizePath(rawPath);
    const methods = openApiOps.get(norm);
    assert.equal(
      Boolean(methods && methods.has(method)),
      false,
      `Endpoint ${method} ${rawPath} is now in openapi.json and should move out of Missing table`,
    );
  }
});
