"""Data labels and the privacy gate (Spec 10.7; AC-AI-3)."""

from __future__ import annotations

from collections.abc import Iterable

from app.llm.contracts import DataLabel, ProviderConfig, ProviderKind

_RANK = {
    DataLabel.PUBLIC: 0,
    DataLabel.INTERNAL: 1,
    DataLabel.CONFIDENTIAL: 2,
    DataLabel.RESTRICTED: 3,
}


def highest_label(labels: Iterable[DataLabel]) -> DataLabel:
    """A prompt is as sensitive as its most sensitive part. No labels means PUBLIC."""
    return max(labels, key=_RANK.__getitem__, default=DataLabel.PUBLIC)


def label_allowed(config: ProviderConfig, label: DataLabel) -> bool:
    """A provider may see a label only if approved, and cloud never sees CONFIDENTIAL/RESTRICTED."""
    if config.kind is ProviderKind.CLOUD and label in {
        DataLabel.CONFIDENTIAL,
        DataLabel.RESTRICTED,
    }:
        return False
    return label in config.approved_labels
