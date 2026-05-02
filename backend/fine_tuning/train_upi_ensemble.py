"""
SecureVista v2.3 — UPI ML Ensemble Training Script
====================================================
Trains XGBoost + RandomForest + Logistic Regression on 18-feature UPI vector.
Saves ensemble to ./model_cache/upi_ensemble.pkl

Datasets:
  - IEEE-CIS fraud dataset (Kaggle) if available
  - Synthetic UPI-style data (auto-generated if no real data)

Usage:
    python -m fine_tuning.train_upi_ensemble --output_path ./model_cache/upi_ensemble.pkl
"""
from __future__ import annotations
import argparse
import logging
import os
import pickle
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, roc_auc_score

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("train_upi_ensemble")

N_FEATURES = 18
FRAUD_RATE  = 0.12   # ~12% fraud in synthetic data


def _generate_synthetic_data(n_samples: int = 20000, seed: int = 42) -> tuple:
    """Generate synthetic UPI-style transaction data for initial training."""
    rng = np.random.default_rng(seed)

    X = np.zeros((n_samples, N_FEATURES))
    y = np.zeros(n_samples, dtype=int)

    for i in range(n_samples):
        fraud = rng.random() < FRAUD_RATE
        y[i] = int(fraud)

        if fraud:
            X[i, 0]  = rng.choice([rng.uniform(10000, 200000), rng.uniform(1, 500)])  # amount
            X[i, 1]  = rng.choice([rng.integers(0, 6), rng.integers(22, 24)])          # hour (often night)
            X[i, 2]  = rng.integers(0, 7)
            X[i, 3]  = int(X[i, 2] >= 5)
            X[i, 4]  = int(X[i, 1] >= 22 or X[i, 1] <= 5)
            X[i, 5]  = rng.choice([0, 1, 2])
            X[i, 6]  = rng.choice([-1, rng.integers(0, 30)])   # new VPA
            X[i, 7]  = 1   # new recipient
            X[i, 8]  = rng.integers(3, 10)                      # many txns/hour
            X[i, 9]  = rng.integers(5, 30)
            X[i, 10] = rng.uniform(2, 8)                        # high z-score
            X[i, 11] = rng.choice([rng.integers(0, 10), rng.integers(300, 1800)])
            X[i, 12] = int(X[i, 11] < 30)
            X[i, 13] = int(rng.random() < 0.4)                  # SIM change
            X[i, 14] = int(rng.random() < 0.5)                  # location anomaly
            X[i, 15] = int(rng.random() < 0.6)                  # collect request
            X[i, 16] = 1   # urgency keyword
            X[i, 17] = int(rng.random() < 0.7)                  # round number
        else:
            X[i, 0]  = rng.uniform(50, 5000)
            X[i, 1]  = rng.integers(7, 22)
            X[i, 2]  = rng.integers(0, 7)
            X[i, 3]  = int(X[i, 2] >= 5)
            X[i, 4]  = 0
            X[i, 5]  = 0
            X[i, 6]  = rng.integers(90, 1825)
            X[i, 7]  = int(rng.random() < 0.1)
            X[i, 8]  = rng.integers(0, 3)
            X[i, 9]  = rng.integers(0, 8)
            X[i, 10] = rng.uniform(-1, 1)
            X[i, 11] = rng.integers(180, 1825)
            X[i, 12] = 0
            X[i, 13] = 0
            X[i, 14] = 0
            X[i, 15] = int(rng.random() < 0.15)
            X[i, 16] = 0
            X[i, 17] = int(rng.random() < 0.3)

    return X, y


def train(output_path: str, data_csv: str | None = None, n_synthetic: int = 20000):
    logger.info("=== UPI ML Ensemble Training ===")

    # Load or generate data
    if data_csv and os.path.exists(data_csv):
        import pandas as pd
        df = pd.read_csv(data_csv)
        feature_cols = df.columns[:N_FEATURES].tolist()
        X = df[feature_cols].values.astype(np.float32)
        y = df["label"].values.astype(int)
        logger.info("Loaded %d rows from %s", len(y), data_csv)
    else:
        logger.info("No CSV provided — generating %d synthetic samples.", n_synthetic)
        X, y = _generate_synthetic_data(n_synthetic)

    logger.info("Dataset: %d samples | fraud=%d (%.1f%%)", len(y), y.sum(), 100 * y.mean())

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.15, stratify=y, random_state=42)

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    # XGBoost
    try:
        import xgboost as xgb
        xgb_model = xgb.XGBClassifier(
            n_estimators=200, max_depth=6, learning_rate=0.05,
            scale_pos_weight=(y == 0).sum() / (y == 1).sum(),
            use_label_encoder=False, eval_metric="logloss",
            random_state=42, n_jobs=-1,
        )
        xgb_model.fit(X_train_s, y_train)
        xgb_auc = roc_auc_score(y_test, xgb_model.predict_proba(X_test_s)[:, 1])
        logger.info("XGBoost AUC: %.4f", xgb_auc)
    except ImportError:
        logger.warning("xgboost not installed; skipping XGBoost component.")
        xgb_model = None
        xgb_auc = 0.0

    # Random Forest
    rf_model = RandomForestClassifier(
        n_estimators=200, max_depth=10, class_weight="balanced",
        random_state=42, n_jobs=-1
    )
    rf_model.fit(X_train_s, y_train)
    rf_auc = roc_auc_score(y_test, rf_model.predict_proba(X_test_s)[:, 1])
    logger.info("RandomForest AUC: %.4f", rf_auc)

    # Logistic Regression
    lr_model = LogisticRegression(class_weight="balanced", max_iter=500, random_state=42)
    lr_model.fit(X_train_s, y_train)
    lr_auc = roc_auc_score(y_test, lr_model.predict_proba(X_test_s)[:, 1])
    logger.info("LogisticRegression AUC: %.4f", lr_auc)

    # Ensemble weights proportional to AUC
    total_auc = xgb_auc + rf_auc + lr_auc
    if total_auc > 0:
        w = (xgb_auc / total_auc, rf_auc / total_auc, lr_auc / total_auc)
    else:
        w = (0.5, 0.3, 0.2)
    logger.info("Ensemble weights: XGB=%.2f RF=%.2f LR=%.2f", *w)

    ensemble = {"xgb": xgb_model, "rf": rf_model, "lr": lr_model, "scaler": scaler, "weights": w}

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "wb") as f:
        pickle.dump(ensemble, f)
    logger.info("Ensemble saved to %s", output_path)
    print(f"\n✅ UPI Ensemble trained | XGB AUC={xgb_auc:.4f} | RF AUC={rf_auc:.4f} | LR AUC={lr_auc:.4f}")
    print(f"   Model saved: {output_path}")
    print(f"\nTo use: set UPI_MODEL_PATH={output_path} in .env")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output_path", default="./model_cache/upi_ensemble.pkl")
    parser.add_argument("--data_csv",    default=None, help="Path to real UPI fraud CSV")
    parser.add_argument("--n_synthetic", type=int, default=20000)
    args = parser.parse_args()
    train(args.output_path, args.data_csv, args.n_synthetic)

if __name__ == "__main__":
    main()
