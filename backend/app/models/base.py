"""SQLAlchemy declarative base and shared column types (Spec Section 7, Annex F)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, Numeric, String, TypeDecorator
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeEngine


class ExactNumeric(TypeDecorator[Decimal]):
    """Exact Decimal column: PostgreSQL NUMERIC(p, s); exact TEXT on SQLite (no IEEE-754 float)."""

    impl = Numeric(38, 10, asdecimal=True)
    cache_ok = True

    def __init__(self, precision: int = 38, scale: int = 10) -> None:
        super().__init__()
        self.precision = precision
        self.scale = scale

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Numeric(self.precision, self.scale, asdecimal=True))
        return dialect.type_descriptor(String(64))

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if value is None:
            return None
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        if dialect.name == "postgresql":
            return dec
        return format(dec, "f")

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value))


MONEY_NUMERIC = ExactNumeric(38, 10)
PCT_NUMERIC = ExactNumeric(20, 10)
UUID_STR = String(36)


def new_uuid() -> str:
    """Generate a canonical UUID4 string."""
    return str(uuid.uuid4())


def utc_now() -> dt.datetime:
    """Return current timezone-aware UTC datetime truncated to milliseconds."""
    now = dt.datetime.now(dt.UTC)
    return now.replace(microsecond=(now.microsecond // 1000) * 1000)


class UTCDateTime(TypeDecorator[dt.datetime]):
    """Timezone-aware UTC DateTime compatible with both SQLite and PostgreSQL."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> dt.datetime | None:
        if value is None:
            return None
        if isinstance(value, str):
            dt_val = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        elif isinstance(value, dt.datetime):
            dt_val = value
        else:
            raise TypeError(f"Expected datetime or ISO string, got {type(value)}")
        if dt_val.tzinfo is None:
            return dt_val.replace(tzinfo=dt.UTC)
        return dt_val.astimezone(dt.UTC)

    def process_result_value(self, value: Any, dialect: Dialect) -> dt.datetime | None:
        if value is None:
            return None
        if isinstance(value, str):
            dt_val = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        elif isinstance(value, dt.datetime):
            dt_val = value
        else:
            raise TypeError(f"Expected datetime or ISO string, got {type(value)}")
        if dt_val.tzinfo is None:
            return dt_val.replace(tzinfo=dt.UTC)
        return dt_val.astimezone(dt.UTC)


class Base(DeclarativeBase):
    """Declarative base for all AURA-IPO database models."""
