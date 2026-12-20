"""Admin API routes (Spec Section 17.7)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import BaseModel, Field

from app.api.envelope import make_envelope
from app.models.review import User
from app.review.roles import Action, require_action
from app.runtime_config import ConfigRegistry
from app.secret_store import SecretStore

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_ProviderPath = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


class ConfigUpdateBody(BaseModel):
    key: str = Field(min_length=1, max_length=128)
    value: Any
    reason: str = Field(default="", max_length=1000)


class ConfigRevertBody(BaseModel):
    history_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(default="", max_length=1000)


class KeySetBody(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    api_key: str = Field(min_length=1, max_length=4096)


def _registry(request: Request) -> ConfigRegistry:
    return request.app.state.config_registry  # type: ignore[no-any-return]


def _secrets(request: Request) -> SecretStore:
    return request.app.state.secret_store  # type: ignore[no-any-return]


@router.get("/config")
def get_config(
    request: Request,
    _actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
) -> dict[str, Any]:
    items = _registry(request).list_all()
    return make_envelope({"items": items})


@router.put("/config")
def update_config(
    request: Request,
    body: ConfigUpdateBody,
    actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
) -> dict[str, Any]:
    reg = _registry(request)
    hist = reg.set(body.key, body.value, set_by=actor.id, reason=body.reason)
    val, src = reg.get_with_source(body.key)
    return make_envelope(
        {
            "key": body.key,
            "value": str(val) if type(val).__name__ == "Decimal" else val,
            "source": src,
            "history_entry": hist,
        }
    )


@router.get("/config/history")
def get_config_history(
    request: Request,
    _actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
    key: str | None = Query(default=None, min_length=1, max_length=128),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    items = _registry(request).history(key=key, limit=limit)
    return make_envelope({"items": items})


@router.post("/config/revert")
def revert_config(
    request: Request,
    body: ConfigRevertBody,
    actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
) -> dict[str, Any]:
    hist = _registry(request).revert(body.history_id, set_by=actor.id, reason=body.reason or None)
    return make_envelope({"history_entry": hist})


@router.get("/keys")
def list_keys(
    request: Request,
    _actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
) -> dict[str, Any]:
    return make_envelope({"items": _secrets(request).list_keys()})


@router.post("/keys")
def set_key(
    request: Request,
    body: KeySetBody,
    actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
) -> dict[str, Any]:
    meta = _secrets(request).set_key(body.provider, body.api_key, updated_by=actor.id)
    return make_envelope(meta)


@router.post("/keys/{provider}/test")
def test_key(
    request: Request,
    provider: _ProviderPath,
    _actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
) -> dict[str, Any]:
    return make_envelope(_secrets(request).test_key(provider))


@router.delete("/keys/{provider}")
def delete_key(
    request: Request,
    provider: _ProviderPath,
    _actor: Annotated[User, Depends(require_action(Action.CHANGE_CONFIG_OR_KEYS))],
) -> dict[str, Any]:
    deleted = _secrets(request).delete_key(provider)
    return make_envelope({"provider": provider, "deleted": deleted})
