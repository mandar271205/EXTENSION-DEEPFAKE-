"""
SecureVista v2.3 — Audio Deepfake + Vishing Model
==================================================
Additive module: two-stage audio analysis:
  Stage 1 (Deepfake): DavidCombei/wavLM-base-Deepfake_V2 (WavLM-base-plus backbone)
  Stage 2 (Vishing intent): Whisper ASR → transcript → text model

Returns a unified score fusing deepfake probability + vishing intent probability.

Graceful degradation:
  - If WavLM unavailable → fall back to librosa spectral heuristics
  - If Whisper unavailable → skip transcript stage
"""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Optional

logger = logging.getLogger("securevista.audio")

WAVLM_MODEL_ID  = os.getenv("WAVLM_MODEL_ID",  "DavidCombei/wavLM-base-Deepfake_V2")
WHISPER_MODEL   = os.getenv("WHISPER_MODEL",    "base")   # tiny | base | small
SAMPLE_RATE     = 16000

_wavlm_pipeline   = None
_wavlm_loaded     = False
_wavlm_error      = None
_whisper_model    = None
_whisper_loaded   = False


# ── WavLM Loader ──────────────────────────────────────────────────────────────

def _load_wavlm():
    global _wavlm_pipeline, _wavlm_loaded, _wavlm_error
    if _wavlm_loaded:
        return _wavlm_pipeline

    try:
        from transformers import pipeline as hf_pipeline
        logger.info("Loading WavLM deepfake model: %s", WAVLM_MODEL_ID)
        _wavlm_pipeline = hf_pipeline(
            "audio-classification",
            model=WAVLM_MODEL_ID,
            device=-1,  # CPU; set to 0 for CUDA
        )
        _wavlm_loaded = True
        logger.info("WavLM deepfake model ready.")
    except Exception as exc:
        _wavlm_error = str(exc)
        logger.warning("WavLM load failed (%s); using heuristic fallback.", exc)
        _wavlm_loaded = True  # mark as attempted
        _wavlm_pipeline = None

    return _wavlm_pipeline


def _load_whisper():
    global _whisper_model, _whisper_loaded
    if _whisper_loaded:
        return _whisper_model

    try:
        import whisper  # openai-whisper
        logger.info("Loading Whisper ASR model: %s", WHISPER_MODEL)
        _whisper_model = whisper.load_model(WHISPER_MODEL)
        _whisper_loaded = True
        logger.info("Whisper ready.")
    except ImportError:
        logger.warning("openai-whisper not installed; ASR stage skipped.")
        _whisper_loaded = True
    except Exception as exc:
        logger.warning("Whisper load failed: %s", exc)
        _whisper_loaded = True

    return _whisper_model


# ── Deepfake Detection ─────────────────────────────────────────────────────────

def _deepfake_prob_wavlm(audio_path: str) -> float:
    """Run WavLM deepfake classifier, return spoof probability (0–1)."""
    pipe = _load_wavlm()
    if pipe is None:
        return _deepfake_prob_heuristic(audio_path)

    try:
        results = pipe(audio_path, top_k=2)
        # WavLM-Deepfake_V2 labels: 'spoof' vs 'bonafide'
        for item in results:
            label = item.get("label", "").lower()
            if "spoof" in label or "fake" in label or "deepfake" in label:
                return float(item["score"])
        # If no spoof label found, invert bonafide score
        for item in results:
            if "bonafide" in item.get("label", "").lower() or "real" in item.get("label", "").lower():
                return max(0.0, 1.0 - float(item["score"]))
        return 0.3  # uncertain
    except Exception as exc:
        logger.error("WavLM inference failed: %s", exc)
        return _deepfake_prob_heuristic(audio_path)


def _deepfake_prob_heuristic(audio_path: str) -> float:
    """
    Librosa-based spectral heuristic as fallback.
    Checks for unnatural pitch variance and spectral flatness.
    """
    try:
        import librosa
        import numpy as np
        y, sr = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True, duration=30)
        if len(y) < 1000:
            return 0.1

        # Feature 1: spectral flatness (synthetic audio often flatter)
        flatness = float(np.mean(librosa.feature.spectral_flatness(y=y)))

        # Feature 2: pitch variance (deepfakes often have low variance)
        f0, _, _ = librosa.pyin(y, fmin=80, fmax=400, sr=sr)
        valid_f0 = f0[~np.isnan(f0)]
        pitch_var = float(np.std(valid_f0)) if len(valid_f0) > 10 else 50.0

        # Heuristic scoring
        score = 0.0
        if flatness > 0.15:
            score += 0.3
        if pitch_var < 20:
            score += 0.3
        if flatness > 0.25:
            score += 0.2

        return min(score, 0.9)
    except Exception as exc:
        logger.error("Heuristic audio analysis failed: %s", exc)
        return 0.2


# ── ASR Transcript ─────────────────────────────────────────────────────────────

def _transcribe(audio_path: str) -> Optional[str]:
    """Transcribe audio to text using Whisper."""
    model = _load_whisper()
    if model is None:
        return None
    try:
        result = model.transcribe(audio_path, language=None, fp16=False)
        return result.get("text", "").strip()
    except Exception as exc:
        logger.error("Whisper transcription failed: %s", exc)
        return None


# ── Vishing Intent Score ───────────────────────────────────────────────────────

def _vishing_intent_prob(transcript: str) -> float:
    """Score vishing intent from transcript using text model."""
    if not transcript or len(transcript) < 10:
        return 0.0
    try:
        from models.text_model import predict_text
        result = predict_text(transcript)
        raw_score = result.get("score", 0.0)
        # Also check for rule triggers which indicate phishing intent
        triggered = result.get("signals", {}).get("rule_triggers", [])
        bonus = min(0.3, len(triggered) * 0.1)
        return min(1.0, float(raw_score) + bonus)
    except Exception as exc:
        logger.error("Text model on transcript failed: %s", exc)
        return 0.0


# ── Public API ─────────────────────────────────────────────────────────────────

def analyse_audio(audio_bytes: bytes, filename: str = "audio.wav") -> dict:
    """
    Full audio analysis pipeline.

    Args:
        audio_bytes: Raw audio file bytes.
        filename: Original filename (used to detect format).

    Returns:
        {
          "deepfake_prob": float,       # WavLM spoof probability
          "intent_prob": float,         # Vishing intent from transcript
          "risk_score": float,          # max(deepfake, intent) * 100
          "transcript": str | None,     # Whisper transcript (if available)
          "fraud_type": str,
          "signals": dict,
          "model_used": str,
        }
    """
    suffix = os.path.splitext(filename)[1] or ".wav"

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        deepfake_prob = _deepfake_prob_wavlm(tmp_path)
        transcript    = _transcribe(tmp_path)
        intent_prob   = _vishing_intent_prob(transcript) if transcript else 0.0

        risk_score = max(deepfake_prob, intent_prob) * 100

        # Determine primary fraud type
        if deepfake_prob > 0.5 and intent_prob > 0.5:
            fraud_type = "audio_deepfake_vishing"
        elif deepfake_prob > intent_prob:
            fraud_type = "audio_deepfake"
        else:
            fraud_type = "vishing"

        model_used = WAVLM_MODEL_ID if _wavlm_pipeline is not None else "heuristic_librosa"

        return {
            "deepfake_prob": round(deepfake_prob, 4),
            "intent_prob":   round(intent_prob, 4),
            "risk_score":    round(risk_score, 2),
            "transcript":    transcript,
            "fraud_type":    fraud_type,
            "signals": {
                "wavlm_spoof_prob":  round(deepfake_prob, 4),
                "vishing_text_prob": round(intent_prob, 4),
                "has_transcript":    transcript is not None,
            },
            "model_used": model_used,
        }
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def audio_model_status() -> dict:
    """Health check for audio models."""
    wavlm_pipe = _load_wavlm()
    whisper_m  = _load_whisper()
    return {
        "wavlm_available":   wavlm_pipe is not None,
        "wavlm_model":       WAVLM_MODEL_ID,
        "wavlm_error":       _wavlm_error,
        "whisper_available": whisper_m is not None,
        "whisper_model":     WHISPER_MODEL,
    }
