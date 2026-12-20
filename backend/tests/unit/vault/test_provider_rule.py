"""Task 1.2: a CONFIDENTIAL or RESTRICTED document is refused when the only provider is cloud."""

from __future__ import annotations

import pytest
from app.vault.checks import UploadRejectedError, check_provider_rule

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("level", ["CONFIDENTIAL", "RESTRICTED"])
def test_cloud_only_refuses_the_two_protected_levels(level: str) -> None:
    with pytest.raises(UploadRejectedError) as raised:
        check_provider_rule(level, "cloud")
    assert raised.value.code == "CLOUD_PROVIDER_ONLY"


@pytest.mark.parametrize("level", ["PUBLIC", "INTERNAL"])
def test_cloud_only_accepts_the_lower_levels(level: str) -> None:
    check_provider_rule(level, "cloud")


@pytest.mark.parametrize("mode", ["off", "local", "hybrid", "auto", "replay"])
@pytest.mark.parametrize("level", ["CONFIDENTIAL", "RESTRICTED"])
def test_any_mode_with_a_local_or_no_provider_accepts_every_level(level: str, mode: str) -> None:
    check_provider_rule(level, mode)
