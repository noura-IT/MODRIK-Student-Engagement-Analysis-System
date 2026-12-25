"""Application factory."""
import logging
import uuid
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from ..config import get_settings, Settings
from ..db.session import make_engine, make_session_factory
from ..services.errors import ServiceError
from ..services.auth import RateLimiter
from .deps import cookie_is_secure
from .routers import students, recommendations, statistics, configurations, users, assignments, permissions, audit, data, health, auth, about

log = logging.getLogger("modrik")
MAX_BODY_BYTES = 1_048_576


def create_app(settings: Settings = None, engine=None) -> FastAPI:
    settings = settings or get_settings()
    engine = engine or make_engine(settings.database_url)
    # The interactive API documentation describes every endpoint to anyone who can reach the server, so it exists only
    # outside production (MODRIK_ENV=development or test).
    docs = settings.env != "production"
    app = FastAPI(title="MODRIK API", version="0.8.0", docs_url="/api/docs" if docs else None,
                  openapi_url="/api/openapi.json" if docs else None, redoc_url=None)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.login_limiter = RateLimiter()
    if settings.auth_mode == "dev_header":
        log.warning("MODRIK_AUTH_MODE=dev_header (env=%s): acting user taken from X-Dev-User. Development only.", settings.env)

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        rid = uuid.uuid4().hex[:16]
        request.state.request_id = rid
        # Refuse oversized request bodies before reading them (every legitimate request is a few kilobytes).
        cl = request.headers.get("content-length")
        if cl is not None:
            if not cl.isdigit():
                return JSONResponse(status_code=400, headers={"X-Request-ID": rid}, content={"error": "BadRequest", "detail": "invalid Content-Length", "request_id": rid})
            if int(cl) > MAX_BODY_BYTES:
                return JSONResponse(status_code=413, headers={"X-Request-ID": rid}, content={"error": "PayloadTooLarge", "detail": "request body too large", "request_id": rid})
        # CSRF defence for cookie authentication, on top of SameSite=Strict: every state-changing API request must
        # carry a custom header that a cross-site form or image cannot add. No CORS is configured, so browsers
        # also refuse cross-origin scripts from adding it.
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith("/api/"):
            if request.headers.get("x-requested-with", "").lower() != "modrik":
                return JSONResponse(status_code=403, headers={"X-Request-ID": rid},
                                    content={"error": "CsrfCheckFailed", "detail": "missing X-Requested-With header", "request_id": rid})
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        if cookie_is_secure(request):      # only meaningful (and only sent) over HTTPS
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        path = request.url.path
        if path.startswith("/api/v1"):
            response.headers["Cache-Control"] = "no-store"
        elif path == "/" or path.startswith("/app"):
            # The interface is plain files from this server: no inline scripts or styles, no third-party hosts.
            response.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
                                                          "img-src 'self' data:; connect-src 'self'; frame-src 'self' blob:; frame-ancestors 'none'; "
                                                          "base-uri 'self'; form-action 'self'")
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status_code, content={"error": type(exc).__name__, "detail": str(exc),
                                                                  "request_id": getattr(request.state, "request_id", None)})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        problems = [{"loc": [str(x) for x in e.get("loc", [])], "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": "RequestValidationError", "detail": "invalid request",
                                                      "problems": problems, "request_id": getattr(request.state, "request_id", None)})

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        rid = getattr(request.state, "request_id", None)
        log.exception("unhandled error (request %s)", rid)
        return JSONResponse(status_code=500, content={"error": "InternalError", "detail": "internal error", "request_id": rid})

    from fastapi.responses import RedirectResponse
    from fastapi.staticfiles import StaticFiles
    from ..config import ROOT

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/app/")

    app.mount("/app", StaticFiles(directory=str(ROOT / "modrik" / "web"), html=True), name="web")

    prefix = "/api/v1"
    for r in (health, auth, about, students, recommendations, statistics, configurations, users, assignments, permissions, audit, data):
        app.include_router(r.router, prefix=prefix)
    return app
