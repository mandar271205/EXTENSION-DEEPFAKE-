from typing import Optional

from fastapi import Header, HTTPException

from config import settings


def require_client_id(x_client_id: Optional[str] = Header(default=None)) -> str:
    if not settings.REQUIRE_CLIENT_ID:
        return x_client_id or "dev-client"
    if not x_client_id or x_client_id not in settings.CLIENT_IDS:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Client-Id")
    return x_client_id
