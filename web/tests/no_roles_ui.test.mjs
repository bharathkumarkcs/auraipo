import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const shell = readFileSync(new URL("../components/AppShell.tsx", import.meta.url), "utf8");

test("the Advanced menu has no Roles and access page", () => {
  assert.ok(!shell.includes("Roles and access"));
  assert.ok(!shell.includes('href: "/role/"'));
});

test("the profile shows the person's name with no role switcher", () => {
  assert.ok(!shell.includes("<select"), "no role picker in the frame");
  assert.ok(!shell.includes("setActingUserId"), "the frame cannot switch the acting user");
});
