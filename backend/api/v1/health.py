import time

from fastapi import APIRouter

from db.database import get_conn
from models.model_cache import model_status


router = APIRouter()
START_TIME = time.time()


@router.get("/healthz")
def healthz():
    db_ok = True
    db_error = None
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception as exc:
        db_ok = False
        db_error = str(exc)

    models = model_status()
    return {
        "status": "ok" if db_ok else "degraded",
        "db": "ok" if db_ok else "error",
        "db_error": db_error,
        "models": models,
        "uptime": round(time.time() - START_TIME, 2),
        "version": "2.0.0",
    }
