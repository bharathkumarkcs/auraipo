"""Unit tests for Task A18: file-level metadata, default labels, RESTRICTED privacy, and router."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.vault.registry import Confidentiality, DocType, Vault
from app.vault.store import BlobStore

PDF_V1 = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
PDF_V2 = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n%%EOF\n"


@pytest.mark.unit
def test_file_metadata_stable_logical_id_and_checksum_behavior(tmp_path: Path) -> None:
    from app.vault.registry import SOURCE_OWNERS, default_confidentiality

    vault = Vault(BlobStore(tmp_path / "blobs"), clock=lambda: 1000.0)
    r1, created1 = vault.register(
        PDF_V1,
        "offer_rhp_v1.pdf",
        owner="issuer",
        licence_note="public filing",
        deal_id="deal-a18",
        doc_type=DocType.RHP,
        confidentiality=default_confidentiality(DocType.RHP),
        document_date="2026-10-01",
        validate_owner=True,
    )
    r_dup, created_dup = vault.register(
        PDF_V1,
        "offer_rhp_copy.pdf",
        owner="issuer",
        licence_note="public filing",
        deal_id="deal-a18",
        doc_type=DocType.RHP,
        confidentiality=default_confidentiality(DocType.RHP),
        document_date="2026-10-01",
        validate_owner=True,
    )
    r2, created2 = vault.register(
        PDF_V2,
        "offer_rhp_v2.pdf",
        owner="issuer",
        licence_note="public filing",
        deal_id="deal-a18",
        doc_type=DocType.RHP,
        confidentiality=default_confidentiality(DocType.RHP),
        document_date="2026-10-10",
        validate_owner=True,
    )

    assert (
        frozenset(
            {
                "issuer",
                "exchange",
                "internal policy owner",
                "approved public provider",
                "lead manager",
            }
        )
        == SOURCE_OWNERS
    )
    assert created1 is True and created_dup is False and created2 is True
    assert r_dup.sha256 == r1.sha256 and r_dup.doc_id == r1.doc_id
    assert r2.sha256 != r1.sha256
    assert r2.version == 2 and r1.version == 1
    assert r1.logical_doc_id and r1.logical_doc_id == r2.logical_doc_id
    assert r1.filename == "offer_rhp_v1.pdf"
    assert r1.doc_type is DocType.RHP
    assert r1.document_date == "2026-10-01"
    assert r1.source_owner == "issuer"
    assert r1.confidentiality is Confidentiality.PUBLIC
    assert r1.registered_at == 1000.0


@pytest.mark.unit
def test_unknown_source_owner_rejected_and_default_labels_match_rules(
    tmp_path: Path,
) -> None:
    from app.vault.registry import default_confidentiality

    vault = Vault(BlobStore(tmp_path / "blobs"), clock=lambda: 1000.0)
    with pytest.raises(ValueError, match="owner"):
        vault.register(
            PDF_V1,
            "bad.pdf",
            owner="random person",
            licence_note="note",
            deal_id="deal-a18",
            validate_owner=True,
        )

    assert default_confidentiality(DocType.POLICY_EXTRACT) is Confidentiality.CONFIDENTIAL
    assert default_confidentiality(DocType.EXPOSURE_SUMMARY) is Confidentiality.CONFIDENTIAL
    assert default_confidentiality(DocType.RHP) is Confidentiality.PUBLIC
    assert default_confidentiality(DocType.DRHP) is Confidentiality.PUBLIC
    assert default_confidentiality(DocType.PUBLIC_SNAPSHOT) is Confidentiality.PUBLIC


@pytest.mark.unit
def test_restricted_label_rank_and_cloud_refusal_through_router() -> None:
    from app.llm.contracts import DataLabel, Mode, Role
    from app.llm.privacy import highest_label, label_allowed
    from app.llm.providers import cloud_config, local_config
    from app.llm.router import Router, RouterSettings
    from tests.unit.llm.fakes import FakeProvider, make_request

    assert (
        highest_label([DataLabel.PUBLIC, DataLabel.CONFIDENTIAL, DataLabel.RESTRICTED])
        is DataLabel.RESTRICTED
    )
    assert hasattr(Confidentiality, "RESTRICTED")

    misconfigured_cloud = FakeProvider(
        cloud_config(
            "cloud-bad",
            "cloud-m",
            approved_labels=frozenset(DataLabel),
        )
    )
    local = FakeProvider(local_config("local", "local-m"))
    assert label_allowed(misconfigured_cloud.config, DataLabel.CONFIDENTIAL) is False
    assert label_allowed(misconfigured_cloud.config, DataLabel.RESTRICTED) is False
    assert label_allowed(local.config, DataLabel.RESTRICTED) is True

    router = Router(
        [misconfigured_cloud, local],
        RouterSettings(
            mode=Mode.AUTO,
            chains={Role.EXTRACTION: ("cloud-bad", "local")},
        ),
    )
    for parts_label in (
        highest_label([DataLabel.PUBLIC, DataLabel.CONFIDENTIAL]),
        highest_label([DataLabel.PUBLIC, DataLabel.RESTRICTED]),
    ):
        res = router.call(make_request(label=parts_label))
        assert res.provider == "local"
        assert misconfigured_cloud.requests == []
        assert len(local.requests) >= 1
