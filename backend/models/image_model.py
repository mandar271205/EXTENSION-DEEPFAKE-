import io
import logging
from typing import Optional

from PIL import Image

from config import settings


logger = logging.getLogger("trustengine.image")

_processor = None
_model = None
_model_id: Optional[str] = None
_load_error: Optional[str] = None


class ModelUnavailable(RuntimeError):
    pass


def _selected_model_id() -> str:
    return settings.FINETUNED_IMAGE_MODEL or settings.IMAGE_MODEL_ID


def get_image_model():
    global _processor, _model, _model_id, _load_error
    if _processor is not None and _model is not None:
        return _processor, _model

    model_id = _selected_model_id()
    try:
        import torch
        from transformers import AutoImageProcessor, AutoModelForImageClassification

        logger.info("Loading image model: %s", model_id)
        _processor = AutoImageProcessor.from_pretrained(model_id)
        _model = AutoModelForImageClassification.from_pretrained(model_id, torch_dtype=torch.float32)
        _model = _model.to("cpu")
        _model.eval()
        _model_id = model_id
        _load_error = None
        logger.info("Image model ready.")
        return _processor, _model
    except Exception as exc:
        _processor = None
        _model = None
        _model_id = model_id
        _load_error = str(exc)
        raise ModelUnavailable(_load_error) from exc


def image_model_status() -> dict:
    return {
        "available": _processor is not None and _model is not None,
        "name": _model_id or _selected_model_id(),
        "error": _load_error,
    }


def _normal_label(label: str) -> str:
    return label.strip().lower().replace("-", "_").replace(" ", "_")


def predict_image(image_bytes: bytes) -> dict:
    import torch

    processor, model = get_image_model()

    try:
        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as exc:
        return {
            "status": "Uncertain",
            "score": 0.5,
            "label": "Could not decode image",
            "signals": {"error": str(exc)},
            "model_version": _selected_model_id(),
        }

    inputs = processor(images=image, return_tensors="pt")
    inputs = {k: v.to("cpu") for k, v in inputs.items()}
    
    with torch.no_grad():
        logits = model(**inputs).logits

    probs = torch.softmax(logits.float(), dim=1).squeeze().cpu().detach().numpy()
    if probs.ndim == 0:
        probs = [float(probs)]
    else:
        probs = probs.tolist()

    id2label = getattr(model.config, "id2label", {}) or {}
    label_probs = {}
    for idx, prob in enumerate(probs):
        label = id2label.get(idx, f"class_{idx}")
        label_probs[label] = round(float(prob), 4)

    ai_prob = 0.0
    deepfake_prob = 0.0
    real_prob = 0.0
    for label, prob in label_probs.items():
        normalized = _normal_label(label)
        if normalized == "ai" or "generated" in normalized:
            ai_prob += prob
        elif "deepfake" in normalized or "fake" in normalized:
            deepfake_prob += prob
        elif "real" in normalized or "authentic" in normalized:
            real_prob += prob

    fake_score = min(1.0, ai_prob + deepfake_prob)
    if fake_score > 0.70:
        status = "Imposter"
        label = "AI-generated image" if ai_prob >= deepfake_prob else "Face deepfake detected"
    elif fake_score > 0.40:
        status = "Uncertain"
        label = "Possibly manipulated; confidence low"
    else:
        status = "Authentic"
        label = "No deepfake or AI-generation signals"

    return {
        "status": status,
        "score": round(fake_score, 4),
        "label": label,
        "signals": {
            "class_probabilities": label_probs,
            "ai_prob": round(ai_prob, 4),
            "deepfake_prob": round(deepfake_prob, 4),
            "real_prob": round(real_prob, 4),
        },
        "model_version": _selected_model_id(),
    }
