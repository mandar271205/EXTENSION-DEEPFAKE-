import logging

from models.image_model import get_image_model, image_model_status
from models.text_model import get_text_model, text_model_status
from models.url_onnx_model import _load_onnx, url_model_status
from pipeline.audio_model import _load_wavlm, _load_whisper, audio_model_status
from pipeline.upi_ml import _load_ensemble, upi_ml_status

logger = logging.getLogger("trustengine")


def load_all_models(strict: bool = False) -> dict:
    statuses = {}
    for name, loader, status_fn in (
        ("image", get_image_model, image_model_status),
        ("text", get_text_model, text_model_status),
        ("url_onnx", _load_onnx, url_model_status),
        ("audio_wavlm", _load_wavlm, audio_model_status),
        ("audio_whisper", _load_whisper, lambda: {}),
        ("upi_ensemble", _load_ensemble, upi_ml_status),
    ):
        try:
            loader()
            logger.info("%s model loaded.", name)
        except Exception as exc:
            logger.warning("%s model unavailable: %s", name, exc)
            if strict:
                raise
        statuses[name] = status_fn()
    return statuses


def model_status() -> dict:
    return {
        "image": image_model_status(),
        "text": text_model_status(),
        "url_onnx": url_model_status(),
        "audio": audio_model_status(),
        "upi": upi_ml_status(),
    }
