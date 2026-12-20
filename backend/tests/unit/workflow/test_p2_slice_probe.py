"""A benchmark summary cannot be silently promoted to accepted evidence."""

import json
from pathlib import Path

from eval.scoring.p2_slice_probe import probe_slice


def _write_key_map(path: Path, mapped_keys: list[str]) -> None:
    lines = ["mapped:"]
    for key in mapped_keys:
        lines.extend([f"  {key}:", f"    dictionary_key: {key}", "    confidence: EXACT"])
    lines.append("unmapped: {}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_p2_summary_probe_blocks_missing_source_evidence(tmp_path: Path) -> None:
    extract = tmp_path / "extract.json"
    facts = tmp_path / "extract_facts.json"
    extract.write_text(
        json.dumps({"hits": 1, "gold_values": 1, "by_field": {"pat": "1/1"}}),
        encoding="utf-8",
    )
    facts.write_text(
        json.dumps(
            {
                "misses": [
                    {
                        "id": "X",
                        "key": "issuer.name",
                        "got": "SYNTHETIC LTD",
                        "reason": "VALUE_DIFFERS",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    report = probe_slice(extract, facts)
    assert len(report.steps) == 12
    assert report.ingested_candidates == 1
    assert report.readiness_can_export_final is False
    for digest in (report.exception_report_hash, report.audit_pack_hash):
        assert len(digest) == 64
        assert int(digest, 16) > 0
    assert report.exception_report_hash != report.audit_pack_hash
    assert report.steps[0].status == "PARTIAL"
    assert report.steps[1].status == "PARTIAL"
    for idx in (2, 3, 4, 5, 7, 8, 9, 10, 11):
        assert report.steps[idx].status == "BLOCKED"
    assert report.steps[6].status == "PARTIAL"


def test_p2_summary_probe_advances_step12_with_bench_scorer(tmp_path: Path) -> None:
    extract = tmp_path / "extract.json"
    facts = tmp_path / "extract_facts.json"
    gold = tmp_path / "gold.csv"
    key_map = tmp_path / "gold_key_map.yaml"
    extract.write_text(
        json.dumps({"hits": 1, "gold_values": 1, "by_field": {"fin.revenue_operations": "1/1"}}),
        encoding="utf-8",
    )
    facts.write_text(
        json.dumps({"hits": 0, "gold_rows": 0, "not_disclosed": [], "misses": []}),
        encoding="utf-8",
    )
    gold.write_text(
        "id,key,value,unit,period,basis,pdf_page_index0,type,status\n"
        "TON-1,fin.revenue_operations,100,INR million,FY2026,Restated,93,money,DRAFT_UNVERIFIED\n",
        encoding="utf-8",
    )
    _write_key_map(key_map, ["fin.revenue_operations"])

    report = probe_slice(extract, facts, gold_path=gold, gold_key_map_path=key_map)
    step12 = report.steps[11]
    assert step12.number == 12
    assert step12.status == "PARTIAL"
    assert "match=1" in step12.reason
    assert "unseen Mainboard" in step12.reason


def test_p2_summary_probe_exercises_t2_routes_with_extract_only(tmp_path: Path) -> None:
    extract = tmp_path / "extract.json"
    extract.write_text(
        json.dumps({"hits": 4, "gold_values": 4, "by_field": {"fin.pat": "4/4"}}),
        encoding="utf-8",
    )
    report = probe_slice(extract)
    assert report.facts_sha256 == "NONE"
    assert report.readiness_can_export_final is False
    assert "HTTP 200" in report.route_checks["calculations_run"]
    assert "ok=0" in report.route_checks["calculations_run"]
    assert "HTTP 200" in report.route_checks["compliance_run"]
    assert (
        report.route_checks["outputs_all"] == "HTTP 200 (4/4 verified downloads, cross_check=PASS)"
    )
    assert report.route_checks["final_download_gate"] == "HTTP 409 (GATE_OPEN)"
    assert "valid=True" in report.route_checks["audit_verify"]
    assert "4/4 output types downloaded and hash-checked" in report.steps[6].reason
