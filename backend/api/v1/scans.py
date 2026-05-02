import json

from fastapi import APIRouter, Depends, Query

from db.database import get_conn
from middleware.auth import require_client_id


router = APIRouter()


@router.get("/scans")
def list_scans(limit: int = Query(default=10, ge=1, le=100), _: str = Depends(require_client_id)):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM scan_logs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["signals"] = json.loads(item.pop("signals_json") or "{}")
        result.append(item)
    return result
