import logging
import uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .agent import investigate
from .config import Settings
from .github import parse_run_url, redact
from .limits import DemoLimits
from .schemas import InvestigationError, InvestigationRequest

settings = Settings()
logger = logging.getLogger("ci_investigator")
app = FastAPI(title="CI Failure Investigator", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=[settings.dev_origin], allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def error(code: str, message: str, status: int, request_id: str = ""):
    return JSONResponse({"error": {"code": code, "message": message, "request_id": request_id}}, status_code=status)


def sanitize_response(value, token: str):
    if isinstance(value, str):
        return redact(value.replace(token, "[REDACTED]") if token else value)
    if isinstance(value, list):
        return [sanitize_response(item, token) for item in value]
    if isinstance(value, dict):
        return {key: sanitize_response(item, token) for key, item in value.items()}
    return value


@app.middleware("http")
async def headers_and_limits(request: Request, call_next):
    request_id = uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    return response


@app.exception_handler(InvestigationError)
async def investigation_error(request: Request, exc: InvestigationError):
    logger.warning("investigation_error code=%s request_id=%s", exc.code, request.state.request_id)
    return error(exc.code, exc.message, exc.status, request.state.request_id)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return error("invalid_request", "Expected a JSON object containing only a valid run_url.", 422, request.state.request_id)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    logger.error("unexpected_error type=%s request_id=%s", type(exc).__name__, request.state.request_id)
    return error("internal_error", "Investigation could not complete. Use the request ID when checking server logs.", 500, request.state.request_id)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    # This is configuration readiness, not a billed model invocation or remote outage probe.
    if not settings.model_ready:
        return JSONResponse({"status": "not_ready", "reason": "model_unconfigured"}, status_code=503)
    try:
        with DemoLimits(settings) as limits:
            limits.status()
    except InvestigationError as exc:
        return JSONResponse({"status": "not_ready", "reason": exc.code}, status_code=503)
    return {"status": "ready", "checks": {
        "model_configuration": "present", "allowance_storage": "available",
        "web_research_configuration": "present" if settings.tavily_api_key.get_secret_value() else "not_configured",
    }}


@app.get("/api/allowance")
def allowance():
    with DemoLimits(settings) as limits:
        return limits.status()


@app.post("/api/investigate")
async def start_investigation(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise InvestigationError("invalid_request", "Content-Type must be application/json.", 415)
    if request.headers.get("content-encoding", "identity").lower() != "identity":
        raise InvestigationError("invalid_request", "Compressed request bodies are not supported.", 415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 2048:
            raise InvestigationError("request_too_large", "Request body must not exceed 2 KB.", 413)
        body.extend(chunk)
    try:
        payload = InvestigationRequest.model_validate_json(bytes(body))
    except ValueError as exc:
        raise InvestigationError("invalid_request", "Supply a valid run_url and allowed action, with a question or comparison_run_url when required.") from exc
    owner, repo, run_id = parse_run_url(payload.run_url)
    if payload.comparison_run_url:
        other_owner, other_repo, _ = parse_run_url(payload.comparison_run_url)
        if (owner.lower(), repo.lower()) != (other_owner.lower(), other_repo.lower()):
            raise InvestigationError("comparison_repository", "Comparison runs must belong to the same public repository.")
    if not settings.model_ready:
        raise InvestigationError("model_unconfigured", "Configure the Azure model before starting an investigation.", 503)
    with DemoLimits(settings) as limits:
        ticket = await run_in_threadpool(limits.admit)
        try:
            logger.info("investigation_started request_id=%s", request.state.request_id)
            try:
                result = await run_in_threadpool(investigate, settings, owner, repo, run_id, payload)
            except httpx.HTTPError as exc:
                raise InvestigationError("github_network", "A GitHub read timed out or failed. Try again shortly.", 502) from exc
            token = settings.github_token.get_secret_value()
            logger.info("investigation_completed request_id=%s status=%s", request.state.request_id, result["status"])
            return JSONResponse(sanitize_response(sanitize_response(result, token), settings.tavily_api_key.get_secret_value()))
        finally:
            await run_in_threadpool(limits.release, ticket)


if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/")
def index():
    if (DIST / "index.html").is_file():
        return FileResponse(DIST / "index.html")
    return JSONResponse({"message": "Frontend is not built. Start Vite for development or build frontend assets; see README."})
