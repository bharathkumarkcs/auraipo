"""Acceptance check for one handover part.

Usage:
    python tools/accept.py --part 1|2|3|all [--wave 1|2] [--only name,name] [--list]

Each check prints PASS, FAIL or SKIPPED with a reason. The run ends with ACCEPTED only when no
check failed. Run it from anywhere inside the repository.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PY = sys.executable

PROGRESS_HEADINGS = (
    "## Done",
    "## Not done",
    "## Measured numbers",
    "## Decisions taken",
    "## Gold rows to review",
    "## Handed to another part",
    "## Open issues",
)
DATE_PATTERN = re.compile(r"\b20\d\d-\d\d-\d\d\b|\bDec(?:ember)?\s+\d{1,2}\b")


@dataclass(frozen=True)
class Part:
    key: str
    person: str
    prefixes: tuple[str, ...]
    migration_lane: str
    test_dirs: tuple[str, ...]
    required_files: tuple[str, ...]
    progress_file: str = "PROGRESS.md"
    headings: tuple[str, ...] = PROGRESS_HEADINGS


PARTS: dict[str, Part] = {
    "1": Part(
        key="1",
        person="ashish",
        prefixes=(
            "backend/app/reading/",
            "backend/app/vault/",
            "backend/app/extract/",
            "backend/app/llm/",
            "backend/app/rag/",
            "backend/app/ml/",
            "backend/app/api/routes_extract.py",
            "backend/app/api/routes_documents.py",
            "backend/app/api/routes_narrative.py",
            "backend/app/api/routes_evidence.py",
            "backend/app/api/routes_gold_label.py",
            "backend/tests/unit/reading/",
            "backend/tests/unit/vault/",
            "backend/tests/unit/extract/",
            "backend/tests/unit/llm/",
            "backend/tests/unit/rag/",
            "backend/tests/module/test_p2_routes.py",
            "backend/tests/module/test_page_source_real.py",
            "backend/tests/module/test_narrative_routes.py",
            "backend/tests/contract/test_routes_evidence.py",
            "backend/tests/contract/test_routes_gold_label.py",
            "eval/reading/",
            "eval/extract/",
            "eval/retrieval/",
            "eval/offline/",
            "fields/",
            "reports/",
        ),
        migration_lane="1",
        test_dirs=(
            "backend/tests/unit/reading",
            "backend/tests/unit/vault",
            "backend/tests/unit/extract",
            "backend/tests/unit/llm",
            "backend/tests/unit/rag",
        ),
        required_files=(),
    ),
    "2": Part(
        key="2",
        person="rahul",
        prefixes=(
            "backend/app/calc/",
            "backend/app/policy/",
            "backend/app/conflicts/",
            "backend/app/trust/",
            "backend/app/graph/",
            "backend/app/readiness/",
            "backend/app/outputs/",
            "backend/app/workflow/",
            "backend/app/api/routes_calculations.py",
            "backend/app/api/routes_conflicts.py",
            "backend/app/api/routes_policy.py",
            "backend/app/api/routes_outputs.py",
            "backend/app/api/routes_exceptions.py",
            "backend/app/api/routes_workflow.py",
            "backend/tests/unit/calc/",
            "backend/tests/unit/policy/",
            "backend/tests/unit/conflicts/",
            "backend/tests/unit/trust/",
            "backend/tests/unit/graph/",
            "backend/tests/unit/readiness/",
            "backend/tests/unit/outputs/",
            "backend/tests/unit/workflow/",
            "backend/tests/unit/quality/",
            "backend/tests/module/test_decision_",
            "backend/tests/contract/test_routes_workflow.py",
            "backend/tests/contract/test_routes_exceptions.py",
            "policy/packs/",
            "templates/",
            "eval/scoring/",
            "eval/mutation/",
            "eval/planted/",
            "eval/redteam/",
            "eval/scorecard.py",
            "reports/",
        ),
        migration_lane="2",
        test_dirs=(
            "backend/tests/unit/calc",
            "backend/tests/unit/policy",
            "backend/tests/unit/conflicts",
            "backend/tests/unit/trust",
            "backend/tests/unit/outputs",
            "backend/tests/unit/workflow",
            "backend/tests/unit/quality",
        ),
        required_files=("backend/tests/module/test_decision_walkthrough.py",),
    ),
    "3": Part(
        key="3",
        person="parul",
        prefixes=(
            "backend/app/security/",
            "backend/app/review/",
            "backend/app/models/",
            "backend/app/observability/",
            "backend/app/main.py",
            "backend/app/db.py",
            "backend/app/config.py",
            "backend/app/runtime_config.py",
            "backend/app/secret_store.py",
            "backend/app/errors.py",
            "backend/app/jobs.py",
            "backend/app/worker.py",
            "backend/app/api/envelope.py",
            "backend/app/api/middleware.py",
            "backend/app/api/deal_access.py",
            "backend/app/api/routes_admin.py",
            "backend/app/api/routes_audit.py",
            "backend/app/api/routes_jobs.py",
            "backend/app/api/routes_users.py",
            "backend/app/api/routes_deals.py",
            "backend/app/api/routes_observability.py",
            "backend/app/api/routes_auth.py",
            "backend/migrations/",
            "backend/tests/e2e/",
            "backend/tests/security/",
            "backend/tests/contract/",
            "backend/tests/conftest.py",
            "backend/tests/unit/test_",
            "backend/tests/module/test_jobs_outbox.py",
            "backend/tests/module/test_page_routes_access.py",
            "web/",
            ".github/",
            "Makefile",
            "Makefile.docker",
            "Dockerfile",
            "docker-compose.yml",
            "deploy/",
            "ops/",
            "run.py",
            "tools/",
            "samples/MANIFEST.json",
            "datasets/MANIFEST.json",
            "docs/",
            "README.md",
            "SECURITY.md",
        ),
        migration_lane="3",
        test_dirs=(
            "backend/tests/e2e",
            "backend/tests/security",
            "backend/tests/contract",
        ),
        required_files=(
            "backend/app/security/auth.py",
            "backend/tests/e2e/test_walkthrough_http.py",
            "tools/check_migrations.py",
        ),
    ),
}


WAVE2_HEADINGS = (
    "## Done",
    "## Not done",
    "## Measured numbers",
    "## Decisions taken",
    "## Handed to another part",
    "## Open issues",
)

WAVE2_EXTRA_PREFIXES: dict[str, tuple[str, ...]] = {
    "1": (),
    "2": (
        "reports/evaluation_report.md",
        "eval/scoring/",
        "policy/packs/",
        "templates/",
    ),
    "3": (
        "reports/latency.json",
        "reports/public_release.md",
        "backend/pyproject.toml",
        "backend/tests/unit/test_confidential_guard.py",
        ".gitignore",
    ),
}

WAVE2_REQUIRED: dict[str, tuple[str, ...]] = {
    "1": (
        "backend/tests/unit/extract/test_companion_documents.py",
        "backend/tests/unit/extract/test_anchor_table.py",
        "backend/tests/unit/reading/test_public_snapshot_import.py",
        "backend/tests/unit/vault/test_file_metadata.py",
        "backend/tests/unit/extract/test_citation_pages.py",
        "backend/tests/unit/extract/test_hdb_statement_rows.py",
        "backend/tests/unit/llm/test_local_provider_address.py",
    ),
    "2": (
        "backend/tests/unit/policy/test_policy_overlay.py",
        "backend/tests/unit/policy/test_rule_coverage.py",
        "backend/tests/unit/calc/test_bank_working_formulas.py",
        "backend/tests/unit/outputs/test_note_layout.py",
        "backend/tests/unit/outputs/test_exception_report_and_audit_export.py",
        "eval/scoring/reconcile_working.py",
        "eval/scoring/build_eval_report.py",
        "eval/scoring/build_sample_outputs.py",
    ),
    "3": (
        "tools/confidential_guard.py",
        "tools/public_release_check.py",
        "backend/tests/e2e/test_demo_scenario_http.py",
        "docs/ARCHITECTURE_OVERVIEW.md",
        "docs/KNOWN_LIMITATIONS.md",
        "docs/SECURITY_CONSIDERATIONS.md",
        "docs/PRODUCTIONISATION_ROADMAP.md",
    ),
}


def wave2_part(part: Part) -> Part:
    return replace(
        part,
        prefixes=part.prefixes + WAVE2_EXTRA_PREFIXES[part.key],
        required_files=WAVE2_REQUIRED[part.key],
        progress_file="PROGRESS_WAVE2.md",
        headings=WAVE2_HEADINGS,
    )


WAVE3_EXTRA_PREFIXES: dict[str, tuple[str, ...]] = {
    "1": (
        "backend/tests/security/test_confidential_controls.py",
        "backend/tests/module/",
    ),
    "2": (
        "reports/",
        "eval/",
        "backend/app/api/routes_snapshots.py",
        "backend/tests/module/",
        "backend/tests/contract/",
    ),
    "3": (
        "docs/",
        "reports/public_release.md",
        "reports/latency.json",
        "backend/requirements.lock",
        "backend/pyproject.toml",
        "backend/tests/contract/",
        "backend/tests/module/",
        "Makefile",
        ".github/",
    ),
}

WAVE3_REQUIRED: dict[str, tuple[str, ...]] = {
    "1": (
        "backend/tests/module/test_document_type_dispatch.py",
        "backend/tests/unit/extract/test_no_company_specific_rules.py",
    ),
    "2": (
        "policy/packs/brief_stated.yaml",
        "eval/scoring/refresh_reports.py",
        "eval/scoring/build_real_sample.py",
        "backend/tests/unit/quality/test_reports_not_stale.py",
    ),
    "3": (
        "tools/gen_limitations.py",
        "backend/tests/contract/test_routes_lineage.py",
    ),
}


def wave3_part(part: Part) -> Part:
    base = wave2_part(part)
    return replace(
        base,
        prefixes=base.prefixes + WAVE3_EXTRA_PREFIXES[part.key],
        required_files=WAVE2_REQUIRED[part.key] + WAVE3_REQUIRED[part.key],
        progress_file="PROGRESS_WAVE3.md",
    )


SHARED_PREFIXES = (
    "web/tests/fixtures/openapi.json",
    "docs/TRACEABILITY.md",
    "backend/app/main.py",
)

Result = tuple[str, str]  # (PASS | FAIL | SKIPPED, detail)


def run(
    cmd: list[str],
    cwd: Path = ROOT,
    env_extra: dict[str, str] | None = None,
    timeout: int = 3600,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(BACKEND), env.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    env["PYTHONIOENCODING"] = "utf-8"
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def tail(proc: subprocess.CompletedProcess[str], lines: int = 6) -> str:
    text = (proc.stdout + proc.stderr).strip().splitlines()
    return " | ".join(text[-lines:]) if text else "no output"


def gate(cmd: list[str], cwd: Path = ROOT, label: str = "") -> Result:
    proc = run(cmd, cwd)
    if proc.returncode == 0:
        return "PASS", label or "ok"
    return "FAIL", tail(proc)


# ----------------------------------------------------------------------------- checks


def check_confidential(_: Part) -> Result:
    return gate(
        [PY, "tools/confidential_guard.py"], label="no organiser material tracked"
    )


def check_public_release(_: Part) -> Result:
    return gate(
        [PY, "tools/public_release_check.py", "--quiet"], label="release check clean"
    )


def changed_files() -> list[str] | None:
    base = None
    for ref in ("origin/main", "main"):
        found = run(["git", "merge-base", "HEAD", ref])
        if found.returncode == 0 and found.stdout.strip():
            base = found.stdout.strip()
            break
    if base is None:
        return None
    committed = run(["git", "diff", "--name-only", base, "HEAD"]).stdout.splitlines()
    status = run(["git", "status", "--porcelain"]).stdout.splitlines()
    pending = [
        line[3:].split(" -> ")[-1].strip('"') for line in status if len(line) > 3
    ]
    return sorted({path.replace("\\", "/") for path in committed + pending if path})


def in_scope(path: str, part: Part) -> bool:
    if path.startswith(f"handover/{part.person}/"):
        return True
    if any(path.startswith(prefix) for prefix in SHARED_PREFIXES):
        return True
    is_migration = path.startswith("backend/migrations/versions/") and part.key != "3"
    if any(path.startswith(prefix) for prefix in part.prefixes):
        return not is_migration
    if path.startswith("backend/migrations/versions/") and part.key != "3":
        name = path.rsplit("/", 1)[-1]
        return name.startswith(part.migration_lane) or "merge" in name
    return False


def check_scope(part: Part) -> Result:
    files = changed_files()
    if files is None:
        return "SKIPPED", "no origin/main or main reference to compare with"
    outside = [path for path in files if not in_scope(path, part)]
    if outside:
        return "FAIL", "outside your scope: " + ", ".join(outside[:12])
    return "PASS", f"{len(files)} changed files, all in scope"


def check_wording(part: Part) -> Result:
    folder = ROOT / "handover" / part.person
    hits: list[str] = []
    for path in folder.rglob("*.md"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if DATE_PATTERN.search(line):
                hits.append(f"{path.relative_to(ROOT)}:{number}")
    return (
        ("FAIL", "calendar dates found: " + ", ".join(hits[:8]))
        if hits
        else ("PASS", "no dates")
    )


def check_progress(part: Part) -> Result:
    path = ROOT / "handover" / part.person / part.progress_file
    if not path.is_file():
        return "FAIL", f"{path.relative_to(ROOT)} is missing"
    text = path.read_text(encoding="utf-8")
    missing = [heading for heading in part.headings if heading not in text]
    return (
        ("FAIL", "missing headings: " + ", ".join(missing))
        if missing
        else ("PASS", "all headings")
    )


def check_required_files(part: Part) -> Result:
    missing = [name for name in part.required_files if not (ROOT / name).is_file()]
    if missing:
        return "FAIL", "missing: " + ", ".join(missing)
    return "PASS", f"{len(part.required_files)} required files present"


def check_part_tests(part: Part) -> Result:
    problems = []
    for folder in part.test_dirs:
        path = ROOT / folder
        if not path.is_dir() or not any(path.rglob("test_*.py")):
            problems.append(folder)
    return (
        ("FAIL", "no tests in: " + ", ".join(problems))
        if problems
        else ("PASS", "test folders present")
    )


def check_ruff(_: Part) -> Result:
    return gate([PY, "-m", "ruff", "check", "app", "tests"], BACKEND, "ruff clean")


def check_black(_: Part) -> Result:
    return gate([PY, "-m", "black", "--check", "app", "tests"], BACKEND, "black clean")


def check_mypy(_: Part) -> Result:
    return gate([PY, "-m", "mypy", "app"], BACKEND, "mypy clean")


def check_no_float(_: Part) -> Result:
    return gate([PY, "tools/no_float_lint.py"], ROOT, "no float in money code")


def check_banned_packages(_: Part) -> Result:
    return gate([PY, "tools/licence_gate.py"], ROOT, "banned package gate clean")


def check_pytest(_: Part) -> Result:
    return gate(
        [
            PY,
            "-m",
            "pytest",
            "-q",
            "--cov=app",
            "--cov-fail-under=80",
            "-p",
            "no:cacheprovider",
        ],
        BACKEND,
        "full suite and coverage gate",
    )


def check_migrations(_: Part) -> Result:
    heads = run([PY, "-m", "alembic", "heads"], BACKEND)
    count = sum(1 for line in heads.stdout.splitlines() if "(head)" in line)
    if heads.returncode != 0 or count != 1:
        return "FAIL", f"expected one migration head, found {count}: {tail(heads, 3)}"
    with tempfile.TemporaryDirectory() as tmp:
        url = "sqlite:///" + (Path(tmp) / "accept.db").as_posix()
        up = run(
            [PY, "-m", "alembic", "upgrade", "head"], BACKEND, {"DATABASE_URL": url}
        )
    if up.returncode != 0:
        return "FAIL", "upgrade from empty failed: " + tail(up, 3)
    return "PASS", "single head; upgrade from empty works"


def _read_json(path: str) -> dict | None:
    full = ROOT / path
    if not full.is_file():
        return None
    return json.loads(full.read_text(encoding="utf-8"))


def check_extract_guards(part: Part) -> Result:
    wave2 = part.progress_file != "PROGRESS.md"
    targets = (
        ("reports/bench/extract.json", "hits", 176, "Tonbo financials"),
        (
            "reports/bench/extract_facts.json",
            "hits",
            89 if wave2 else 77,
            "Tonbo facts",
        ),
        (
            "reports/bench/hdb_dev_misses.json",
            "hits",
            130 if wave2 else 80,
            "HDB development set",
        ),
    )
    problems: list[str] = []
    notes: list[str] = []
    for path, key, floor, label in targets:
        data = _read_json(path)
        if data is None:
            problems.append(f"{path} missing; run the score command")
            continue
        value = int(data[key])
        notes.append(f"{label} {value}")
        if value < floor:
            problems.append(f"{label} fell to {value} (floor {floor})")
    return ("FAIL", "; ".join(problems)) if problems else ("PASS", ", ".join(notes))


def check_traps(_: Part) -> Result:
    with tempfile.TemporaryDirectory() as tmp:
        out_json = Path(tmp) / "traps.json"
        proc = run(
            [
                PY,
                "eval/scoring/quality_traps.py",
                "--out",
                str(Path(tmp) / "traps.md"),
                "--json-out",
                str(out_json),
            ]
        )
        if proc.returncode != 0 or not out_json.is_file():
            return "FAIL", "trap run failed: " + tail(proc, 3)
        data = json.loads(out_json.read_text(encoding="utf-8"))
    missed = [item["trap_id"] for item in data["traps"] if item["status"] != "CAUGHT"]
    if missed:
        return (
            "FAIL",
            f"{data['caught']} of {data['total']} caught; missed: " + ", ".join(missed),
        )
    return "PASS", f"{data['caught']} of {data['total']} traps caught"


def check_openapi_current(_: Part) -> Result:
    fixture = ROOT / "web" / "tests" / "fixtures" / "openapi.json"
    if not fixture.is_file():
        return "FAIL", "web/tests/fixtures/openapi.json is missing"
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "openapi.json"
        proc = run(
            [PY, "tools/dump_openapi.py", "--backend", "backend", "--out", str(out)]
        )
        if proc.returncode != 0:
            return "FAIL", "schema export failed: " + tail(proc, 3)
        fresh = json.loads(out.read_text(encoding="utf-8"))
    stored = json.loads(fixture.read_text(encoding="utf-8"))
    if fresh != stored:
        return (
            "FAIL",
            "openapi.json is out of date; run python tools/dump_openapi.py and commit it",
        )
    return "PASS", "schema file matches the application"


def check_web(_: Part) -> Result:
    npm = shutil.which("npm")
    if npm is None:
        return "FAIL", "npm not found"
    web = ROOT / "web"
    if not (web / "node_modules").is_dir():
        return "FAIL", "web/node_modules missing; run npm ci in web/"
    for script in ("test", "lint", "typecheck", "build", "check:no-external-hosts"):
        proc = run([npm, "run", script] if script != "test" else [npm, "test"], web)
        if proc.returncode != 0:
            return "FAIL", f"npm {script} failed: {tail(proc, 5)}"
    return "PASS", "web test, lint, typecheck, build and host check pass"


def check_login_tests(_: Part) -> Result:
    candidates = list((BACKEND / "tests").rglob("test_*auth*.py")) + list(
        (BACKEND / "tests").rglob("test_*login*.py")
    )
    return (
        ("PASS", f"{len(candidates)} login test files")
        if candidates
        else ("FAIL", "no login tests found")
    )


def check_check_migrations_tool(_: Part) -> Result:
    tool = ROOT / "tools" / "check_migrations.py"
    if not tool.is_file():
        return "FAIL", "tools/check_migrations.py is missing"
    return gate(
        [PY, "tools/check_migrations.py"], ROOT, "upgrade, downgrade, upgrade pass"
    )


Check = Callable[[Part], Result]

COMMON: tuple[tuple[str, Check], ...] = (
    ("scope", check_scope),
    ("wording", check_wording),
    ("ruff", check_ruff),
    ("black", check_black),
    ("mypy", check_mypy),
    ("no-float", check_no_float),
    ("banned-packages", check_banned_packages),
    ("required-files", check_required_files),
    ("part-tests", check_part_tests),
    ("pytest", check_pytest),
    ("migrations", check_migrations),
    ("progress", check_progress),
)

SPECIFIC: dict[str, tuple[tuple[str, Check], ...]] = {
    "1": (("extract-guards", check_extract_guards),),
    "2": (("traps", check_traps), ("openapi", check_openapi_current)),
    "3": (
        ("login-tests", check_login_tests),
        ("openapi", check_openapi_current),
        ("migration-tool", check_check_migrations_tool),
        ("web", check_web),
    ),
}


SPECIFIC_WAVE2: dict[str, tuple[tuple[str, Check], ...]] = {
    "1": (
        ("extract-guards", check_extract_guards),
        ("confidential", check_confidential),
    ),
    "2": (
        ("traps", check_traps),
        ("openapi", check_openapi_current),
        ("confidential", check_confidential),
    ),
    "3": (
        ("confidential", check_confidential),
        ("public-release", check_public_release),
        ("openapi", check_openapi_current),
        ("web", check_web),
    ),
}


def checks_for(part: Part) -> list[tuple[str, Check]]:
    specific = SPECIFIC_WAVE2 if part.progress_file != "PROGRESS.md" else SPECIFIC
    return list(COMMON) + list(specific[part.key])


def run_part(part: Part, only: set[str] | None, skip_shared: set[str]) -> int:
    print(f"\n== Part {part.key} ({part.person}) ==")
    failures = 0
    for name, check in checks_for(part):
        if only and name not in only:
            continue
        if name in skip_shared:
            continue
        try:
            status, detail = check(part)
        except Exception as error:  # noqa: BLE001
            status, detail = "FAIL", f"{type(error).__name__}: {error}"
        print(f"[{status:<7}] {name}: {detail}")
        failures += status == "FAIL"
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Acceptance check for a handover part")
    parser.add_argument("--part", required=True, choices=["1", "2", "3", "all"])
    parser.add_argument(
        "--wave", choices=["1", "2", "3"], default="1", help="task wave to check"
    )
    parser.add_argument("--only", default="", help="comma separated check names")
    parser.add_argument("--list", action="store_true", help="list check names and exit")
    args = parser.parse_args()
    keys = ["1", "2", "3"] if args.part == "all" else [args.part]
    if args.wave in ("2", "3"):
        make = wave2_part if args.wave == "2" else wave3_part
        for key in keys:
            PARTS[key] = make(PARTS[key])
    if args.list:
        for key in keys:
            print(
                f"part {key}: " + ", ".join(name for name, _ in checks_for(PARTS[key]))
            )
        return 0
    only = {name.strip() for name in args.only.split(",") if name.strip()} or None
    failures = 0
    shared_done: set[str] = set()
    for key in keys:
        part = PARTS[key]
        skip = set(shared_done)
        if args.part == "all":
            skip.add("scope")  # scope is per author; it does not apply to a merged tree
        failures += run_part(part, only, skip)
        if args.part == "all":
            shared_done |= {
                "ruff",
                "black",
                "mypy",
                "no-float",
                "banned-packages",
                "pytest",
                "migrations",
            }
    print(
        "\nACCEPTED" if failures == 0 else f"\nNOT ACCEPTED: {failures} check(s) failed"
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
