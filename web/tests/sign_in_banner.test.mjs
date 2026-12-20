import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const read = (...parts) => fs.readFileSync(path.join(WEB_ROOT, ...parts), "utf8");

test("sidebar_shows_no_step_numbers", () => {
  const shell = read("components", "AppShell.tsx");
  assert.ok(!shell.includes("step-no"), "the sidebar must not print step numbers");
});

test("signed_out_pages_show_a_sign_in_link_instead_of_raw_auth_errors", () => {
  const shell = read("components", "AppShell.tsx");
  const ctx = read("lib", "role-context.tsx");
  assert.match(ctx, /sessionChecked/);
  assert.match(shell, /sessionChecked && !sessionUser/);
  assert.match(shell, /href="\/role\/"/);
  assert.match(shell, /You are not signed in/);
});

test("not_signed_in_errors_say_sign_in_not_server_down", async () => {
  const home = read("components", "home", "HomeView.tsx");
  assert.ok(!home.includes("Can&apos;t reach the server"), "home must not blame the server for every error");
  assert.match(home, /plainError\(summary\.error\)/);
  const x = read("components", "x.tsx");
  assert.match(x, /AUTH_REQUIRED\|401/);
});
