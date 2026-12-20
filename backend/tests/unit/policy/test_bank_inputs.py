"""Bank-dependent clauses abstain while the bank inputs are pending."""

from pathlib import Path

from app.policy.engine import evaluate_pack, load_pack


def test_bank_pack_withholds_verdicts_and_thresholds() -> None:
    pack = load_pack(Path(__file__).resolve().parents[4] / "policy/packs/mainboard.yaml")
    results = evaluate_pack(pack, {}, board="MAINBOARD")
    assert len(results) == 24
    assert {item.rule_key for item in results} == {rule.rule_key for rule in pack.rules}
    assert {item.verdict for item in results} == {"NOT_YET_TESTABLE"}
    assert {item.reason for item in results} == {"BANK_POLICY_INPUT_REQUIRED"}
    assert all(item.threshold is None for item in results)
