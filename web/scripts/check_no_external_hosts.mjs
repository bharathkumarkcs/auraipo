import fs from "node:fs";
import path from "node:path";

const URL_REGEX = /https?:\/\/[^\s"'`<>()\\]+/g;

const ALLOWED_LOCAL_OR_SPEC_URLS = new Set([
  "http://www.w3.org/2000/svg",
  "http://www.w3.org/1999/xhtml",
  "http://www.w3.org/1999/xlink",
  // An outbound repository navigation link does not load a remote asset.
  "https://github.com/bharathkumarkcs/auraipo",
]);

function isLocalhostUrl(url) {
  return (
    url.startsWith("http://localhost") ||
    url.startsWith("http://127.0.0.1") ||
    url.startsWith("https://localhost") ||
    url.startsWith("https://127.0.0.1")
  );
}

export function findExternalUrlsInText(content, filePath) {
  const hits = [];
  const matches = content.match(URL_REGEX) ?? [];
  for (const raw of matches) {
    const clean = raw.replace(/[.,;]+$/, "");
    if (isLocalhostUrl(clean)) {
      continue;
    }
    if (ALLOWED_LOCAL_OR_SPEC_URLS.has(clean)) {
      continue;
    }
    hits.push({ file: filePath, url: clean });
  }
  return hits;
}

function walkFiles(dir, extensions) {
  const results = [];
  if (!fs.existsSync(dir)) {
    return results;
  }
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (entry.name === "node_modules" || entry.name === ".next") {
        continue;
      }
      results.push(...walkFiles(full, extensions));
    } else if (extensions.some((ext) => entry.name.endsWith(ext))) {
      results.push(full);
    }
  }
  return results;
}

export function scanWebForExternalHosts(webRoot) {
  const violations = [];
  const sourceDirs = ["app", "components", "lib"].map((d) => path.join(webRoot, d));
  for (const dir of sourceDirs) {
    for (const file of walkFiles(dir, [".ts", ".tsx", ".css", ".js", ".mjs"])) {
      const text = fs.readFileSync(file, "utf8");
      violations.push(
        ...findExternalUrlsInText(text, path.relative(webRoot, file), { allowXmlNs: true }),
      );
    }
  }
  for (const cfg of ["next.config.ts", "eslint.config.mjs"]) {
    const cfgPath = path.join(webRoot, cfg);
    if (fs.existsSync(cfgPath)) {
      violations.push(
        ...findExternalUrlsInText(fs.readFileSync(cfgPath, "utf8"), cfg, { allowXmlNs: true }),
      );
    }
  }

  // Also inspect static export HTML/CSS assets if web/out exists
  const outDir = path.join(webRoot, "out");
  for (const file of walkFiles(outDir, [".html", ".css"])) {
    const text = fs.readFileSync(file, "utf8");
    violations.push(
      ...findExternalUrlsInText(text, path.relative(webRoot, file), { allowXmlNs: true }),
    );
  }
  return violations;
}

if (import.meta.url === `file://${process.argv[1]?.replace(/\\/g, "/")}` ||
    process.argv[1]?.endsWith("check_no_external_hosts.mjs")) {
  const webRoot = path.resolve(import.meta.dirname, "..");
  const violations = scanWebForExternalHosts(webRoot);
  if (violations.length > 0) {
    console.error("External host URLs detected in web/:");
    for (const v of violations) {
      console.error(`  ${v.file}: ${v.url}`);
    }
    process.exit(1);
  }
  console.log("no-external-hosts: OK (0 external URLs in web source and static export)");
}
