"""
SecureVista v2.3 — New Analysis Endpoints
==========================================
Additive module: new /api/v1/analyse/* endpoints.
Existing /verify/text and /verify/image are NOT modified.

New endpoints:
  POST /api/v1/analyse/sms          — SMS / WhatsApp smishing detection + NIM autopilot
  POST /api/v1/analyse/url          — URL phishing scan + NIM autopilot
  POST /api/v1/analyse/audio        — Audio deepfake + vishing + NIM autopilot
  POST /api/v1/analyse/upi-check    — UPI transaction risk scoring + NIM autopilot
  GET  /api/v1/analyse/status       — Health check for all v2.3 models
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator

router = APIRouter()
logger = logging.getLogger("securevista.analyse")

ALLOWED_AUDIO_TYPES = {
    "audio/wav", "audio/wave", "audio/mpeg", "audio/mp3",
    "audio/ogg", "audio/flac", "audio/webm", "audio/x-wav",
    "application/octet-stream",  # some browsers send this for audio
}
MAX_AUDIO_SIZE = 25 * 1024 * 1024  # 25 MB


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class SMSAnalyseRequest(BaseModel):
    text: str = Field(min_length=3, max_length=5000, description="SMS / WhatsApp / email text")
    platform: str = Field(default="sms", description="sms | whatsapp | email | transcript")
    sender: Optional[str] = Field(default=None, description="Sender ID or number")
    context: Optional[dict] = None


class URLAnalyseRequest(BaseModel):
    url: str = Field(min_length=4, max_length=2048, description="URL to scan")
    context: Optional[str] = Field(default=None, description="Optional surrounding text / message context")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v):
        if not (v.startswith("http://") or v.startswith("https://") or "." in v):
            raise ValueError("Provide a valid URL (http/https or bare domain)")
        return v.strip()


class UPICheckRequest(BaseModel):
    amount: float = Field(gt=0, description="Transaction amount in INR")
    recipient_vpa: str = Field(min_length=3, max_length=100, description="Recipient UPI VPA")
    txn_type: str = Field(default="send", description="send | collect | qr_pay")
    hour_of_day: int = Field(default=12, ge=0, le=23)
    day_of_week: int = Field(default=0, ge=0, le=6, description="0=Mon … 6=Sun")
    is_new_recipient: bool = Field(default=False)
    num_txns_last_1h: int = Field(default=0, ge=0)
    num_txns_last_24h: int = Field(default=0, ge=0)
    amount_mean: float = Field(default=1000.0, gt=0, description="User historical mean transaction amount")
    amount_std: float = Field(default=500.0, ge=0)
    device_age_days: int = Field(default=365, ge=0)
    is_new_device: bool = Field(default=False)
    sim_change_recent: bool = Field(default=False)
    location_anomaly: bool = Field(default=False)
    recipient_vpa_age_days: int = Field(default=-1, description="-1 if unknown")
    note: str = Field(default="", max_length=200, description="UPI note / payment description")
    behavioural_anomaly_score: float = Field(default=0.0, ge=0.0, le=1.0,
                                              description="Keystroke/biometric anomaly score (0–1)")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _request_id() -> str:
    return str(uuid.uuid4())[:8]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _run_autopilot(channel: str, fraud_type: str, risk_score: float,
                   signals: dict, context: Optional[dict] = None) -> Optional[dict]:
    """Safely invoke LLM scorer; never raises."""
    try:
        from pipeline.llm_scorer import score_with_autopilot
        return score_with_autopilot(
            channel=channel,
            fraud_type=fraud_type,
            risk_score=risk_score,
            signals=signals,
            context=context,
        )
    except Exception as exc:
        logger.error("Autopilot invoke failed: %s", exc)
        return None


# ── POST /analyse/sms ─────────────────────────────────────────────────────────

@router.post("/analyse/sms")
def analyse_sms(payload: SMSAnalyseRequest):
    """
    Stage 1: UnifiedPhishTextBERT (cybersectony/phishing-email-detection-distilbert_v2.4.1)
    Stage 2: If risk ≥ threshold → NIM Autopilot via Llama-3.1 + RAG advisories
    """
    req_id = _request_id()
    text   = payload.text.strip()
    logger.info("[%s] SMS analyse | platform=%s | len=%d", req_id, payload.platform, len(text))

    # ── Stage 1: HF Text Model ──────────────────────────────────────────────
    try:
        from models.text_model import predict_text
        model_result = predict_text(text)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Text model unavailable: {exc}") from exc

    raw_score  = float(model_result.get("score", 0.0))
    risk_score = round(raw_score * 100, 2)
    signals    = model_result.get("signals", {})
    status     = model_result.get("status", "Unknown")
    label      = model_result.get("label", "")

    # Map status to fraud_type
    fraud_type_map = {"Imposter": "smishing", "Uncertain": "suspicious_sms", "Authentic": "safe"}
    fraud_type = fraud_type_map.get(status, "smishing")

    # ── Stage 2: NIM Autopilot ──────────────────────────────────────────────
    autopilot_plan = None
    if status in ("Imposter", "Uncertain") or risk_score >= 45:
        autopilot_plan = _run_autopilot(
            channel="sms",
            fraud_type=fraud_type,
            risk_score=risk_score,
            signals=signals,
            context={"text_snippet": text[:200], "sender": payload.sender, "platform": payload.platform},
        )

    return {
        "request_id":     req_id,
        "timestamp":      _utc_now(),
        "channel":        payload.platform,
        "status":         status,
        "risk_score":     risk_score,
        "label":          label,
        "fraud_type":     fraud_type,
        "signals":        signals,
        "model_version":  model_result.get("model_version"),
        "llm_reasoning":  autopilot_plan.get("plain_explanation") if autopilot_plan else None,
        "autopilot_plan": autopilot_plan,
    }


# ── POST /analyse/url ─────────────────────────────────────────────────────────

@router.post("/analyse/url")
def analyse_url(payload: URLAnalyseRequest):
    """
    Stage 1: Rule heuristics + ONNX CNN (pirocheto) + BERT fusion
    Stage 2: If risk ≥ threshold → NIM Autopilot
    """
    req_id = _request_id()
    url    = payload.url
    logger.info("[%s] URL analyse | url=%.60s", req_id, url)

    try:
        from models.url_onnx_model import analyse_url as _analyse_url
        url_result = _analyse_url(url)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"URL model error: {exc}") from exc

    risk_score = url_result["risk_score"]
    fraud_type = url_result["fraud_type"]
    signals    = url_result["signals"]

    status = "Phishing" if risk_score >= 60 else ("Suspicious" if risk_score >= 35 else "Safe")

    # ── NIM Autopilot ───────────────────────────────────────────────────────
    autopilot_plan = None
    if risk_score >= 35:
        autopilot_plan = _run_autopilot(
            channel="url",
            fraud_type=fraud_type,
            risk_score=risk_score,
            signals=signals,
            context={"url": url, "context_text": payload.context},
        )

    return {
        "request_id":     req_id,
        "timestamp":      _utc_now(),
        "url":            url,
        "status":         status,
        "risk_score":     risk_score,
        "fraud_type":     fraud_type,
        "signals":        signals,
        "model_used":     url_result.get("model_used"),
        "llm_reasoning":  autopilot_plan.get("plain_explanation") if autopilot_plan else None,
        "autopilot_plan": autopilot_plan,
    }


# ── POST /analyse/audio ───────────────────────────────────────────────────────

@router.post("/analyse/audio")
async def analyse_audio(file: UploadFile = File(...)):
    """
    Stage 1: WavLM deepfake detection (DavidCombei/wavLM-base-Deepfake_V2)
    Stage 2: Whisper ASR → transcript → DistilBERT vishing intent
    Stage 3: Fused risk = max(deepfake_prob, intent_prob) × 100
    Stage 4: If risk ≥ threshold → NIM Autopilot
    """
    req_id = _request_id()
    logger.info("[%s] Audio analyse | type=%s", req_id, file.content_type)

    if file.content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(status_code=415, detail=f"Unsupported audio type: {file.content_type}")

    audio_bytes = await file.read()
    if len(audio_bytes) > MAX_AUDIO_SIZE:
        raise HTTPException(status_code=413, detail="Audio file too large (max 25MB)")
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file")

    try:
        from pipeline.audio_model import analyse_audio as _analyse_audio
        audio_result = _analyse_audio(audio_bytes, filename=file.filename or "audio.wav")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Audio model error: {exc}") from exc

    risk_score = audio_result["risk_score"]
    fraud_type = audio_result["fraud_type"]
    signals    = audio_result["signals"]
    transcript = audio_result.get("transcript")

    status = "Deepfake/Vishing" if risk_score >= 55 else ("Suspicious" if risk_score >= 30 else "Authentic")

    autopilot_plan = None
    if risk_score >= 30:
        autopilot_plan = _run_autopilot(
            channel="audio",
            fraud_type=fraud_type,
            risk_score=risk_score,
            signals=signals,
            context={"transcript_snippet": (transcript or "")[:200]},
        )

    return {
        "request_id":      req_id,
        "timestamp":       _utc_now(),
        "status":          status,
        "risk_score":      risk_score,
        "fraud_type":      fraud_type,
        "deepfake_prob":   audio_result["deepfake_prob"],
        "intent_prob":     audio_result["intent_prob"],
        "transcript":      transcript,
        "signals":         signals,
        "model_used":      audio_result.get("model_used"),
        "llm_reasoning":   autopilot_plan.get("plain_explanation") if autopilot_plan else None,
        "autopilot_plan":  autopilot_plan,
    }


# ── POST /analyse/upi-check ───────────────────────────────────────────────────

@router.post("/analyse/upi-check")
def analyse_upi(payload: UPICheckRequest):
    """
    Stage 1: 18-feature ML ensemble (XGBoost + RF + LR) → p_ensemble
    Stage 2: Heuristic rule score → p_rule
    Stage 3: Behavioural biometrics → p_behav
    Stage 4: Fused UPI_risk = 100 × max(p_rule, 0.5×p_ensemble + 0.3×p_gnn + 0.2×p_behav)
    Stage 5: If risk ≥ threshold → NIM Autopilot
    """
    req_id = _request_id()
    logger.info("[%s] UPI check | amount=%.0f | type=%s | vpa=%.20s",
                req_id, payload.amount, payload.txn_type, payload.recipient_vpa)

    # ── Build feature vector ────────────────────────────────────────────────
    try:
        from pipeline.upi_ml import build_feature_vector, predict_upi_fraud
        features = build_feature_vector(
            amount=payload.amount,
            hour=payload.hour_of_day,
            dow=payload.day_of_week,
            txn_type=payload.txn_type,
            recipient_vpa_age=payload.recipient_vpa_age_days,
            is_new_recipient=payload.is_new_recipient,
            num_txns_1h=payload.num_txns_last_1h,
            num_txns_24h=payload.num_txns_last_24h,
            amount_mean=payload.amount_mean,
            amount_std=payload.amount_std,
            device_age=payload.device_age_days,
            is_new_device=payload.is_new_device,
            sim_change_recent=payload.sim_change_recent,
            location_anomaly=payload.location_anomaly,
            note=payload.note,
        )
        p_ensemble = predict_upi_fraud(features)
    except Exception as exc:
        logger.error("UPI ML ensemble failed: %s", exc)
        p_ensemble = 0.0

    # ── Behavioural anomaly ─────────────────────────────────────────────────
    p_behav = float(payload.behavioural_anomaly_score)

    # ── GNN probability (placeholder; set to 0 until DGL model trained) ────
    p_gnn = 0.0

    # ── Fusion ──────────────────────────────────────────────────────────────
    # UPI_risk = 100 × max(p_rule, 0.5×p_ensemble + 0.3×p_gnn + 0.2×p_behav)
    # p_rule is already embedded in p_ensemble via heuristic fallback
    fused = 0.5 * p_ensemble + 0.3 * p_gnn + 0.2 * p_behav
    risk_score = round(max(p_ensemble, fused) * 100, 2)

    # ── Determine fraud type ─────────────────────────────────────────────────
    if payload.txn_type == "collect":
        fraud_type = "upi_collect"
    elif payload.txn_type == "qr_pay":
        fraud_type = "qr_fraud"
    else:
        fraud_type = "upi_send"

    status = "High Risk" if risk_score >= 65 else ("Medium Risk" if risk_score >= 35 else "Low Risk")

    signals = {
        "p_ensemble":    round(p_ensemble, 4),
        "p_gnn":         round(p_gnn, 4),
        "p_behav":       round(p_behav, 4),
        "fused":         round(fused, 4),
        "amount":        payload.amount,
        "txn_type":      payload.txn_type,
        "is_new_recipient": payload.is_new_recipient,
        "is_collect":    payload.txn_type == "collect",
    }

    # ── NIM Autopilot ───────────────────────────────────────────────────────
    autopilot_plan = None
    if risk_score >= 35:
        autopilot_plan = _run_autopilot(
            channel="upi",
            fraud_type=fraud_type,
            risk_score=risk_score,
            signals=signals,
            context={
                "amount_inr": payload.amount,
                "recipient_vpa": payload.recipient_vpa[:20] + "***",
                "txn_type": payload.txn_type,
                "note": payload.note[:80],
            },
        )

    return {
        "request_id":     req_id,
        "timestamp":      _utc_now(),
        "status":         status,
        "risk_score":     risk_score,
        "fraud_type":     fraud_type,
        "signals":        signals,
        "recommendation": "BLOCK" if risk_score >= 65 else ("WARN" if risk_score >= 35 else "ALLOW"),
        "llm_reasoning":  autopilot_plan.get("plain_explanation") if autopilot_plan else None,
        "autopilot_plan": autopilot_plan,
    }


# ── GET /analyse/status ───────────────────────────────────────────────────────

@router.get("/analyse/status")
def analyse_status():
    """Health check for all SecureVista v2.3 models and subsystems."""
    results: dict[str, Any] = {"version": "v2.3-FT-NIM", "timestamp": _utc_now()}

    # Text model
    try:
        from models.text_model import text_model_status
        results["text_model"] = text_model_status()
    except Exception as exc:
        results["text_model"] = {"available": False, "error": str(exc)}

    # URL ONNX model
    try:
        from models.url_onnx_model import url_model_status
        results["url_onnx_model"] = url_model_status()
    except Exception as exc:
        results["url_onnx_model"] = {"available": False, "error": str(exc)}

    # Audio model
    try:
        from pipeline.audio_model import audio_model_status
        results["audio_model"] = audio_model_status()
    except Exception as exc:
        results["audio_model"] = {"available": False, "error": str(exc)}

    # UPI ML ensemble
    try:
        from pipeline.upi_ml import upi_ml_status
        results["upi_ml"] = upi_ml_status()
    except Exception as exc:
        results["upi_ml"] = {"available": False, "error": str(exc)}

    # RAG store
    try:
        from pipeline.rag_store import rag_store_status
        results["rag_store"] = rag_store_status()
    except Exception as exc:
        results["rag_store"] = {"available": False, "error": str(exc)}

    # NIM client
    nim_key_status = {
        "llm_key_set":    bool(
            __import__("os").getenv("NVIDIA_API_KEY_LLM") or
            __import__("os").getenv("NVIDIA_API_KEY")
        ),
        "embed_key_set":  bool(__import__("os").getenv("NVIDIA_API_KEY_EMBED")),
        "safety_key_set": bool(__import__("os").getenv("NVIDIA_API_KEY_SAFETY")),
    }
    results["nim_client"] = nim_key_status

    return results
