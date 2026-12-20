"""ASGI application factory.

Two experiences are served from one origin:

* ``/`` and ``/app``    -> the built frontend (landing page and recognition app)
* ``/api/v1/*``         -> the recognition API

Serving both from one origin is a deliberate security choice: it removes the
wildcard CORS requirement the legacy app needed, and it means the browser never
holds a cross-origin credential path to the model.
"""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings, load_settings
from .auth import (
    AccessTokenService,
    Argon2PasswordHasher,
    AuthService,
    PostgresIdentityStore,
    UnconfiguredEmailDeliveryProvider,
)
from .auth.email_provider import SmtpConfig, SmtpEmailDeliveryProvider
from .auth.routes import router as auth_router
from .auth.service import TooManyRequests
from .dataset_routes import router as dataset_router
from .errors import ApiError, NotFound
from .privacy_audit import SecurityAuditLog
from .logging_setup import configure_logging, current_request_id, get_logger, reset_request_id, set_request_id
from .routes import router as api_router
from .services import RecognitionService
from .vocabulary import public_core_vocabulary, public_vocabulary

log = get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-Id"


def _valid_request_id(value: str) -> bool:
    """Accept only a short opaque token, so client input cannot pollute logs."""
    if not 8 <= len(value) <= 64:
        return False
    return all(ch.isalnum() or ch in "-_" for ch in value)


def _error_response(status: int, code: str, message: str, request_id: str | None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "requestId": request_id}},
        headers={REQUEST_ID_HEADER: request_id or ""},
    )


def _build_auth_service(settings: Settings, audit_log: SecurityAuditLog | None) -> tuple[AuthService, PostgresIdentityStore | None]:
    import secrets

    jwt_secret = settings.auth_jwt_secret.strip()
    if len(jwt_secret.encode("utf-8")) < 32:
        jwt_secret = secrets.token_urlsafe(48)

    email_provider = UnconfiguredEmailDeliveryProvider()
    if settings.email_provider == "smtp" and settings.smtp_host.strip() and settings.smtp_from.strip():
        email_provider = SmtpEmailDeliveryProvider(
            SmtpConfig(
                host=settings.smtp_host.strip(),
                port=settings.smtp_port,
                from_address=settings.smtp_from.strip(),
                username=settings.smtp_username.strip(),
                password=settings.smtp_password,
                use_starttls=settings.smtp_use_starttls,
                use_ssl=settings.smtp_use_ssl,
            )
        )

    store: PostgresIdentityStore | None = None
    if settings.database_url.strip():
        store = PostgresIdentityStore(settings.database_url.strip())
        store.ensure_migrated()

    svc = AuthService(
        store=store,
        token_service=AccessTokenService(jwt_secret, ttl_seconds=settings.auth_access_ttl_seconds),
        password_hasher=Argon2PasswordHasher(),
        email_provider=email_provider,
        audit_log=audit_log,
        refresh_ttl_seconds=settings.auth_refresh_ttl_seconds,
        public_app_url=settings.public_app_url,
        disable_rate_limits=settings.auth_disable_rate_limits,
    )
    return svc, store


def create_app(
    settings: Settings | None = None,
    service: RecognitionService | None = None,
    auth_service: AuthService | None = None,
) -> FastAPI:
    """Build the ASGI app.

    ``service`` is injectable so tests can exercise routing, validation and error
    handling without loading an 8 MB model and a MediaPipe graph.
    """
    settings = settings or load_settings()
    configure_logging(settings.log_level, settings.log_json)

    service = service or RecognitionService(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        log.info(
            "starting syne api",
            extra={"version": settings.version, "debug": settings.debug},
        )
        # Loading is synchronous and CPU/disk bound; it happens once, before the
        # first request is accepted, so no request can observe a half-built pool.
        service.start()
        app.state.service = service
        try:
            yield
        finally:
            service.stop()
            store = getattr(app.state, "identity_store", None)
            if store is not None:
                store.close()
            log.info("syne api stopped")

    app = FastAPI(
        title="Syne API",
        version=settings.version,
        description=(
            "Syne offline-first sign-language communication and recognition API. "
            "See /api/v1/gestures for currently loaded gesture capabilities."
        ),
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.service = service
    app.state.settings = settings
    audit_log = SecurityAuditLog(settings.data_dir)
    if auth_service is not None:
        app.state.auth_service = auth_service
        app.state.identity_store = None
    else:
        built_auth, built_store = _build_auth_service(settings, audit_log)
        app.state.auth_service = built_auth
        app.state.identity_store = built_store

    # ---- middleware ------------------------------------------------------
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", REQUEST_ID_HEADER, "Authorization", "X-CSRF-Token"],
            expose_headers=[REQUEST_ID_HEADER, "X-Response-Time-Ms"],
            max_age=600,
        )
    else:
        log.info("CORS disabled (no origins configured)")

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        # Accept only a sane, opaque client id; otherwise mint our own. This keeps
        # log injection and unbounded header values out of the log stream.
        incoming = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = incoming if _valid_request_id(incoming) else uuid.uuid4().hex
        token = set_request_id(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            reset_request_id(token)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        response.headers[REQUEST_ID_HEADER] = request_id
        response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.1f}"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if not request.url.path.startswith(("/assets", "/api/docs")):
            log.info(
                "http",
                extra={
                    "requestId": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "durationMs": round(elapsed_ms, 1),
                },
            )
        return response

    # ---- error handlers --------------------------------------------------
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError):
        rid = current_request_id()
        if exc.internal:
            log.warning(
                "api error",
                extra={"code": exc.code, "status": exc.status_code, "internal": exc.internal},
            )
        return _error_response(exc.status_code, exc.code, exc.message, rid)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        rid = current_request_id()
        details = [
            {
                "field": ".".join(str(p) for p in err.get("loc", ()) if p != "body"),
                "issue": err.get("msg", "invalid"),
            }
            for err in exc.errors()[:5]
        ]
        log.info("request validation failed", extra={"errors": details})
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "One or more fields were invalid.",
                    "requestId": rid,
                    "details": details,
                }
            },
            headers={REQUEST_ID_HEADER: rid or ""},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException):
        rid = current_request_id()
        if exc.status_code == 404:
            return _error_response(404, "not_found", "No such endpoint.", rid)
        if exc.status_code == 405:
            return _error_response(405, "method_not_allowed", "Method not allowed.", rid)
        return _error_response(exc.status_code, "http_error", str(exc.detail), rid)

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception):
        rid = current_request_id()
        # Full trace server-side; opaque message client-side.
        log.exception("unhandled exception")
        return _error_response(
            500,
            "internal_error",
            "An unexpected error occurred. Quote the request id when reporting it.",
            rid,
        )

    # ---- api -------------------------------------------------------------
    app.include_router(api_router, prefix=settings.api_prefix)
    app.include_router(dataset_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)

    @app.exception_handler(TooManyRequests)
    async def handle_rate_limit_error(request: Request, exc: TooManyRequests):
        rid = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=exc.status_code,
            headers={"Retry-After": str(exc.retry_after_seconds)},
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "requestId": rid,
                }
            },
        )

    @app.get("/api", include_in_schema=False, tags=["meta"])
    def api_index() -> dict:
        return {
            "name": "Syne API",
            "version": settings.version,
            "prefix": settings.api_prefix,
            "docs": "/api/docs",
            "endpoints": [
                f"{settings.api_prefix}/health",
                f"{settings.api_prefix}/gestures",
                f"{settings.api_prefix}/model/info",
                f"{settings.api_prefix}/models",
                f"{settings.api_prefix}/predict/image",
                f"{settings.api_prefix}/predict/frame",
                f"{settings.api_prefix}/dataset",
            ],
            "vocabularySize": len(public_vocabulary()),
            "coreVocabularySize": len(public_core_vocabulary()),
        }

    # ---- product documentation ------------------------------------------
    # The landing page links to the engineering documentation. Serving it from the
    # same origin keeps those links live instead of pointing at a repository the
    # reader may not have. Restricted to .md/.txt inside docs_dir, read-only.
    docs_root = settings.docs_dir.resolve() if settings.docs_dir else None
    if docs_root and docs_root.is_dir():
        from fastapi.responses import PlainTextResponse

        @app.get("/docs/{filename}", include_in_schema=False)
        def serve_doc(filename: str):
            if "/" in filename or "\\" in filename or filename.startswith("."):
                raise NotFound()
            if not filename.lower().endswith((".md", ".txt")):
                raise NotFound()
            candidate = (docs_root / filename).resolve()
            if docs_root not in candidate.parents or not candidate.is_file():
                raise NotFound()
            return PlainTextResponse(candidate.read_text(encoding="utf-8", errors="replace"))

        @app.get("/LICENSE", include_in_schema=False)
        def serve_licence():
            # The footer links here, so the licence must be reachable at runtime.
            licence = docs_root.parent / "LICENSE"
            if not licence.is_file():
                raise NotFound()
            return PlainTextResponse(licence.read_text(encoding="utf-8", errors="replace"))

        @app.get("/docs", include_in_schema=False)
        def docs_index() -> dict:
            items = sorted(
                p.name for p in docs_root.glob("*.md")
            )
            return {"documents": items, "note": "GET /docs/{filename} returns the raw Markdown."}

    # ---- static frontend (production build) ------------------------------
    static_dir = settings.static_dir
    if static_dir and static_dir.is_dir():
        index_file = static_dir / "index.html"
        resolved_root = static_dir.resolve()

        @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith(("api/", "api", "docs/")):
                raise NotFound()
            if full_path:
                # Path traversal guard: resolve first, then require containment.
                candidate = (resolved_root / full_path).resolve()
                if resolved_root in candidate.parents and candidate.is_file():
                    return FileResponse(candidate)
            if index_file.is_file():
                headers = {"Cache-Control": "no-cache"}
                return FileResponse(index_file, headers=headers)
            raise NotFound("Frontend build not found.")

        log.info("serving frontend build", extra={"staticDir": str(static_dir)})
    else:
        @app.get("/", include_in_schema=False)
        def root_placeholder() -> dict:
            return {
                "name": "Syne API",
                "message": (
                    "API is running. The frontend build was not found at SIGNARY_STATIC_DIR. "
                    "Run 'npm run build' in frontend/ or use the Vite dev server on :5173."
                ),
                "api": "/api",
            }

    return app


app = create_app()
