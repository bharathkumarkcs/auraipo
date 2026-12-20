// The Roles page shows a tick/cross table. It must match the backend PERMISSION_MATRIX exactly,
// so the page never promises a power the server refuses (or hides one it grants).
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const WEB_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const ROLES_PY = path.resolve(WEB_ROOT, "..", "backend", "app", "review", "roles.py");

function backendMatrix() {
  const src = fs.readFileSync(ROLES_PY, "utf8");
  const block = src.slice(src.indexOf("PERMISSION_MATRIX"), src.indexOf("CONFIDENTIALITY_MIN_ROLES"));
  const out = {};
  for (const m of block.matchAll(/Action\.(\w+):\s*frozenset\(\s*\{([^}]*)\}/g)) {
    out[m[1]] = [...m[2].matchAll(/Role\.(\w+)/g)].map((r) => r[1]).sort();
  }
  return out;
}

test("role permission table matches backend PERMISSION_MATRIX", async () => {
  const { PERMISSIONS } = await import("../lib/role-permissions.ts");
  const backend = backendMatrix();
  assert.equal(Object.keys(backend).length, 12, "parsed all 12 backend actions");
  const web = Object.fromEntries(PERMISSIONS.map((p) => [p.action, [...p.roles].sort()]));
  assert.deepEqual(web, backend);
});

test("roles page uses the shared permission table and explains admin powers", () => {
  const src = fs.readFileSync(path.join(WEB_ROOT, "components", "RoleSwitchView.tsx"), "utf8");
  assert.ok(src.includes("PERMISSIONS"), "RoleSwitchView must render the shared PERMISSIONS table");
  assert.ok(src.includes("What each role can do"));
  assert.ok(!src.includes('crumb="Advanced"'));
});
