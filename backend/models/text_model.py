import logging
from typing import Optional

from config import settings


logger = logging.getLogger("trustengine.text")

_tokenizer = None
_text_model = None
_model_id: Optional[str] = None
_load_error: Optional[str] = None

LABEL_MAP = ["legitimate_email", "phishing_url", "legitimate_url", "phishing_url_alt"]

HARD_SIGNALS = {
    "send your otp": "OTP request",
    "otp is": "OTP sharing attempt",
    "share your password": "Password phishing",
    "your aadhar": "Aadhaar phishing",
    "your aadhaar": "Aadhaar phishing",
    "bank account number": "Bank account phishing",
    "click here to verify": "Phishing link instruction",
    "your account will be blocked": "Urgency manipulation",
    "won a prize": "Prize scam",
    "free recharge": "Fake offer scam",
    "kyc update": "KYC phishing",
    "wire transfer": "Wire fraud",
    "immediate action": "Urgency signal",
    "verify now": "Fake verification",
    "dear customer": "Generic phishing opener",
}


class ModelUnavailable(RuntimeError):
    pass


def _selected_model_id() -> str:
    return settings.FINETUNED_TEXT_MODEL or settings.TEXT_MODEL_ID


def get_text_model():
    global _tokenizer, _text_model, _model_id, _load_error
    if _tokenizer is not None and _text_model is not None:
        return _tokenizer, _text_model

    model_id = _selected_model_id()
    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        logger.info("Loading text model: %s", model_id)
        _tokenizer = AutoTokenizer.from_pretrained(model_id)
        _text_model = AutoModelForSequenceClassification.from_pretrained(model_id, torch_dtype=torch.float32)
        _text_model = _text_model.to("cpu")
        _text_model.eval()
        
        try:
            import torch.quantization
            _text_model = torch.quantization.quantize_dynamic(
                _text_model, {torch.nn.Linear}, dtype=torch.qint8
            )
            logger.info("Text model dynamically quantized for CPU inference speedup.")
        except Exception as q_exc:
            logger.warning("Dynamic quantization failed: %s", q_exc)
            
        _model_id = model_id
        _load_error = None
        logger.info("Text model ready.")
        return _tokenizer, _text_model
    except Exception as exc:
        _tokenizer = None
        _text_model = None
        _model_id = model_id
        _load_error = str(exc)
        raise ModelUnavailable(_load_error) from exc


def text_model_status() -> dict:
    return {
        "available": _tokenizer is not None and _text_model is not None,
        "name": _model_id or _selected_model_id(),
        "error": _load_error,
    }


def _labels_for_model(model, size: int) -> list[str]:
    configured = getattr(model.config, "id2label", {}) or {}
    if configured and len(configured) >= size:
        return [configured[i] for i in range(size)]
    return LABEL_MAP[:size]


def predict_text(text: str) -> dict:
    import torch

    tokenizer, model = get_text_model()

    text_lower = text.lower()
    triggered_rules = [reason for signal, reason in HARD_SIGNALS.items() if signal in text_lower]

    inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=512, padding=True)
    inputs = {k: v.to("cpu") for k, v in inputs.items()}
    
    with torch.no_grad():
        logits = model(**inputs).logits

    probs = torch.softmax(logits.float(), dim=1).squeeze().cpu().detach().numpy()
    if probs.ndim == 0:
        probs = [float(probs)]
    else:
        probs = probs.tolist()

    labels = _labels_for_model(model, len(probs))
    label_probs = {labels[i]: round(float(probs[i]), 4) for i in range(len(labels))}

    phishing_score = 0.0
    email_legit = label_probs.get("legitimate_email", 0.0)
    for label, prob in label_probs.items():
        low = label.lower()
        if "phishing" in low or "malicious" in low or "spam" in low:
            phishing_score += prob
    combined_risk = min(1.0, phishing_score + max(0.0, 0.5 - email_legit))

    if triggered_rules:
        status = "Imposter"
        label = f"{triggered_rules[0]} - rule triggered"
    elif phishing_score > 0.65 or combined_risk > 0.70:
        status = "Imposter"
        label = "High-risk phishing pattern detected"
    elif phishing_score > 0.30 or combined_risk > 0.40:
        status = "Uncertain"
        label = "Suspicious content; manual review advised"
    else:
        status = "Authentic"
        label = "No phishing signals detected"

    return {
        "status": status,
        "score": round(max(phishing_score, 0.9 if triggered_rules else 0.0), 4),
        "label": label,
        "signals": {
            "rule_triggers": triggered_rules,
            "phishing_score": round(phishing_score, 4),
            "combined_risk": round(combined_risk, 4),
            "label_breakdown": label_probs,
        },
        "model_version": _selected_model_id(),
    }
