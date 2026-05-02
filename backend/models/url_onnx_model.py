"""
SecureVista v2.3 — URL ONNX Model
===================================
Additive module: ONNX-runtime based phishing URL detector.
Primary model: pirocheto/phishing-url-detection (ONNX, 98.6% AUC)

The model uses a character/token-level CNN over URL string.
HuggingFace model card: https://huggingface.co/pirocheto/phishing-url-detection

Falls back to UnifiedPhishTextBERT (text_model.py) if ONNX unavailable.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

logger = logging.getLogger("securevista.url_onnx")

ONNX_MODEL_ID = os.getenv("URL_ONNX_MODEL_ID", "pirocheto/phishing-url-detection")

_ort_session  = None
_tokenizer    = None
_onnx_loaded  = False
_onnx_error   = None


# ── ONNX Loader ───────────────────────────────────────────────────────────────

def _load_onnx():
    global _ort_session, _tokenizer, _onnx_loaded, _onnx_error
    if _onnx_loaded:
        return _ort_session, _tokenizer

    _onnx_loaded = True
    try:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        logger.info("Downloading ONNX URL model: %s", ONNX_MODEL_ID)

        # Download model.onnx and tokenizer.json from HuggingFace Hub
        model_path     = hf_hub_download(repo_id=ONNX_MODEL_ID, filename="model.onnx")
        tokenizer_path = hf_hub_download(repo_id=ONNX_MODEL_ID, filename="tokenizer.json")

        _ort_session = ort.InferenceSession(
            model_path,
            providers=["CPUExecutionProvider"],
        )
        _tokenizer = Tokenizer.from_file(tokenizer_path)
        logger.info("ONNX URL model ready.")

    except ImportError as exc:
        _onnx_error = f"Missing dep: {exc}. Install: pip install onnxruntime tokenizers huggingface-hub"
        logger.warning("ONNX URL model unavailable: %s", _onnx_error)
    except Exception as exc:
        _onnx_error = str(exc)
        logger.warning("ONNX URL model load failed: %s", exc)

    return _ort_session, _tokenizer


# ── URL Feature Scoring ────────────────────────────────────────────────────────

def _score_url_heuristic(url: str) -> float:
    """
    Rule-based URL heuristic score (0–1).
    Covers: IP-based URLs, long domains, suspicious TLDs, shorteners,
    impersonation patterns, HTTP-only, suspicious keywords.
    """
    import re

    score = 0.0
    url_lower = url.lower()

    # IP-based URL
    if re.match(r"https?://\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}", url):
        score += 0.35

    # URL shorteners
    shorteners = ["bit.ly", "tinyurl", "t.co", "ow.ly", "goo.gl", "rb.gy", "short.io", "is.gd"]
    if any(s in url_lower for s in shorteners):
        score += 0.25

    # No HTTPS
    if url_lower.startswith("http://"):
        score += 0.15

    # Long URL (>75 chars)
    if len(url) > 75:
        score += 0.1

    # Too many dots / hyphens
    domain_part = url.split("/")[2] if "//" in url else url
    if domain_part.count(".") > 4:
        score += 0.1
    if domain_part.count("-") > 3:
        score += 0.1

    # Suspicious TLDs
    suspicious_tlds = [".xyz", ".top", ".club", ".online", ".site", ".tk", ".ml", ".ga", ".cf"]
    if any(url_lower.endswith(tld) or f"{tld}/" in url_lower for tld in suspicious_tlds):
        score += 0.2

    # Indian brand impersonation
    impersonation = ["sbi-", "hdfc-", "paytm-", "npci-", "rbi-", "aadhaar-", "jio-secure"]
    if any(imp in url_lower for imp in impersonation):
        score += 0.35

    # Login / verify keywords in URL
    phish_keywords = ["login", "verify", "update-kyc", "secure-account", "otp", "winning", "prize"]
    if any(kw in url_lower for kw in phish_keywords):
        score += 0.2

    return float(min(score, 1.0))


def _score_url_onnx(url: str) -> float:
    """Run ONNX URL model, return phishing probability (0–1)."""
    session, tokenizer = _load_onnx()
    if session is None or tokenizer is None:
        return -1.0  # signal: unavailable

    try:
        import numpy as np

        encoding = tokenizer.encode(url)
        input_ids = np.array([encoding.ids], dtype=np.int64)
        attention_mask = np.array([[1] * len(encoding.ids)], dtype=np.int64)

        # Get input names from model
        input_names = {inp.name for inp in session.get_inputs()}
        feed = {}
        if "input_ids" in input_names:
            feed["input_ids"] = input_ids
        if "attention_mask" in input_names:
            feed["attention_mask"] = attention_mask

        outputs = session.run(None, feed)
        logits = outputs[0][0]  # shape (num_classes,)

        # softmax
        exp_logits = [2.718281828 ** x for x in logits]
        total = sum(exp_logits)
        probs = [e / total for e in exp_logits]

        # Assume label 1 = phishing (common convention)
        return float(probs[1]) if len(probs) > 1 else float(probs[0])
    except Exception as exc:
        logger.error("ONNX inference failed: %s", exc)
        return -1.0


def _score_url_bert(url: str) -> float:
    """Use UnifiedPhishTextBERT (existing text_model) on the raw URL string."""
    try:
        from models.text_model import predict_text
        result = predict_text(url)
        return float(result.get("score", 0.0))
    except Exception as exc:
        logger.error("BERT URL score failed: %s", exc)
        return 0.0


# ── Public API ─────────────────────────────────────────────────────────────────

def analyse_url(url: str) -> dict:
    """
    Three-stage URL analysis with fusion:
      rule   (0.40 weight) — heuristic / rule engine
      onnx   (0.35 weight) — pirocheto CNN ONNX model
      bert   (0.25 weight) — DistilBERT text model

    Returns:
        {
          "risk_score": float (0-100),
          "fraud_type": str,
          "signals": dict,
          "model_used": str,
        }
    """
    rule_score = _score_url_heuristic(url)
    onnx_score = _score_url_onnx(url)
    bert_score = _score_url_bert(url)

    if onnx_score < 0:
        # ONNX unavailable — use 50/50 rule+bert
        combined = 0.6 * rule_score + 0.4 * bert_score
        model_used = "rule+bert"
    else:
        combined = 0.40 * rule_score + 0.35 * onnx_score + 0.25 * bert_score
        model_used = "rule+onnx+bert"

    final_risk = max(rule_score, combined) * 100

    fraud_type = "phishing_url" if final_risk >= 50 else "safe_url"

    return {
        "risk_score": round(final_risk, 2),
        "fraud_type": fraud_type,
        "signals": {
            "rule_score":  round(rule_score,  4),
            "onnx_score":  round(max(onnx_score, 0.0), 4),
            "bert_score":  round(bert_score,  4),
            "combined":    round(combined,    4),
            "onnx_available": onnx_score >= 0,
        },
        "model_used": model_used,
    }


def url_model_status() -> dict:
    """Health check."""
    _, _ = _load_onnx()
    return {
        "onnx_available": _ort_session is not None,
        "onnx_model":     ONNX_MODEL_ID,
        "onnx_error":     _onnx_error,
    }
