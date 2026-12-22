"""AURA-IPO FastAPI application factory."""

from __future__ import annotations

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import routes_conflicts
from app.api.envelope import ENGINE_VERSION, make_envelope
from app.api.middleware import RequestContextAndIdempotencyMiddleware
from app.api.routes_admin import router as admin_router
from app.api.routes_audit import router as audit_router
from app.api.routes_bank_figures import router as bank_figures_router
from app.api.routes_calculations import router as calculations_router
from app.api.routes_deals import fields_router as fields_lineage_router
from app.api.routes_deals import router as deals_router
from app.api.routes_documents import router as documents_router
from app.api.routes_evidence import router as evidence_router
from app.api.routes_extract import router as extract_router
from app.api.routes_gold_label import router as gold_label_router
from app.api.routes_jobs import router as jobs_router
from app.api.routes_narrative import router as narrative_router
from app.api.routes_observability import router as observability_router
from app.api.routes_outputs import router as outputs_router
from app.api.routes_policy import router as policy_router
from app.api.routes_users import router as users_router
from app.config import get_database_url, load_dotenv_if_present
from app.db import create_session_factory, init_db
from app.errors import AppError
from app.observability.logging import get_request_id, redact_secrets
from app.observability.metrics import MetricsRegistry
from app.reading.page_routes import get_user_directory
from app.reading.page_routes import router as page_router
from app.review.roles import DbUserDirectory
from app.runtime_config import ConfigRegistry
from app.secret_store import SecretStore
from app.security.auth_secret_file import load_or_create_auth_secret
from app.security.headers import SecurityHeadersMiddleware
from app.security.static_csp import HashedStaticFiles


def create_app(*, database_url: str | None = None, init_on_create: bool = False) -> FastAPI:
    """Create and configure the AURA-IPO FastAPI application."""
    load_dotenv_if_present()
    db_url = database_url or get_database_url()
    session_factory = create_session_factory(db_url)
    if init_on_create:
        init_db(session_factory)

    def _resume_reading(app_inst: FastAPI) -> None:
        """Finish document reads that a restart cut off, one at a time, in the background."""
        from app.reading.job import get_worker

        worker = get_worker(app_inst)
        if worker.recover_interrupted() or worker.has_pending():
            threading.Thread(target=worker.drain, name="resume-reading", daemon=True).start()

    @asynccontextmanager
    async def lifespan(app_inst: FastAPI) -> AsyncIterator[None]:
        if not app_inst.state.db_initialized:
            init_db(app_inst.state.session_factory)
            app_inst.state.db_initialized = True
        if getattr(app_inst.state, "extract_autorun", True):
            _resume_reading(app_inst)
        yield

    app = FastAPI(
        title="AURA-IPO",
        description="AI-assisted IPO note and investment working desk. Decision support only.",
        version=ENGINE_VERSION,
        lifespan=lifespan,
    )
    app.state.session_factory = session_factory
    app.state.db_initialized = init_on_create
    app.state.config_registry = ConfigRegistry(session_factory)
    app.state.secret_store = SecretStore(session_factory)
    app.state.metrics = MetricsRegistry()
    app.state.auth_secret = load_or_create_auth_secret()

    app.add_middleware(RequestContextAndIdempotencyMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=make_envelope(
                {"message": exc.message, "details": exc.details},
                status="ERROR",
                exceptions=[{"category": "SYSTEM", "code": exc.code, "ref": exc.ref}],
                run_id=get_request_id(),
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = [
            {
                "loc": err.get("loc"),
                "msg": err.get("msg"),
                "type": err.get("type"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=make_envelope(
                {"message": "Request validation failed", "errors": safe_errors},
                status="ERROR",
                exceptions=[{"category": "VALIDATION", "code": "VALIDATION_ERROR", "ref": ""}],
                run_id=get_request_id(),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("aura.api").error(
            "Unhandled %s on %s %s: %s",
            type(exc).__name__,
            request.method,
            request.url.path,
            redact_secrets(type(exc).__name__),
        )
        return JSONResponse(
            status_code=500,
            content=make_envelope(
                {"message": "Internal server error"},
                status="ERROR",
                exceptions=[{"category": "SYSTEM", "code": "INTERNAL", "ref": ""}],
                run_id=get_request_id(),
            ),
        )

    app.include_router(observability_router)
    app.include_router(admin_router)
    app.include_router(audit_router)
    app.include_router(jobs_router)
    app.include_router(users_router)
    app.include_router(routes_conflicts.router)
    app.include_router(evidence_router)
    app.include_router(gold_label_router)
    app.include_router(page_router, prefix="/api/v1")
    app.include_router(deals_router)
    app.include_router(fields_lineage_router)
    app.include_router(documents_router)
    app.include_router(extract_router)
    app.include_router(calculations_router)
    app.include_router(policy_router)
    app.include_router(bank_figures_router)
    app.include_router(outputs_router)
    app.include_router(narrative_router)

    # Router registration blocks. Each handover part adds new routers only inside its own block.
    # --- part 1 (data and AI) routers ---

    # --- part 2 (decisions and quality) routers ---
    from app.api.routes_exceptions import router as exceptions_router
    from app.api.routes_snapshots import router as snapshots_router
    from app.api.routes_workflow import router as workflow_router

    app.include_router(exceptions_router)
    app.include_router(workflow_router)
    app.include_router(snapshots_router)

    # --- part 3 (platform and delivery) routers ---
    from app.api.routes_auth import router as auth_router

    app.include_router(auth_router)

    app.dependency_overrides[get_user_directory] = lambda: DbUserDirectory(session_factory)

    web_out = Path(__file__).resolve().parents[2] / "web" / "out"
    if web_out.is_dir():
        app.mount("/", HashedStaticFiles(directory=str(web_out), html=True), name="web")

    return app


app = create_app()
