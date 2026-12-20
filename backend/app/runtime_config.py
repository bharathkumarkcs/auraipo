"""Runtime configuration registry with console > env > default precedence (AD-11)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import DEFAULT_ARTIFACT_DIR, DEFAULT_DB_URL
from app.errors import AppError
from app.models.admin import ConfigEntry, ConfigHistory
from app.models.base import new_uuid, utc_now

ConfigSource = Literal["console", "env", "default"]
SettingValue = str | int | bool | Decimal


@dataclass(frozen=True)
class SettingSpec:
    """Declarative specification of a runtime setting (Spec Section 16, 17.3)."""

    key: str
    value_type: Literal["str", "int", "bool", "decimal"]
    default: SettingValue
    category: str
    description: str
    min_value: int | Decimal | None = None
    max_value: int | Decimal | None = None
    choices: tuple[str, ...] | None = None
    read_only: bool = False


SETTINGS_LIST: tuple[SettingSpec, ...] = (
    # Paths
    SettingSpec(
        "ARTIFACT_DIR",
        "str",
        DEFAULT_ARTIFACT_DIR,
        "paths",
        "Write-once artifact directory",
    ),
    SettingSpec(
        "DATABASE_URL",
        "str",
        DEFAULT_DB_URL,
        "paths",
        "Database connection URL",
    ),
    SettingSpec(
        "BANK_PACKAGE_DIR",
        "str",
        "bank_package",
        "paths",
        "Private organiser folder (ignored by Git; read-only in the console)",
        read_only=True,
    ),
    SettingSpec(
        "POLICY_PACK_DIR",
        "str",
        "policy/packs/local",
        "paths",
        "Policy overlay folder with the real clause references (ignored by Git; read-only)",
        read_only=True,
    ),
    # AI mode & failover
    SettingSpec(
        "LLM_MODE",
        "str",
        "off",
        "ai",
        "AI router operating mode",
        choices=("off", "cloud", "local", "hybrid", "auto", "replay"),
    ),
    SettingSpec(
        "AI_KILL_SWITCH",
        "bool",
        False,
        "ai",
        "Emergency kill switch forcing deterministic mode",
    ),
    SettingSpec(
        "LLM_MAX_RETRIES",
        "int",
        2,
        "failover",
        "Max retries per provider call",
        min_value=0,
        max_value=10,
    ),
    SettingSpec(
        "LLM_BREAKER_FAILS",
        "int",
        3,
        "failover",
        "Consecutive failures before opening circuit breaker",
        min_value=1,
        max_value=20,
    ),
    SettingSpec(
        "LLM_BREAKER_COOLDOWN_S",
        "int",
        60,
        "failover",
        "Circuit breaker cooldown in seconds",
        min_value=5,
        max_value=3600,
    ),
    SettingSpec(
        "LLM_PROBE_INTERVAL_S",
        "int",
        120,
        "failover",
        "Provider recovery probe interval in seconds",
        min_value=10,
        max_value=3600,
    ),
    SettingSpec(
        "LLM_DAILY_BUDGET_USD",
        "decimal",
        Decimal("10.00"),
        "ai",
        "Daily cloud AI spend cap in USD",
        min_value=Decimal("0"),
        max_value=Decimal("10000"),
    ),
    SettingSpec(
        "LLM_PER_DOC_BUDGET_USD",
        "decimal",
        Decimal("0.25"),
        "ai",
        "Per-document cap for the AI fallback reader in USD (ADR-0055)",
        min_value=Decimal("0"),
        max_value=Decimal("100"),
    ),
    SettingSpec(
        "LLM_MONTHLY_BUDGET_USD",
        "decimal",
        Decimal("100.00"),
        "ai",
        "Monthly cloud AI spend cap in USD",
        min_value=Decimal("0"),
        max_value=Decimal("100000"),
    ),
    SettingSpec(
        "OLLAMA_BASE_URL",
        "str",
        "http://127.0.0.1:11434",
        "ai",
        "Local Ollama server base URL",
    ),
    # OCR & Parsing
    SettingSpec(
        "OCR_ENGINE",
        "str",
        "auto",
        "ocr",
        "OCR engine selection",
        choices=("auto", "rapidocr", "tesseract", "off"),
    ),
    SettingSpec(
        "OCR_DPI",
        "int",
        200,
        "ocr",
        "Render DPI for OCR",
        min_value=72,
        max_value=600,
    ),
    SettingSpec(
        "OCR_LANGS",
        "str",
        "en,hi",
        "ocr",
        "Comma-separated OCR languages",
    ),
    SettingSpec(
        "PAGE_IMAGE_DPI",
        "int",
        150,
        "parsing",
        "Page viewer render DPI",
        min_value=72,
        max_value=300,
    ),
    SettingSpec(
        "MAX_PDF_PAGES",
        "int",
        800,
        "parsing",
        "Maximum allowed PDF pages per upload",
        min_value=1,
        max_value=5000,
    ),
    SettingSpec(
        "MAX_UPLOAD_MB",
        "int",
        50,
        "parsing",
        "Maximum allowed upload size in MB",
        min_value=1,
        max_value=500,
    ),
    SettingSpec(
        "READER_B_MODE",
        "str",
        "both",
        "parsing",
        "Second reader mode",
        choices=("ai", "parser", "both"),
    ),
    # Thresholds
    SettingSpec(
        "CONF_REVIEW_BELOW",
        "decimal",
        Decimal("0.85"),
        "thresholds",
        "Confidence below which extracted candidates require review",
        min_value=Decimal("0"),
        max_value=Decimal("1"),
    ),
    SettingSpec(
        "MATERIALITY_PCT",
        "decimal",
        Decimal("1.00"),
        "thresholds",
        "Materiality percentage threshold for conflict detection",
        min_value=Decimal("0"),
        max_value=Decimal("100"),
    ),
    SettingSpec(
        "SNAPSHOT_TTL_MARKET_H",
        "int",
        24,
        "thresholds",
        "Market snapshot time-to-live in hours",
        min_value=1,
        max_value=720,
    ),
    # Policy, Roles, Output, Public, ML
    SettingSpec(
        "ALLOW_DRAFT_POLICY_FOR_DEMO",
        "bool",
        False,
        "policy",
        "Allow draft policy pack evaluation in demo mode",
    ),
    SettingSpec(
        "AUTH_MODE",
        "str",
        "roleswitch",
        "roles",
        "Authentication mode",
        choices=("roleswitch", "login"),
    ),
    SettingSpec(
        "ALLOW_ACTING_USER_HEADER",
        "bool",
        False,
        "roles",
        "Allow X-Acting-User header without a signed session (tests and local demo only)",
    ),
    SettingSpec(
        "PDF_ENGINE",
        "str",
        "reportlab",
        "output",
        "IC note PDF export engine",
        choices=("reportlab", "libreoffice"),
    ),
    SettingSpec(
        "PUBLIC_MODE",
        "bool",
        False,
        "public",
        "Enable public mode restrictions (FR-PUB)",
    ),
    SettingSpec(
        "UPLOAD_REQUIRES_CODE",
        "bool",
        True,
        "public",
        "Require invite code for uploads in public mode",
    ),
    SettingSpec(
        "RETENTION_DAYS",
        "int",
        7,
        "public",
        "Retention period in days for public uploads",
        min_value=1,
        max_value=3650,
    ),
    SettingSpec(
        "UPLOADS_PER_IP_PER_DAY",
        "int",
        20,
        "public",
        "Daily upload cap per IP",
        min_value=1,
        max_value=1000,
    ),
    SettingSpec(
        "RATE_LIMIT_PER_MIN",
        "int",
        120,
        "public",
        "API request rate limit per minute per IP",
        min_value=1,
        max_value=10000,
    ),
    SettingSpec(
        "ML_GATE_ENFORCE",
        "bool",
        True,
        "ml",
        "Enforce hold-out gates before activating ML models",
    ),
)

SETTINGS_BY_KEY: dict[str, SettingSpec] = {s.key: s for s in SETTINGS_LIST}


def _parse_and_validate(spec: SettingSpec, raw: Any) -> SettingValue:
    parsed: SettingValue
    if spec.value_type == "bool":
        if isinstance(raw, bool):
            parsed = raw
        elif isinstance(raw, str):
            low = raw.strip().lower()
            if low in {"true", "1", "yes", "on"}:
                parsed = True
            elif low in {"false", "0", "no", "off"}:
                parsed = False
            else:
                raise AppError("VALIDATION_ERROR", f"Invalid bool for {spec.key}: {raw!r}")
        else:
            raise AppError("VALIDATION_ERROR", f"Invalid bool for {spec.key}: {raw!r}")
    elif spec.value_type == "int":
        if isinstance(raw, bool):
            raise AppError("VALIDATION_ERROR", f"Invalid int for {spec.key}: {raw!r}")
        try:
            parsed = int(raw)
        except (TypeError, ValueError) as exc:
            raise AppError("VALIDATION_ERROR", f"Invalid int for {spec.key}: {raw!r}") from exc
    elif spec.value_type == "decimal":
        if isinstance(raw, bool):
            raise AppError("VALIDATION_ERROR", f"Invalid decimal for {spec.key}: {raw!r}")
        try:
            parsed = Decimal(str(raw))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise AppError("VALIDATION_ERROR", f"Invalid decimal for {spec.key}: {raw!r}") from exc
    else:
        parsed = str(raw)

    if (
        spec.min_value is not None
        and not isinstance(parsed, (bool, str))
        and parsed < spec.min_value
    ):
        raise AppError(
            "VALIDATION_ERROR",
            f"{spec.key} value {parsed} below minimum {spec.min_value}",
        )
    if (
        spec.max_value is not None
        and not isinstance(parsed, (bool, str))
        and parsed > spec.max_value
    ):
        raise AppError(
            "VALIDATION_ERROR",
            f"{spec.key} value {parsed} above maximum {spec.max_value}",
        )
    if spec.choices is not None and str(parsed) not in spec.choices:
        raise AppError(
            "VALIDATION_ERROR",
            f"{spec.key} value {parsed!r} must be one of {spec.choices}",
        )
    return parsed


def _serialize(val: SettingValue | None) -> str | None:
    if val is None:
        return None
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)


def _json_value(val: SettingValue) -> Any:
    if isinstance(val, Decimal):
        return str(val)
    return val


class ConfigRegistry:
    """Typed configuration store enforcing console > environment > default precedence."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def _get_spec(self, key: str) -> SettingSpec:
        spec = SETTINGS_BY_KEY.get(key)
        if spec is None:
            raise AppError("NOT_FOUND", f"Unknown configuration key: {key}")
        return spec

    def get_with_source(self, key: str) -> tuple[SettingValue, ConfigSource]:
        spec = self._get_spec(key)
        with self._sf() as session:
            entry = session.get(ConfigEntry, key)
            if entry is not None and entry.value is not None:
                return _parse_and_validate(spec, entry.value), "console"

        env_val = os.getenv(key)
        if env_val is not None and env_val != "":
            return _parse_and_validate(spec, env_val), "env"

        return spec.default, "default"

    def get(self, key: str) -> SettingValue:
        val, _ = self.get_with_source(key)
        return val

    def list_all(self) -> list[dict[str, Any]]:
        with self._sf() as session:
            overrides = {row.key: row for row in session.scalars(select(ConfigEntry)).all()}

        items: list[dict[str, Any]] = []
        for spec in SETTINGS_LIST:
            entry = overrides.get(spec.key)
            if entry is not None and entry.value is not None:
                val = _parse_and_validate(spec, entry.value)
                source: ConfigSource = "console"
            else:
                env_val = os.getenv(spec.key)
                if env_val is not None and env_val != "":
                    val = _parse_and_validate(spec, env_val)
                    source = "env"
                else:
                    val = spec.default
                    source = "default"
            items.append(
                {
                    "key": spec.key,
                    "value": _json_value(val),
                    "source": source,
                    "type": spec.value_type,
                    "default": _json_value(spec.default),
                    "min": str(spec.min_value) if spec.min_value is not None else None,
                    "max": str(spec.max_value) if spec.max_value is not None else None,
                    "choices": list(spec.choices) if spec.choices is not None else None,
                    "category": spec.category,
                    "description": spec.description,
                    "read_only": spec.read_only,
                }
            )
        return items

    def set(
        self,
        key: str,
        value: Any,
        *,
        set_by: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        spec = self._get_spec(key)
        if spec.read_only:
            raise AppError(
                "VALIDATION_ERROR",
                f"{key} is a read-only path setting; set it in the environment",
                ref=key,
            )
        parsed = _parse_and_validate(spec, value)
        serialized = _serialize(parsed)
        now = utc_now()

        with self._sf() as session:
            entry = session.get(ConfigEntry, key)
            old_serialized = entry.value if entry is not None else None
            if entry is None:
                entry = ConfigEntry(
                    key=key,
                    value=serialized,
                    value_type=spec.value_type,
                    set_by=set_by,
                    set_at=now,
                    created_at=now,
                )
                session.add(entry)
            else:
                entry.value = serialized
                entry.set_by = set_by
                entry.set_at = now

            hist = ConfigHistory(
                id=new_uuid(),
                key=key,
                old_value=old_serialized,
                new_value=serialized,
                reason=reason or "",
                set_by=set_by,
                set_at=now,
                reverted_from_id=None,
                created_at=now,
            )
            session.add(hist)
            session.commit()
            return self._hist_to_dict(hist)

    def history(self, key: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._sf() as session:
            stmt = select(ConfigHistory).order_by(
                ConfigHistory.set_at.desc(), ConfigHistory.id.desc()
            )
            if key is not None:
                stmt = stmt.where(ConfigHistory.key == key)
            rows = session.scalars(stmt.limit(limit)).all()
            return [self._hist_to_dict(r) for r in rows]

    def revert(
        self,
        history_id: str,
        *,
        set_by: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        with self._sf() as session:
            target = session.get(ConfigHistory, history_id)
            if target is None:
                raise AppError("NOT_FOUND", f"Config history entry not found: {history_id}")

            spec = self._get_spec(target.key)
            entry = session.get(ConfigEntry, target.key)
            current_val = entry.value if entry is not None else None
            restored_val = target.old_value

            if restored_val is not None:
                _parse_and_validate(spec, restored_val)

            if entry is None:
                entry = ConfigEntry(
                    key=target.key,
                    value=restored_val,
                    value_type=spec.value_type,
                    set_by=set_by,
                    set_at=now,
                    created_at=now,
                )
                session.add(entry)
            else:
                entry.value = restored_val
                entry.set_by = set_by
                entry.set_at = now

            hist = ConfigHistory(
                id=new_uuid(),
                key=target.key,
                old_value=current_val,
                new_value=restored_val,
                reason=reason or f"Revert {history_id}",
                set_by=set_by,
                set_at=now,
                reverted_from_id=target.id,
                created_at=now,
            )
            session.add(hist)
            session.commit()
            return self._hist_to_dict(hist)

    @staticmethod
    def _hist_to_dict(hist: ConfigHistory) -> dict[str, Any]:
        return {
            "id": hist.id,
            "key": hist.key,
            "old_value": hist.old_value,
            "new_value": hist.new_value,
            "reason": hist.reason,
            "set_by": hist.set_by,
            "set_at": hist.set_at.isoformat().replace("+00:00", "Z"),
            "reverted_from_id": hist.reverted_from_id,
        }
