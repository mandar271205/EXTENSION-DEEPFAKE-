"""
SecureVista v2.3 — Standalone Autopilot Endpoint
==================================================
Additive module: /api/v1/autopilot/action-plan

Accepts any fraud event JSON and returns a full NIM-powered action plan.
Useful for: frontend "Ask Autopilot" button, re-running NIM on saved events,
and webhook integrations.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router   = APIRouter()
logger   = logging.getLogger("securevista.autopilot")


class AutopilotRequest(BaseModel):
    channel:    str   = Field(description="sms | url | audio | upi | image")
    fraud_type: str   = Field(description="smishing | vishing | upi_collect | phishing_url | audio_deepfake | ...")
    risk_score: float = Field(ge=0.0, le=100.0, description="Risk score 0–100")
    signals:    dict  = Field(default_factory=dict, description="Detection signals dict")
    context:    Optional[dict] = Field(default=None, description="Optional context (text snippet, amount, etc.)")
    force:      bool  = Field(default=False, description="Force NIM call even if risk < threshold")


class RAGIngestRequest(BaseModel):
    text:       str  = Field(min_length=10, max_length=4000, description="Advisory text to ingest")
    source:     str  = Field(description="NPCI | RBI | CERT-In | MHA | Other")
    fraud_type: str  = Field(description="upi | smishing | vishing | phishing_url | audio_deepfake | general")
    year:       str  = Field(default="2024")
    doc_id:     Optional[str] = Field(default=None)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── POST /autopilot/action-plan ───────────────────────────────────────────────

@router.post("/autopilot/action-plan")
def autopilot_action_plan(payload: AutopilotRequest):
    """
    Full NIM Autopilot: RAG advisory retrieval + Llama-3.1 reasoning + safety check.

    Returns structured action plan:
      plain_explanation, immediate_steps, dont_do,
      complaint_draft, official_links, estimated_risk_inr, urgency
    """
    req_id = str(uuid.uuid4())[:8]
    logger.info(
        "[%s] Autopilot | channel=%s | fraud=%s | risk=%.1f | force=%s",
        req_id, payload.channel, payload.fraud_type, payload.risk_score, payload.force
    )

    try:
        from pipeline.llm_scorer import score_with_autopilot, _THRESHOLDS
        threshold = _THRESHOLDS.get(payload.channel, 55.0)

        if not payload.force and payload.risk_score < threshold:
            return {
                "request_id": req_id,
                "timestamp":  _utc_now(),
                "skipped":    True,
                "reason":     f"risk_score {payload.risk_score:.1f} < threshold {threshold:.1f}. Use force=true to override.",
                "autopilot_plan": None,
            }

        plan = score_with_autopilot(
            channel=payload.channel,
            fraud_type=payload.fraud_type,
            risk_score=payload.risk_score,
            signals=payload.signals,
            context=payload.context,
            threshold_override=0.0 if payload.force else None,
        )

        return {
            "request_id":    req_id,
            "timestamp":     _utc_now(),
            "skipped":       False,
            "channel":       payload.channel,
            "fraud_type":    payload.fraud_type,
            "risk_score":    payload.risk_score,
            "autopilot_plan": plan,
        }

    except Exception as exc:
        logger.error("[%s] Autopilot failed: %s", req_id, exc)
        raise HTTPException(status_code=503, detail=f"NIM Autopilot error: {exc}") from exc


# ── POST /autopilot/ingest-advisory ──────────────────────────────────────────

@router.post("/autopilot/ingest-advisory")
def ingest_advisory(payload: RAGIngestRequest):
    """
    Ingest a new advisory document into the RAG ChromaDB store.
    Protected endpoint — add your own auth middleware in production.
    """
    try:
        from pipeline.rag_store import ingest_document
        doc_id = ingest_document(
            text=payload.text,
            metadata={
                "source":     payload.source,
                "fraud_type": payload.fraud_type,
                "year":       payload.year,
            },
            doc_id=payload.doc_id,
        )
        return {
            "status": "ingested",
            "doc_id": doc_id,
            "source": payload.source,
            "fraud_type": payload.fraud_type,
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"RAG ingest error: {exc}") from exc


# ── GET /autopilot/rag-status ─────────────────────────────────────────────────

@router.get("/autopilot/rag-status")
def rag_status():
    """Return ChromaDB RAG store health and document count."""
    try:
        from pipeline.rag_store import rag_store_status
        return rag_store_status()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
