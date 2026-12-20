"""Pure six-category exceptions and six readiness gates (Spec M8)."""

from __future__ import annotations

from dataclasses import dataclass

CATEGORIES = frozenset(
    {
        "MISSING",
        "CONFLICTING",
        "STALE",
        "UNSUPPORTED",
        "LOW_CONFIDENCE",
        "POLICY_BREACH",
    }
)
GATE_ORDER = (
    "MANDATORY_FIELDS",
    "CONFLICTS",
    "RULES_RUN",
    "POLICY_APPROVED",
    "CLAIMS_CITED",
    "MAKER_CHECKER",
)


@dataclass(frozen=True)
class ExceptionSignal:
    category: str
    ref: str
    code: str
    field_key: str
    pdf_page_index: int | None
    action: str
    owner: str
    severity: str


@dataclass(frozen=True)
class ExceptionRecord:
    category: str
    ref: str
    code: str
    field_key: str
    pdf_page_index: int | None
    action: str
    owner: str
    severity: str
    status: str = "OPEN"


def make_exception(signal: ExceptionSignal) -> ExceptionRecord:
    if signal.category not in CATEGORIES:
        raise ValueError("Unknown exception category")
    if not signal.action.strip():
        raise ValueError("Exception action link required")
    if not signal.owner.strip() or not signal.ref.strip() or not signal.code.strip():
        raise ValueError("Exception owner, reference and code required")
    if signal.severity not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        raise ValueError("Invalid exception severity")
    if signal.pdf_page_index is not None and signal.pdf_page_index < 0:
        raise ValueError("Invalid PDF page")
    return ExceptionRecord(**signal.__dict__)


@dataclass(frozen=True)
class ReadinessInput:
    mandatory_fields: frozenset[str]
    covered_fields: frozenset[str]
    open_conflicts: tuple[str, ...]
    required_rules: frozenset[str]
    run_rules: frozenset[str]
    policy_approved: bool
    note_claims: tuple[str, ...]
    cited_claims: frozenset[str]
    maker_id: str | None
    checker_id: str | None


@dataclass(frozen=True)
class Gate:
    name: str
    closed: bool
    blockers: tuple[str, ...]


@dataclass(frozen=True)
class Readiness:
    gates: tuple[Gate, ...]

    @property
    def open_gates(self) -> tuple[str, ...]:
        return tuple(gate.name for gate in self.gates if not gate.closed)

    @property
    def can_export_final(self) -> bool:
        return not self.open_gates

    @property
    def draft_watermark(self) -> str:
        if not self.open_gates:
            return ""
        return "DRAFT: gates open (" + ", ".join(self.open_gates) + ")"

    def assert_final_export(self) -> None:
        if self.open_gates:
            raise ValueError(self.draft_watermark)


def evaluate_readiness(inputs: ReadinessInput) -> Readiness:
    missing = tuple(sorted(inputs.mandatory_fields - inputs.covered_fields))
    conflicts = tuple(sorted(inputs.open_conflicts))
    rules = tuple(sorted(inputs.required_rules - inputs.run_rules))
    claims = tuple(sorted(set(inputs.note_claims) - inputs.cited_claims))
    signatures = (
        ()
        if (inputs.maker_id and inputs.checker_id and inputs.maker_id != inputs.checker_id)
        else ("MAKER_CHECKER_REQUIRED",)
    )
    gates = (
        Gate("MANDATORY_FIELDS", not missing, missing),
        Gate("CONFLICTS", not conflicts, conflicts),
        Gate("RULES_RUN", not rules, rules),
        Gate(
            "POLICY_APPROVED",
            inputs.policy_approved,
            () if inputs.policy_approved else ("POLICY_NOT_APPROVED",),
        ),
        Gate("CLAIMS_CITED", not claims, claims),
        Gate("MAKER_CHECKER", not signatures, signatures),
    )
    return Readiness(gates)
