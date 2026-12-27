import logging
import time
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.auth import router as auth_router
from app.api.eval_runner import router as eval_runner_router
from app.api.evaluation import router as evaluation_router
from app.api.gateway import router as gateway_router
from app.api.health import router as health_router
from app.api.observability import router as observability_router
from app.api.prompts import router as prompts_router
from app.api.refund_agent import router as refund_agent_router
from app.core.config import settings
from app.core.exceptions import AppBaseException
from app.core.logging import configure_logging, request_id_var
from app.services import observability_service

configure_logging(json_logs=settings.APP_ENV != "development")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Start background observability trace worker and drain on shutdown."""
    observability_service.start_trace_worker()
    yield
    await observability_service.flush_traces()
    await observability_service.stop_trace_worker()


app = FastAPI(
    title=settings.APP_NAME,
    description="Multi-tenant LLM Gateway Platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://tomato-ai-frontend-0l3b.onrender.com",
    ],
    allow_origin_regex=r"https://.*\.onrender\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Bind a correlation request_id and log request completion."""
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = req_id
    token = request_id_var.set(req_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "request_completed method=%s path=%s status_code=%s duration_ms=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        response.headers["X-Request-ID"] = req_id
        return response
    finally:
        request_id_var.reset(token)


@app.exception_handler(AppBaseException)
async def centralized_exception_handler(request: Request, exc: AppBaseException) -> JSONResponse:
    """Global handler for all centralized AppBaseException instances."""
    if exc.status_code >= 500:
        logger.error(
            "[GlobalHandler] %s -> %s: %s",
            request.url.path,
            exc.status_code,
            exc.message,
            exc_info=exc,
        )
    else:
        logger.warning(
            "[GlobalHandler] %s -> %s: %s",
            request.url.path,
            exc.status_code,
            exc.message,
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.code,
            "detail": exc.message,
            "request_id": request_id_var.get(),
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return validation errors without echoing raw request input (prompts/PII)."""
    sanitized = [
        {"loc": err.get("loc"), "msg": err.get("msg"), "type": err.get("type")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": "ValidationError",
            "detail": sanitized,
            "request_id": request_id_var.get(),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler for unexpected errors with a single boundary log."""
    logger.error(
        "Unhandled error on %s",
        request.url.path,
        exc_info=(exc.__class__, exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "InternalServerError",
            "detail": "An unexpected internal error occurred",
            "request_id": request_id_var.get(),
        },
    )


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(gateway_router)
app.include_router(evaluation_router)
app.include_router(prompts_router)
app.include_router(eval_runner_router)
app.include_router(observability_router)
app.include_router(refund_agent_router)


@app.get("/")
async def root() -> dict[str, str]:
    """Return basic service metadata."""
    return {
        "message": "Welcome to Tomato AI Platform",
        "version": "0.1.0",
        "status": "running",
    }
