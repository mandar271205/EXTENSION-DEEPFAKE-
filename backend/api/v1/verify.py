import json
import logging
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from db.database import get_conn, utc_now
from middleware.auth import require_client_id
from middleware.rate_limiter import check_rate_limit
from models.image_model import ModelUnavailable as ImageModelUnavailable
from models.image_model import predict_image
from models.text_model import ModelUnavailable as TextModelUnavailable
from models.text_model import predict_text


router = APIRouter()
logger = logging.getLogger("trustengine.verify")

MAX_IMAGE_SIZE = 10 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


class TextVerifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    platform: str = "unknown"
    context: Optional[dict] = None


def _save_scan(scan_type: str, platform: Optional[str], result: dict, request_id: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO scan_logs (
                scan_type, platform, status, score, label, model_version,
                signals_json, request_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scan_type,
                platform,
                result["status"],
                float(result["score"]),
                result.get("label"),
                result.get("model_version"),
                json.dumps(result.get("signals", {})),
                request_id,
                utc_now(),
            ),
        )


@router.post("/verify/text")
def verify_text(payload: TextVerifyRequest, client_id: str = Depends(require_client_id)):
    check_rate_limit(client_id)
    text = payload.text.strip()
    if len(text) < 3:
        raise HTTPException(status_code=400, detail="Text too short to analyze")

    request_id = str(uuid.uuid4())[:8]
    logger.info("[%s] Text scan | platform=%s | len=%s", request_id, payload.platform, len(text))

    try:
        result = predict_text(text)
    except TextModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Text model unavailable: {exc}") from exc

    _save_scan("text", payload.platform, result, request_id)
    return {**result, "request_id": request_id}


@router.post("/verify/image")
async def verify_image(file: UploadFile = File(...), client_id: str = Depends(require_client_id)):
    check_rate_limit(client_id)
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail=f"Unsupported image type: {file.content_type}")

    image_bytes = await file.read()
    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image too large; max 10MB")
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty image file")

    request_id = str(uuid.uuid4())[:8]
    logger.info("[%s] Image scan | type=%s | size=%s", request_id, file.content_type, len(image_bytes))

    try:
        result = predict_image(image_bytes)
    except ImageModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Image model unavailable: {exc}") from exc

    _save_scan("image", None, result, request_id)
    return {**result, "request_id": request_id}
