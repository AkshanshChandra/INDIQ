"""INDIQ API application."""

import time
import uuid

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from app import __version__
from app.ai.llm import AIError
from app.api.v1 import ai, articles, datasets, economy, explore, export, geo, ingestion, insights, regions, reports, seo, system
from app.core.cache import get_cache
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

settings = get_settings()
configure_logging(settings.log_level, json=settings.environment != "development")
log = get_logger("api")

app = FastAPI(
    title="INDIQ API",
    version=__version__,
    summary="India, Decoded. Open, versioned access to India's public data: regions, geography, datasets, provenance, comparisons and insights.",
    description=(
        "The API behind [INDIQ](https://github.com/AkshanshChandra/civicpulse), an open geospatial data platform for India.\n\n"
        "Public read endpoints need no authentication. Management endpoints (`POST /ingestion/*`) require an `X-API-Key` header.\n\n"
        "Every dataset carries its source, licence and attribution. Please credit the original publisher when you reuse data."
    ),
    docs_url=None,  # served below with INDIQ branding
    redoc_url=None,
    openapi_url="/api/v1/openapi.json",
    license_info={"name": "MIT (code); see each dataset for data licences"},
)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST", "PUT", "DELETE"],
                   allow_headers=["Content-Type", "X-API-Key", "X-INDIQ-Client"],
                   max_age=600)

RATE_EXEMPT = ("/api/v1/health",)
# Vector tiles are cached, bounded (one tile pyramid of 771 polygons) and requested in bursts while panning.
RATE_EXEMPT_PREFIXES = ("/api/v1/geo/tiles/",)


@app.middleware("http")
async def platform_middleware(request: Request, call_next):  # noqa: ANN001, ANN201
    request_id = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:16]
    structlog.contextvars.bind_contextvars(request_id=request_id)
    start = time.perf_counter()
    limit = settings.rate_limit_per_minute
    if limit and request.url.path.startswith("/api/") and request.url.path not in RATE_EXEMPT \
            and not request.url.path.startswith(RATE_EXEMPT_PREFIXES):
        client = request.client.host if request.client else "unknown"
        window = int(time.time() // 60)
        count = get_cache().incr_window(f"rl:{client}:{window}", 60)
        if count > limit:
            return JSONResponse({"error": {"code": "rate_limited", "message": "Too many requests. Please slow down."}}, status_code=429,
                                headers={"Retry-After": str(60 - int(time.time()) % 60)})
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    private = request.url.path.startswith(("/api/v1/ai", "/api/v1/reports", "/api/v1/admin"))
    if private:
        response.headers["Cache-Control"] = "private, no-store"
    elif request.url.path.startswith("/api/v1") and request.method == "GET" and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "public, max-age=60"
    # API payloads (JSON, tiles) must not appear in search results; rendered pages set their own X-Robots-Tag.
    if request.url.path.startswith("/api/") and "x-robots-tag" not in response.headers:
        response.headers["X-Robots-Tag"] = "noindex"
    log.info("request", method=request.method, path=request.url.path, status=response.status_code,
             ms=round((time.perf_counter() - start) * 1000, 1))
    structlog.contextvars.clear_contextvars()
    return response


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    code = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 413: "payload_too_large",
            415: "unsupported_media_type", 422: "invalid_request", 429: "rate_limited"}.get(exc.status_code, "error")
    return JSONResponse({"error": {"code": code, "message": str(exc.detail)}}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(AIError)
async def ai_error(_: Request, exc: AIError) -> JSONResponse:
    return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", []) if p not in ("query", "body"))
    return JSONResponse({"error": {"code": "invalid_request", "message": f"{where}: {first.get('msg', 'invalid input')}", "details": [{k: v for k, v in e.items() if k in ("type", "loc", "msg")} for e in exc.errors()[:5]]}},
                        status_code=422)


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_error", error_type=type(exc).__name__)
    return JSONResponse({"error": {"code": "internal_error", "message": "Something went wrong on our side."}}, status_code=500)


@app.get("/api/docs", include_in_schema=False)
def swagger_ui() -> HTMLResponse:
    return get_swagger_ui_html(openapi_url=app.openapi_url, title="INDIQ API · Interactive docs", swagger_favicon_url="/favicon.png",
                               swagger_ui_parameters={"defaultModelsExpandDepth": 0, "docExpansion": "list"})


@app.get("/api/redoc", include_in_schema=False)
def redoc() -> HTMLResponse:
    return get_redoc_html(openapi_url=app.openapi_url, title="INDIQ API · Reference", redoc_favicon_url="/favicon.png")


for module in (system, regions, geo, economy, seo, datasets, explore, insights, ingestion, export, ai, reports, articles):
    app.include_router(module.router, prefix="/api/v1")
app.include_router(articles.admin, prefix="/api/v1")
