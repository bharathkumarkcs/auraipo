from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from app.policy.catalog import PolicyCatalogError, load_policy_catalog
from app.policy.engine import Input, evaluate_pack


def _write_pack(path: Path, *, threshold: str, approved_by: str | None, local: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    value = {
        "pack": "SYNTHETIC_POLICY",
        "version": "as supplied" if local else "synthetic",
        "board": "MAINBOARD",
        "status": "APPROVED",
        "author": "synthetic-author",
        "approved_by": approved_by,
        "rules": [
            {
                "rule_key": "SYNTHETIC.TEST",
                "clause_ref": "Synthetic example, page 1" if local else "TO_BE_MAPPED",
                "input": "synthetic.fact",
                "operator": "GTE",
                "threshold": threshold,
            }
        ],
    }
    path.write_text(yaml.safe_dump(value), encoding="utf-8")


@pytest.mark.parametrize(
    ("overlay", "approver", "expected_kind", "expected_verdict"),
    [
        (False, None, "committed", "PASS"),
        (True, None, "overlay", "MANUAL_REVIEW"),
        (True, "synthetic-owner", "overlay", "FAIL"),
    ],
)
def test_overlay_precedence_and_approval(
    tmp_path: Path,
    overlay: bool,
    approver: str | None,
    expected_kind: str,
    expected_verdict: str,
) -> None:
    committed, local = tmp_path / "packs", tmp_path / "local"
    _write_pack(
        committed / "fallback.yaml",
        threshold="10",
        approved_by="synthetic-owner",
        local=False,
    )
    if overlay:
        _write_pack(local / "replacement.yaml", threshold="30", approved_by=approver, local=True)
    source = load_policy_catalog(committed, local)["SYNTHETIC_POLICY"]
    assert source.kind == expected_kind
    assert source.filename == ("replacement.yaml" if overlay else "fallback.yaml")
    outcome = evaluate_pack(
        source.pack,
        {"synthetic.fact": Input(Decimal("20"), "evidence")},
        board="MAINBOARD",
    )[0]
    assert outcome.verdict == expected_verdict


def test_invalid_overlay_does_not_fall_back_or_disclose_file_contents(
    tmp_path: Path,
) -> None:
    committed, local = tmp_path / "packs", tmp_path / "local"
    _write_pack(
        committed / "fallback.yaml",
        threshold="10",
        approved_by="synthetic-owner",
        local=False,
    )
    local.mkdir()
    (local / "broken.yaml").write_text("private-contents: [unfinished", encoding="utf-8")
    with pytest.raises(PolicyCatalogError, match="broken.yaml") as failure:
        load_policy_catalog(committed, local)
    assert "private-contents" not in str(failure.value)


def test_real_local_pack_structure_only_when_present() -> None:
    local_dir = Path(__file__).resolve().parents[4] / "policy" / "packs" / "local"
    files = sorted(local_dir.glob("*.yaml")) if local_dir.is_dir() else []
    if not files:
        pytest.skip("No local policy overlay is available")
    catalog = load_policy_catalog(overlay=local_dir)
    for path in files:
        pack = next(source.pack for source in catalog.values() if source.filename == path.name)
        assert pack.rules
        assert all(
            rule.clause_ref.strip() and rule.clause_ref != "TO_BE_MAPPED" for rule in pack.rules
        )
