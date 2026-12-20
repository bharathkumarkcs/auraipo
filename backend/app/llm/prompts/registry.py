"""Prompt registry (Spec 10.8, P8.7): key, version, role, variables, response model, golden fixture.

Versions are pinned per note build. Golden fixtures are hand-written until a provider is approved,
then re-recorded. A golden also feeds `replay` mode, so demos and tests run without any provider.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from pydantic import BaseModel

from app.llm.cache import InMemoryReplayStore, request_hash
from app.llm.contracts import DataLabel, LLMRequest, Role
from app.llm.router import Router
from app.llm.structured import call_structured, parse_model


class PromptError(Exception):
    """Unknown prompt, bad variables or a duplicate registration."""


@dataclass(frozen=True)
class GoldenFixture:
    """A hand-written input and the exact response expected for it. Label: SYNTHETIC."""

    variables: Mapping[str, str]
    response: str


@dataclass(frozen=True)
class PromptSpec:
    key: str
    version: str
    role: Role
    system: str
    template: str
    variables: tuple[str, ...]
    response_model: type[BaseModel]
    golden: tuple[GoldenFixture, ...] = ()


@dataclass
class PromptRegistry:
    _specs: dict[tuple[str, str], PromptSpec] = field(default_factory=dict)

    def register(self, spec: PromptSpec) -> None:
        ident = (spec.key, spec.version)
        if ident in self._specs:
            raise PromptError(f"prompt {spec.key} v{spec.version} is already registered")
        self._specs[ident] = spec

    def get(self, key: str, version: str | None = None) -> PromptSpec:
        if version is not None:
            spec = self._specs.get((key, version))
            if spec is None:
                raise PromptError(f"unknown prompt {key} v{version}")
            return spec
        versions = sorted(v for k, v in self._specs if k == key)
        if not versions:
            raise PromptError(f"unknown prompt {key}")
        return self._specs[(key, versions[-1])]

    def keys(self) -> list[str]:
        return sorted({k for k, _ in self._specs})

    def specs(self) -> list[PromptSpec]:
        return [self._specs[i] for i in sorted(self._specs)]

    def pin(self) -> dict[str, str]:
        """Latest version of every prompt: stored with a note build so it can be replayed."""
        return {key: self.get(key).version for key in self.keys()}


def render(
    spec: PromptSpec,
    variables: Mapping[str, str],
    *,
    label: DataLabel = DataLabel.PUBLIC,
    deal_id: str = "",
    critical: bool = False,
) -> LLMRequest:
    """Fill the template. The variable set must match exactly: no silent defaults."""
    if set(variables) != set(spec.variables):
        raise PromptError(
            f"{spec.key}: expected variables {sorted(spec.variables)}, got {sorted(variables)}"
        )
    return LLMRequest(
        role=spec.role,
        prompt_key=spec.key,
        prompt_version=spec.version,
        system=spec.system,
        user=spec.template.format_map(dict(variables)),
        label=label,
        deal_id=deal_id,
        critical=critical,
    )


def golden_replay_store(registry: PromptRegistry) -> InMemoryReplayStore:
    """Replay store holding every golden response, keyed like a live request."""
    items: dict[str, str] = {}
    for spec in registry.specs():
        for golden in spec.golden:
            items[request_hash(render(spec, golden.variables))] = golden.response
    return InMemoryReplayStore(items)


@dataclass(frozen=True)
class RegressionRow:
    key: str
    version: str
    ok: bool
    detail: str


def regression_report(registry: PromptRegistry, router: Router) -> list[RegressionRow]:
    """Run every golden through `router` (a new model, or replay) and compare to the fixture.

    A change of model that alters a parsed answer shows up here before it reaches a note.
    """
    rows: list[RegressionRow] = []
    for spec in registry.specs():
        for golden in spec.golden:
            request = render(spec, golden.variables)
            outcome = call_structured(router, request, spec.response_model)
            expected = parse_model(golden.response, spec.response_model)
            if outcome.parsed is None:
                rows.append(RegressionRow(spec.key, spec.version, False, outcome.result.reason))
            elif outcome.parsed != expected:
                rows.append(RegressionRow(spec.key, spec.version, False, "answer differs"))
            else:
                rows.append(RegressionRow(spec.key, spec.version, True, "matches golden"))
    return rows
