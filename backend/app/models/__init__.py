"""Import all ORM models so Base.metadata registers every Spec Section 7 table."""

from app.models.admin import ConfigEntry, ConfigHistory, SecretEntry, UsageEvent
from app.models.ai import (
    Exemplar,
    FailoverEvent,
    LlmCall,
    MlModel,
    ProviderHealth,
    VerifiedCache,
)
from app.models.base import Base
from app.models.calc import FormulaDef, MetricInput, MetricRun
from app.models.conflicts import Conflict, ConflictDecision, ConflictMember
from app.models.deals import Deal
from app.models.documents import Block, Cell, Document, Page, Section, Snapshot, Table
from app.models.fields import AcceptedValue, FieldCandidate, FieldDef, GraphEdge
from app.models.jobs import IdempotencyRecord, JobExecution, OutboxEvent
from app.models.outputs import NoteClaim, NoteSection, OutputBuild
from app.models.policy import (
    ComplianceResult,
    ComplianceRun,
    ExceptionRecord,
    ExposureSnapshot,
    PolicyPack,
    PolicyRule,
)
from app.models.review import AuditEvent, Review, User

__all__ = [
    "AcceptedValue",
    "AuditEvent",
    "Base",
    "Block",
    "Cell",
    "ComplianceResult",
    "ComplianceRun",
    "ConfigEntry",
    "ConfigHistory",
    "Conflict",
    "ConflictDecision",
    "ConflictMember",
    "Deal",
    "Document",
    "ExceptionRecord",
    "Exemplar",
    "ExposureSnapshot",
    "FailoverEvent",
    "FieldCandidate",
    "FieldDef",
    "FormulaDef",
    "GraphEdge",
    "IdempotencyRecord",
    "JobExecution",
    "LlmCall",
    "MetricInput",
    "MetricRun",
    "MlModel",
    "NoteClaim",
    "NoteSection",
    "OutboxEvent",
    "OutputBuild",
    "Page",
    "PolicyPack",
    "PolicyRule",
    "ProviderHealth",
    "Review",
    "SecretEntry",
    "Section",
    "Snapshot",
    "Table",
    "UsageEvent",
    "User",
    "VerifiedCache",
]
