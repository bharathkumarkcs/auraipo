"""Page image and box overlay routes (P2.10), mounted under /api/v1 by the app factory.

ACCESS (three checks, in this order, all before any page data is touched):
1. `require_reader`: acting user (header `X-Acting-User`) with a read role (the
   READ_AUDIT_REPLAY_EXPORT set of the Annex E.4 matrix). No header, unknown user, AI actor or no
   known role gives 403.
2. `authorize_document`: the document must exist, belong to a deal the user may see, and be at a
   confidentiality level the user's roles may view (`app.vault.access`). Foreign or unknown
   documents answer 404, a level above the role answers 403.
3. Input limits: `doc_id` is 1-64 characters of [A-Za-z0-9_-]; `dpi` is MIN_DPI..MAX_DPI.
All errors use the standard envelope (AppError). `get_page_source` builds a source over the vault
blob of that document (`app.reading.page_source`); tests override it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from sqlalchemy.orm import Session, sessionmaker

from app.errors import AppError
from app.models.review import User
from app.reading.overlay import MAX_DPI, MIN_DPI, overlay_for_rows
from app.reading.types import Row
from app.vault.access import require_document

DEFAULT_DPI = 150
READ_ROLES = frozenset(
    {"MAKER", "CHECKER", "APPROVER", "REVIEWER", "POLICY_OWNER", "ADMIN", "AUDITOR"}
)
AI_ROLE = "AI"
DocId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


class UserDirectory(Protocol):
    def roles_for(self, user_id: str) -> Sequence[str] | None:
        """Roles of an active user, or None when the user is unknown or inactive."""
        ...


def _not_wired(what: str) -> AppError:
    return AppError("INTERNAL", f"{what} is not wired", http_status=501)


def get_user_directory() -> UserDirectory:
    raise _not_wired("user directory")


def _forbidden(code: str, message: str) -> AppError:
    return AppError(code, message)


def require_reader(
    directory: Annotated[UserDirectory, Depends(get_user_directory)],
    x_acting_user: Annotated[str | None, Header(alias="X-Acting-User")] = None,
) -> str:
    """Return the acting user id when the user may read pages; otherwise raise 403."""
    if not x_acting_user:
        raise _forbidden("ROLE_FORBIDDEN", "Missing X-Acting-User header")
    roles = directory.roles_for(x_acting_user)
    if roles is None:
        raise _forbidden("ROLE_FORBIDDEN", "Unknown or inactive user")
    if READ_ROLES & set(roles):
        return x_acting_user
    if AI_ROLE in roles:
        raise _forbidden("AI_ACTOR_FORBIDDEN", "AI actor may not read page images")
    raise _forbidden("ROLE_FORBIDDEN", "Role not permitted to read pages")


class DocumentAccess(Protocol):
    def check(self, doc_id: str, user_id: str) -> None:
        """Raise AppError unless the user may see this document (deal and confidentiality)."""
        ...


class DbDocumentAccess:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def check(self, doc_id: str, user_id: str) -> None:
        with self._sf() as db:
            user = db.get(User, user_id)
            if user is None or not user.active:
                raise _forbidden("ROLE_FORBIDDEN", "Unknown or inactive user")
            require_document(db, user, doc_id)


def get_document_access(request: Request) -> DocumentAccess:
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise _not_wired("document access")
    return DbDocumentAccess(factory)


def authorize_document(
    doc_id: DocId,
    user_id: Annotated[str, Depends(require_reader)],
    access: Annotated[DocumentAccess, Depends(get_document_access)],
) -> None:
    access.check(doc_id, user_id)


router = APIRouter(
    prefix="/documents/{doc_id}/pages",
    tags=["reading"],
    dependencies=[Depends(require_reader), Depends(authorize_document)],
)


class PageSource(Protocol):
    page_count: int

    def page_png(self, doc_id: str, page_index: int, dpi: int) -> bytes: ...

    def page_size(self, doc_id: str, page_index: int) -> tuple[float, float]: ...

    def rows(self, doc_id: str, page_index: int) -> list[Row]: ...


def get_page_source(request: Request, doc_id: DocId) -> PageSource:
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise _not_wired("page source")
    from app.reading.page_source import vault_page_source

    return vault_page_source(request.app, doc_id)


Source = Annotated[PageSource, Depends(get_page_source)]


def _check_page(source: PageSource, page_index: int) -> None:
    if not 0 <= page_index < source.page_count:
        raise AppError("NOT_FOUND", "Page not found")


@router.get("/{page_index}/image")
def page_image(
    doc_id: DocId,
    page_index: int,
    source: Source,
    dpi: Annotated[int, Query(ge=MIN_DPI, le=MAX_DPI)] = DEFAULT_DPI,
) -> Response:
    _check_page(source, page_index)
    png = source.page_png(doc_id, page_index, dpi)
    return Response(
        content=png,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.get("/{page_index}/boxes")
def page_boxes(doc_id: DocId, page_index: int, source: Source) -> dict[str, object]:
    _check_page(source, page_index)
    width, height = source.page_size(doc_id, page_index)
    items = overlay_for_rows(source.rows(doc_id, page_index), width, height)
    return {
        "page_index": page_index,
        "items": [
            {"label": i.label, "page_index": i.page_index,
             "box": {k: str(v) for k, v in i.box.model_dump().items()}}
            for i in items
        ],
    }  # fmt: skip
