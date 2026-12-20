"""Helper for bare-app page route tests: the AppError envelope handler and a document check."""

from __future__ import annotations

from app.api.envelope import make_envelope
from app.errors import AppError
from app.reading.page_routes import get_document_access
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AllowAllDocuments:
    """Stands in for the deal and confidentiality check (covered in tests/module)."""

    def check(self, doc_id: str, user_id: str) -> None:
        return None


def install(app: FastAPI, *, allow_documents: bool = True) -> FastAPI:
    @app.exception_handler(AppError)
    async def _handle(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=make_envelope(
                {"message": exc.message},
                status="ERROR",
                exceptions=[{"category": "SYSTEM", "code": exc.code, "ref": exc.ref}],
            ),
        )

    if allow_documents:
        app.dependency_overrides[get_document_access] = lambda: AllowAllDocuments()
    return app
