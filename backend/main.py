import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from api.v1 import contacts, health, scans, verify
from api.v1 import analyse, autopilot  # SecureVista v2.3 additive
from config import settings
from db.database import init_db
from models.model_cache import load_all_models


logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("trustengine")


class RequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        start = time.time()
        response = await call_next(request)
        duration_ms = round((time.time() - start) * 1000, 1)
        response.headers["X-Request-Id"] = request_id
        logger.info(
            "[%s] %s %s -> %s (%sms)",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.WARM_MODELS_ON_STARTUP:
        load_all_models(strict=False)
    logger.info("TrustEngine server ready.")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="2.3.0",
    description=(
        "TrustEngine API + SecureVista v2.3 — Cyber fraud detection with "
        "HF models (DistilBERT, WavLM, ONNX URL CNN) and NVIDIA NIM Autopilot."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_origin_regex=settings.ALLOWED_ORIGIN_REGEX,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["X-Client-Id", "Content-Type"],
)
app.add_middleware(RequestLogMiddleware)

app.include_router(verify.router,    prefix=settings.API_PREFIX, tags=["Verify"])
app.include_router(contacts.router,  prefix=settings.API_PREFIX, tags=["Contacts"])
app.include_router(scans.router,     prefix=settings.API_PREFIX, tags=["Scans"])
app.include_router(health.router,    prefix=settings.API_PREFIX, tags=["Health"])
# ── SecureVista v2.3 — Additive Routers ──────────────────────────────────────
app.include_router(analyse.router,   prefix=settings.API_PREFIX, tags=["SecureVista Analyse"])
app.include_router(autopilot.router, prefix=settings.API_PREFIX, tags=["SecureVista Autopilot"])


@app.get("/")
def root():
    return {"service": settings.APP_NAME, "version": "1.0.0", "health": f"{settings.API_PREFIX}/healthz"}
