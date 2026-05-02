"""
SecureVista v2.3 — LLM Scorer (Orchestrator)
=============================================
Additive module: orchestrates the full pipeline for any fraud surface:
  1. Builds an event dict from detection results
  2. Queries RAG for relevant advisories
  3. Calls NIM Autopilot LLM
  4. Runs safety check on output
  5. Returns structured autopilot_plan

Usage:
    from pipeline.llm_scorer import score_with_autopilot

    plan = score_with_autopilot(
        channel="sms",
        fraud_type="smishing",
        risk_score=78.5,
        signals={"rule_triggers": [...], "phishing_score": 0.82},
        context={"text": "Your KYC expired..."},
    )
"""

from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger("securevista.llm_scorer")

# Risk thresholds — can be overridden via config
_THRESHOLDS = {
    "sms":   float("55"),
    "url":   float("60"),
    "audio": float("55"),
    "upi":   float("65"),
    "image": float("70"),
}


def _build_event(
    channel: str,
    fraud_type: str,
    risk_score: float,
    signals: dict,
    context: Optional[dict] = None,
) -> dict:
    """Build a structured fraud event dict for the LLM."""
    return {
        "channel": channel,
        "fraud_type": fraud_type,
        "risk_score": round(risk_score, 2),
        "signals": signals,
        "context_summary": context or {},
        "platform": "India / UPI ecosystem",
        "regulatory_jurisdiction": "IN",
    }


def score_with_autopilot(
    channel: str,
    fraud_type: str,
    risk_score: float,
    signals: dict,
    context: Optional[dict] = None,
    threshold_override: Optional[float] = None,
) -> Optional[dict]:
    """
    Main entry point: given detection results, optionally generate an
    NIM Autopilot action plan if risk is above threshold.

    Args:
        channel: One of "sms", "url", "audio", "upi", "image".
        fraud_type: Specific fraud category (e.g. "smishing", "vishing", "upi_collect").
        risk_score: Final fused risk score (0–100).
        signals: Dict of detection signals / model scores.
        context: Optional dict with raw input context (text snippet, amount, etc.).
        threshold_override: Override default threshold for this channel.

    Returns:
        dict with autopilot_plan if risk >= threshold, else None.
    """
    threshold = threshold_override or _THRESHOLDS.get(channel, 55.0)

    if risk_score < threshold:
        logger.debug(
            "[autopilot] %s | risk=%.1f < threshold=%.1f — skipping LLM.",
            channel, risk_score, threshold
        )
        return None

    logger.info(
        "[autopilot] %s | fraud_type=%s | risk=%.1f — triggering NIM autopilot.",
        channel, fraud_type, risk_score
    )

    try:
        from pipeline.nim_client import autopilot_with_safety
        from pipeline.rag_store import query_advisories

        # Build event and query advisories
        event = _build_event(channel, fraud_type, risk_score, signals, context)
        query_text = f"{fraud_type} fraud {channel} India advisory"
        snippets = query_advisories(query_text, fraud_type=_map_fraud_type(fraud_type))

        plan = autopilot_with_safety(event, snippets)
        return plan

    except Exception as exc:
        logger.error("[autopilot] Pipeline failed for %s: %s", channel, exc)
        return _minimal_fallback(channel, fraud_type, risk_score)


def _map_fraud_type(fraud_type: str) -> Optional[str]:
    """Map detection fraud_type to RAG metadata fraud_type filter."""
    mapping = {
        "smishing": "smishing",
        "phishing_sms": "smishing",
        "vishing": "vishing",
        "audio_deepfake": "audio_deepfake",
        "upi_collect": "upi",
        "upi_send": "upi",
        "qr_fraud": "qr_fraud",
        "phishing_url": "phishing_url",
        "digital_arrest": "digital_arrest",
    }
    return mapping.get(fraud_type)


def _minimal_fallback(channel: str, fraud_type: str, risk_score: float) -> dict:
    """Return a minimal safe fallback if NIM is unreachable."""
    return {
        "plain_explanation": (
            f"A potential {fraud_type.replace('_', ' ')} threat was detected "
            f"on {channel} with risk score {risk_score:.0f}/100."
        ),
        "immediate_steps": [
            "Do NOT share any OTP, PIN, or personal information.",
            "Block the sender / caller if possible.",
            "Call 1930 (Cyber Crime Helpline) to report.",
            "File a complaint at https://cybercrime.gov.in",
        ],
        "dont_do": [
            "Do NOT click any links in suspicious messages.",
            "Do NOT transfer money on someone's request over call/SMS.",
        ],
        "complaint_draft": (
            f"I received a suspicious {channel} message/call that appears to be a "
            f"{fraud_type.replace('_', ' ')} attempt. Risk score: {risk_score:.0f}/100. "
            "Please investigate."
        ),
        "official_links": [
            "https://cybercrime.gov.in",
            "https://npci.org.in",
            "https://www.rbi.org.in",
        ],
        "estimated_risk_inr": 0,
        "urgency": "IMMEDIATE" if risk_score >= 80 else "WITHIN_1_HOUR",
        "_fallback": True,
    }
