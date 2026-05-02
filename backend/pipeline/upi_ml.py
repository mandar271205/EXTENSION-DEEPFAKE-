"""
SecureVista v2.3 — UPI ML Ensemble
====================================
Additive module: XGBoost + RandomForest + Logistic Regression ensemble
for UPI transaction fraud scoring using 18 engineered features.

Feature vector (18 features):
  0  amount                    — Transaction amount (INR)
  1  hour_of_day               — 0-23
  2  day_of_week               — 0=Mon … 6=Sun
  3  is_weekend                — 0/1
  4  is_late_night             — 0/1 (hour 22–5)
  5  txn_type_encoded          — 0=send, 1=collect, 2=qr_pay
  6  recipient_vpa_age_days    — Days since VPA registration (approx or -1)
  7  is_new_recipient          — 0/1 (first time transacting with this VPA)
  8  num_txns_last_1h          — Count of user transactions in last 1 hour
  9  num_txns_last_24h         — Count in last 24 hours
  10 amount_zscore             — (amount - user_mean_amount) / user_std_amount
  11 device_age_days           — Days since device registered
  12 is_new_device             — 0/1
  13 sim_change_recent         — 0/1 (SIM changed in last 30 days)
  14 location_anomaly          — 0/1 (unusual location)
  15 is_collect_request        — 0/1 (UPI collect = pull payment)
  16 note_has_urgency_keyword  — 0/1 (note contains urgent/emergency/prize)
  17 amount_round_number       — 0/1 (exact round number like 10000)

Usage:
    from pipeline.upi_ml import predict_upi_fraud, train_ensemble

    prob = predict_upi_fraud(feature_vector)  # returns float 0-1
"""

from __future__ import annotations

import logging
import os
import pickle
from typing import Optional

import numpy as np

logger = logging.getLogger("securevista.upi_ml")

MODEL_PATH = os.getenv("UPI_MODEL_PATH", "./model_cache/upi_ensemble.pkl")

_ensemble = None   # dict with 'xgb', 'rf', 'lr', 'scaler', 'weights'
_ensemble_loaded = False


FEATURE_NAMES = [
    "amount", "hour_of_day", "day_of_week", "is_weekend", "is_late_night",
    "txn_type_encoded", "recipient_vpa_age_days", "is_new_recipient",
    "num_txns_last_1h", "num_txns_last_24h", "amount_zscore",
    "device_age_days", "is_new_device", "sim_change_recent",
    "location_anomaly", "is_collect_request", "note_has_urgency_keyword",
    "amount_round_number",
]
assert len(FEATURE_NAMES) == 18

# ── Urgency keywords (Hindi / English) for feature extraction ─────────────────
URGENCY_KEYWORDS = [
    "urgent", "emergency", "prize", "winner", "reward", "lottery",
    "kyc", "block", "suspend", "immediately", "accha", "jaldi",
    "turant", "inam", "jeeta", "lucky",
]


# ── Feature Engineering Helper ─────────────────────────────────────────────────

def build_feature_vector(
    amount: float,
    hour: int,
    dow: int,
    txn_type: str = "send",
    recipient_vpa_age: int = -1,
    is_new_recipient: bool = False,
    num_txns_1h: int = 0,
    num_txns_24h: int = 0,
    amount_mean: float = 1000.0,
    amount_std: float = 500.0,
    device_age: int = 365,
    is_new_device: bool = False,
    sim_change_recent: bool = False,
    location_anomaly: bool = False,
    note: str = "",
) -> np.ndarray:
    """
    Build the 18-feature vector from raw UPI transaction attributes.
    Returns np.ndarray shape (1, 18).
    """
    txn_type_map = {"send": 0, "collect": 1, "qr_pay": 2, "pay": 0}
    txn_type_enc = txn_type_map.get(txn_type.lower(), 0)

    is_weekend    = int(dow >= 5)
    is_late_night = int(hour >= 22 or hour <= 5)
    is_collect    = int(txn_type.lower() == "collect")

    amount_std_safe = amount_std if amount_std > 0 else 1.0
    zscore = (amount - amount_mean) / amount_std_safe

    note_lower = note.lower()
    has_urgency = int(any(kw in note_lower for kw in URGENCY_KEYWORDS))
    is_round    = int(amount % 100 == 0 and amount >= 1000)

    vpa_age_norm = min(recipient_vpa_age, 365 * 5) if recipient_vpa_age >= 0 else -1

    features = [
        amount,
        hour,
        dow,
        is_weekend,
        is_late_night,
        txn_type_enc,
        vpa_age_norm,
        int(is_new_recipient),
        num_txns_1h,
        num_txns_24h,
        zscore,
        min(device_age, 365 * 5),
        int(is_new_device),
        int(sim_change_recent),
        int(location_anomaly),
        is_collect,
        has_urgency,
        is_round,
    ]
    return np.array(features, dtype=np.float32).reshape(1, -1)


# ── Model Loading ──────────────────────────────────────────────────────────────

def _load_ensemble():
    global _ensemble, _ensemble_loaded
    if _ensemble_loaded:
        return _ensemble

    _ensemble_loaded = True

    if os.path.exists(MODEL_PATH):
        try:
            with open(MODEL_PATH, "rb") as f:
                _ensemble = pickle.load(f)
            logger.info("UPI ensemble loaded from %s", MODEL_PATH)
            return _ensemble
        except Exception as exc:
            logger.warning("Failed to load UPI ensemble from file: %s", exc)

    # Try to import and check if models are available
    try:
        import xgboost  # noqa: F401
        from sklearn.ensemble import RandomForestClassifier  # noqa: F401
        from sklearn.linear_model import LogisticRegression  # noqa: F401
        logger.info("UPI ML libraries available. Train ensemble with: python -m fine_tuning.train_upi_ensemble")
    except ImportError:
        logger.warning("xgboost / sklearn not installed; UPI ML will use heuristics only.")

    _ensemble = None
    return None


# ── Prediction ─────────────────────────────────────────────────────────────────

def predict_upi_fraud(features: np.ndarray) -> float:
    """
    Predict UPI fraud probability using ensemble.
    Falls back to heuristic if model not loaded.

    Args:
        features: np.ndarray of shape (1, 18) from build_feature_vector().

    Returns:
        float in [0, 1] representing fraud probability.
    """
    ensemble = _load_ensemble()

    if ensemble is not None:
        try:
            scaler  = ensemble.get("scaler")
            xgb_m   = ensemble.get("xgb")
            rf_m    = ensemble.get("rf")
            lr_m    = ensemble.get("lr")
            weights = ensemble.get("weights", (0.5, 0.3, 0.2))

            X = scaler.transform(features) if scaler else features

            p_xgb = xgb_m.predict_proba(X)[0, 1] if xgb_m else 0.0
            p_rf  = rf_m.predict_proba(X)[0, 1]  if rf_m  else 0.0
            p_lr  = lr_m.predict_proba(X)[0, 1]  if lr_m  else 0.0

            prob = weights[0] * p_xgb + weights[1] * p_rf + weights[2] * p_lr
            return float(np.clip(prob, 0.0, 1.0))
        except Exception as exc:
            logger.error("Ensemble inference failed: %s", exc)

    # Heuristic fallback using feature values directly
    return _heuristic_upi_score(features)


def _heuristic_upi_score(features: np.ndarray) -> float:
    """Rule-based UPI fraud heuristic using the feature vector."""
    f = features.flatten()
    score = 0.0

    amount        = f[0]
    is_late_night = f[4]
    is_new_recip  = f[7]
    num_txns_1h   = f[8]
    zscore        = f[10]
    is_new_device = f[12]
    sim_change    = f[13]
    loc_anomaly   = f[14]
    is_collect    = f[15]
    has_urgency   = f[16]

    if amount > 50000:    score += 0.2
    if amount > 100000:   score += 0.15
    if is_late_night:     score += 0.1
    if is_new_recip:      score += 0.15
    if num_txns_1h > 3:   score += 0.1
    if zscore > 3:        score += 0.15
    if is_new_device:     score += 0.1
    if sim_change:        score += 0.15
    if loc_anomaly:       score += 0.1
    if is_collect:        score += 0.1
    if has_urgency:       score += 0.1

    return float(np.clip(score, 0.0, 1.0))


def upi_ml_status() -> dict:
    """Health check."""
    ensemble = _load_ensemble()
    return {
        "available": ensemble is not None,
        "model_path": MODEL_PATH,
        "feature_count": len(FEATURE_NAMES),
    }
