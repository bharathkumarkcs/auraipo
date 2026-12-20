"""Scripted reviewer walk-through over HTTP on a running local server (standard library only).

Usage: python tools/walkthrough.py --deal <deal id> [--base URL] [--out reports/walkthrough.md]
Needs ALLOW_ACTING_USER_HEADER=true. Local hosts only. Steps: correct with a reason, refusals
(no reason, AI account, maker as checker), resolve a conflict if one is open, run calculations
and checks, build outputs, approve as checker, regenerate, version history, audit verify and
export. Prints PASS or FAIL per step; exit code 1 if any step fails. Edits the deal it is given.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

LOCAL = {"127.0.0.1", "localhost"}


class Client:
    def __init__(self, base: str) -> None:
        if urllib.parse.urlparse(base).hostname not in LOCAL:
            raise SystemExit("local hosts only")
        self.base = base.rstrip("/")

    def call(
        self, method: str, path: str, user: str, body: Any = None
    ) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("X-Acting-User", user)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                raw = resp.read()
                code = resp.status
        except urllib.error.HTTPError as err:
            raw, code = err.read(), err.code
        try:
            return code, json.loads(raw)
        except ValueError:
            return code, raw


def result(payload: Any) -> Any:
    return payload.get("result") if isinstance(payload, dict) else None


def message(payload: Any) -> str:
    inner = result(payload)
    if isinstance(inner, dict):
        return str(inner.get("message", ""))[:120]
    return ""


def pick_numeric_field(
    c: Client, d: str, fields: list[dict[str, Any]]
) -> tuple[str, str, str]:
    """First accepted field whose candidate is a plain number: (key, value, unit)."""
    for f in fields:
        if f["state"] != "ACCEPTED":
            continue
        cands = result(
            c.call(
                "GET", f"{d}/evidence/fields/{f['field_key']}/candidates", "u-maker"
            )[1]
        )
        for cand in (cands or {}).get("candidates", []):
            value = str(cand.get("value") or "")
            if value.replace(".", "", 1).isdigit():
                return f["field_key"], value, str(cand.get("unit") or "INR")
    raise SystemExit("no accepted numeric field on this deal")


def run(deal: str, base: str) -> list[tuple[str, bool, str]]:
    c = Client(base)
    d = f"/api/v1/deals/{deal}"
    steps: list[tuple[str, bool, str]] = []

    def step(name: str, fn: Callable[[], tuple[bool, str]]) -> None:
        try:
            ok, note = fn()
        except (
            Exception
        ) as err:  # noqa: BLE001 - a failed step is reported, never hidden
            ok, note = False, f"{type(err).__name__}: {err}"
        steps.append((name, ok, note))
        print(("PASS " if ok else "FAIL ") + name + " - " + note, flush=True)

    fields = result(c.call("GET", f"{d}/evidence/fields", "u-maker")[1])["groups"]
    flat = [f for g in fields for f in g["fields"]]
    key, target_value, target_unit = pick_numeric_field(c, d, flat)
    base_path = f"{d}/evidence/fields/{key}"

    def refuse_no_reason() -> tuple[bool, str]:
        code, _ = c.call(
            "POST", f"{base_path}/correct", "u-maker", {"value": "1", "unit": "INR"}
        )
        return code in (400, 422), f"HTTP {code} without a reason"

    def refuse_ai() -> tuple[bool, str]:
        body = {"value": "1", "unit": "INR", "reason": "x"}
        code, _ = c.call("POST", f"{base_path}/correct", "u-ai", body)
        return code in (401, 403), f"HTTP {code} for the AI account"

    def correct() -> tuple[bool, str]:
        body = {
            "value": target_value,
            "unit": target_unit,
            "reason": "Walk-through: same value re-entered with a reason",
        }
        code, reply = c.call("POST", f"{base_path}/correct", "u-maker", body)
        return code == 200, f"HTTP {code} {message(reply)}"

    step("Correct without a reason is refused", refuse_no_reason)
    step("AI account cannot correct", refuse_ai)
    step("Maker corrects with a reason", correct)

    def conflict() -> tuple[bool, str]:
        items = result(c.call("GET", f"{d}/conflicts", "u-checker")[1]) or {}
        open_items = [
            i
            for i in items.get("items", [])
            if (i.get("status") or i.get("state") or "OPEN") == "OPEN"
            and i.get("candidate_ids")
        ]
        if not open_items:
            return True, "no open conflict on this deal (nothing to resolve)"
        item = open_items[0]
        cid = item.get("conflict_id") or item.get("id")
        pick = item["candidate_ids"][0]
        code, _ = c.call(
            "POST",
            f"/api/v1/conflicts/{cid}/decision",
            "u-checker",
            {"chosen_candidate_id": pick, "reason": ""},
        )
        refused = code in (400, 422)
        code2, _ = c.call(
            "POST",
            f"/api/v1/conflicts/{cid}/decision",
            "u-checker",
            {
                "chosen_candidate_id": pick,
                "reason": "Walk-through: checker choice with a written reason",
            },
        )
        return (
            refused and code2 == 200,
            f"{item.get('field_key')}: no reason HTTP {code}, with reason HTTP {code2}",
        )

    step("Conflict needs a reason, then resolves", conflict)
    step(
        "Run calculations",
        lambda: (
            (r := c.call("POST", f"{d}/calculations/run", "u-maker", {}))[0] == 200,
            f"HTTP {r[0]}",
        ),
    )
    step(
        "Run policy checks",
        lambda: (
            (r := c.call("POST", f"{d}/compliance/run", "u-maker", {}))[0] == 200,
            f"HTTP {r[0]}",
        ),
    )
    step(
        "Build outputs",
        lambda: (
            (r := c.call("POST", f"{d}/outputs/all", "u-maker", {}))[0] == 200,
            f"HTTP {r[0]}",
        ),
    )
    step(
        "Maker cannot sign as checker",
        lambda: (
            (
                r := c.call(
                    "POST",
                    f"{d}/reviews",
                    "u-maker",
                    {
                        "role": "CHECKER",
                        "decision": "APPROVED",
                        "comment": "Walk-through: maker tries to sign as checker",
                    },
                )
            )[0]
            in (400, 403, 409),
            f"HTTP {r[0]} {message(r[1])}",
        ),
    )
    step(
        "Checker approves",
        lambda: (
            (
                r := c.call(
                    "POST",
                    f"{d}/reviews",
                    "u-checker",
                    {
                        "role": "CHECKER",
                        "decision": "APPROVED",
                        "comment": "Walk-through: checker approval",
                    },
                )
            )[0]
            == 200,
            f"HTTP {r[0]} {message(r[1])}",
        ),
    )
    step(
        "Regenerate outputs",
        lambda: (
            (r := c.call("POST", f"{d}/outputs/all", "u-maker", {}))[0] == 200,
            f"HTTP {r[0]}",
        ),
    )

    def versions() -> tuple[bool, str]:
        code, body = c.call("GET", f"{d}/versions", "u-maker")
        return code == 200, f"HTTP {code}, {len(json.dumps(body))} bytes of history"

    step("Version history opens", versions)
    step(
        "Audit chain verifies",
        lambda: (
            (r := c.call("GET", f"{d}/audit/verify", "u-auditor"))[0] == 200
            and bool(
                json.dumps(r[1]).lower().count("true")
                or "ok" in json.dumps(r[1]).lower()
            ),
            f"HTTP {r[0]}",
        ),
    )
    step(
        "Audit log exports",
        lambda: (
            (r := c.call("GET", f"{d}/audit", "u-auditor"))[0] == 200,
            f"HTTP {r[0]}",
        ),
    )
    return steps


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--deal", required=True)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    steps = run(args.deal, args.base)
    if args.out:
        lines = [
            "# Scripted walk-through",
            "",
            "| Step | Result | Note |",
            "|---|---|---|",
        ]
        lines += [
            f"| {n} | {'PASS' if ok else 'FAIL'} | {note} |" for n, ok, note in steps
        ]
        args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all(ok for _, ok, _ in steps) else 1


if __name__ == "__main__":
    sys.exit(main())
