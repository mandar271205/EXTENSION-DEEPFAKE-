from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class TextVerifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    platform: Literal["gmail", "instagram", "unknown"] = "unknown"
    context: Optional[dict] = None


class VerifyResponse(BaseModel):
    status: Literal["Authentic", "Uncertain", "Imposter", "Offline"]
    score: float
    label: str
    signals: dict[str, Any]
    model_version: str
    request_id: str
