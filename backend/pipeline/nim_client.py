"""
SecureVista v2.3 — NVIDIA NIM Client
=====================================
Additive module: provides LLM reasoning, embeddings (RAG), and content-safety
via NVIDIA NIM endpoints. Three separate API keys are supported (one per role)
or a single key can be reused for all three.

Models used (configurable via env):
  LLM      : meta/llama-3.1-8b-instruct  (or llama-4-scout-17b-16e-instruct)
  Embeddings: nvidia/nv-embedqa-e5-v5
  Safety   : nvidia/nemotron-3-content-safety
"""

from __future__ import annotations

import json
import logging
import os
from typing import Optional

logger = logging.getLogger("securevista.nim")

# ── Model identifiers ──────────────────────────────────────────────────────────
LLM_MODEL    = os.getenv("NIM_LLM_MODEL",   "meta/llama-3.1-8b-instruct")
EMBED_MODEL  = os.getenv("NIM_EMBED_MODEL",  "nvidia/nv-embedqa-e5-v5")
SAFETY_MODEL = os.getenv("NIM_SAFETY_MODEL", "nvidia/nemotron-3-content-safety")
NIM_BASE_URL = os.getenv("NIM_BASE_URL",     "https://integrate.api.nvidia.com/v1")

# ── API Keys (three roles, can be same key) ────────────────────────────────────
_KEY_LLM    = os.getenv("NVIDIA_API_KEY_LLM",    os.getenv("NVIDIA_API_KEY", ""))
_KEY_EMBED  = os.getenv("NVIDIA_API_KEY_EMBED",  os.getenv("NVIDIA_API_KEY", ""))
_KEY_SAFETY = os.getenv("NVIDIA_API_KEY_SAFETY", os.getenv("NVIDIA_API_KEY", ""))

# ── Autopilot JSON schema (system prompt) ─────────────────────────────────────
AUTOPILOT_SYSTEM = """\
You are SecureVista's Fraud Autopilot, an expert cyber-fraud advisor for India.
Given a fraud event and relevant regulatory advisories, respond ONLY with a JSON object.

Required JSON schema:
{
  "plain_explanation": "<one-paragraph explanation in simple English of what the fraud is>",
  "immediate_steps":   ["<step 1>", "<step 2>", "..."],
  "dont_do":           ["<what NOT to do 1>", "..."],
  "complaint_draft":   "<short complaint text for cybercrime.gov.in / 1930>",
  "official_links":    ["https://cybercrime.gov.in", "https://npci.org.in/..."],
  "estimated_risk_inr": 0,
  "urgency":           "IMMEDIATE" | "WITHIN_1_HOUR" | "WITHIN_24_HOURS"
}

Rules:
- Return ONLY the JSON, no markdown, no preamble.
- Keep immediate_steps ≤ 5 items, dont_do ≤ 4 items.
- estimated_risk_inr should reflect potential loss in INR (integer).
- urgency = IMMEDIATE if active fraud, WITHIN_1_HOUR if credentials may be compromised,
  WITHIN_24_HOURS for awareness/low risk.
"""

_SAFE_FALLBACK = {
    "plain_explanation": "This content has been flagged as potentially harmful. Please contact your bank or call 1930 immediately if you believe you are a fraud victim.",
    "immediate_steps": ["Call 1930 (National Cyber Crime Helpline)", "Block your UPI / bank account if needed", "File a complaint at cybercrime.gov.in"],
    "dont_do": ["Do not share OTP or passwords", "Do not click unknown links"],
    "complaint_draft": "I believe I have been targeted by a cyber fraud. Please investigate.",
    "official_links": ["https://cybercrime.gov.in", "https://npci.org.in"],
    "estimated_risk_inr": 0,
    "urgency": "WITHIN_1_HOUR",
}


def _get_client(api_key: str):
    """Lazy-construct an OpenAI-compatible client for NIM."""
    try:
        from openai import OpenAI
        return OpenAI(api_key=api_key, base_url=NIM_BASE_URL)
    except ImportError as exc:
        raise RuntimeError("openai package not installed. Run: pip install openai") from exc


# ── Public API ─────────────────────────────────────────────────────────────────

def embed_text(text: str) -> list[float]:
    """
    Embed a text string using the NVIDIA NIM embedding model.
    Returns a float vector suitable for ChromaDB / pgvector insertion.
    """
    if not _KEY_EMBED:
        logger.warning("NVIDIA_API_KEY_EMBED not set; returning zero vector.")
        return [0.0] * 1024

    client = _get_client(_KEY_EMBED)
    try:
        resp = client.embeddings.create(model=EMBED_MODEL, input=[text], encoding_format="float")
        return resp.data[0].embedding
    except Exception as exc:
        logger.error("NIM embed_text failed: %s", exc)
        return [0.0] * 1024


def call_autopilot_llm(event: dict, advisory_snippets: list[str]) -> dict:
    """
    Call the NIM LLM to generate a structured Autopilot action plan.

    Args:
        event: dict with keys like fraud_type, signals, scores, channel, amount.
        advisory_snippets: list of RAG-retrieved text snippets from NPCI/RBI/CERT-In.

    Returns:
        Parsed JSON dict conforming to AUTOPILOT_SYSTEM schema.
    """
    if not _KEY_LLM:
        logger.warning("NVIDIA_API_KEY_LLM not set; returning fallback autopilot plan.")
        return _SAFE_FALLBACK

    client = _get_client(_KEY_LLM)
    user_payload = json.dumps({
        "fraud_event": event,
        "regulatory_advisories": advisory_snippets[:5],  # cap at 5
    }, ensure_ascii=False)

    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": AUTOPILOT_SYSTEM},
                {"role": "user",   "content": user_payload},
            ],
            temperature=0.1,
            top_p=0.7,
            max_tokens=900,
            stream=False,
        )
        raw = resp.choices[0].message.content.strip()
        # Strip markdown fences if model wraps output
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("NIM returned non-JSON: %s", exc)
        return _SAFE_FALLBACK
    except Exception as exc:
        logger.error("call_autopilot_llm failed: %s", exc)
        return _SAFE_FALLBACK


def safety_check(text: str) -> dict:
    """
    Run text through nvidia/nemotron-3-content-safety.
    Returns {"safe": bool, "raw": str}.
    If the API is unavailable, defaults to safe=True (fail-open).
    """
    if not _KEY_SAFETY:
        return {"safe": True, "raw": "safety_check skipped: no key"}

    client = _get_client(_KEY_SAFETY)
    try:
        resp = client.chat.completions.create(
            model=SAFETY_MODEL,
            messages=[{"role": "user", "content": text}],
            temperature=0.0,
            max_tokens=200,
        )
        content = resp.choices[0].message.content or ""
        safe = "unsafe" not in content.lower()
        return {"safe": safe, "raw": content}
    except Exception as exc:
        logger.error("safety_check failed: %s", exc)
        return {"safe": True, "raw": f"error: {exc}"}


def autopilot_with_safety(event: dict, advisory_snippets: list[str]) -> dict:
    """
    Convenience: call autopilot LLM, then run safety check on the explanation.
    Falls back to _SAFE_FALLBACK if safety flagged.
    """
    plan = call_autopilot_llm(event, advisory_snippets)
    explanation = plan.get("plain_explanation", "")
    safety = safety_check(explanation)
    if not safety.get("safe", True):
        logger.warning("Autopilot output failed safety check; using safe fallback.")
        return _SAFE_FALLBACK
    plan["_safety_checked"] = True
    return plan
