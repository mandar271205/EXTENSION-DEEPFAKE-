"""
Evaluate image and text models on test datasets

Usage:
  python fine_tuning/eval.py
"""

import logging
from pathlib import Path

import torch
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, classification_report
from datasets import load_dataset
from transformers import (
    AutoImageProcessor,
    SiglipForImageClassification,
    AutoTokenizer,
    AutoModelForSequenceClassification,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("trustengine.eval")

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# ───────────────────────────────────────────────────────────────────────────
# Image Model Evaluation
# ───────────────────────────────────────────────────────────────────────────


def eval_image_model():
    logger.info("=" * 60)
    logger.info("IMAGE MODEL EVALUATION")
    logger.info("=" * 60)
    
    model_path = "./fine_tuned/image_model"
    if not Path(model_path).exists():
        logger.warning(f"Model path not found: {model_path}")
        logger.info("Train a model first using: python fine_tuning/train_image_model.py")
        return
    
    logger.info(f"Loading fine-tuned model from: {model_path}")
    processor = AutoImageProcessor.from_pretrained(model_path)
    model = SiglipForImageClassification.from_pretrained(model_path).to(DEVICE)
    model.eval()
    
    # Load test dataset
    logger.info("Loading test dataset...")
    try:
        ds = load_dataset("prithivMLmods/AI-vs-Deepfake-vs-Real", split="test")
    except:
        # If no official test split, use part of train
        full_ds = load_dataset("prithivMLmods/AI-vs-Deepfake-vs-Real", split="train")
        ds = full_ds.train_test_split(test_size=0.2, seed=42)["test"]
    
    logger.info(f"Test samples: {len(ds)}")
    
    # Prepare for prediction
    from datasets import Image as ImageFeature
    ds = ds.cast_column("image", ImageFeature())
    
    # Get label column
    label_col = None
    for col in ds.column_names:
        if col in ["label", "labels", "class"]:
            label_col = col
            break
    
    true_labels = []
    pred_labels = []
    
    logger.info("Running predictions...")
    with torch.no_grad():
        for i, sample in enumerate(ds):
            if (i + 1) % 100 == 0:
                logger.info(f"  Processed {i + 1}/{len(ds)}")
            
            image = sample["image"]
            if hasattr(image, "convert"):
                image = image.convert("RGB")
            
            inputs = processor(images=image, return_tensors="pt").to(DEVICE)
            logits = model(**inputs).logits
            pred_class_id = torch.argmax(logits, dim=1).item()
            
            true_label = sample.get(label_col, i)
            true_labels.append(true_label)
            pred_labels.append(model.config.id2label.get(pred_class_id, str(pred_class_id)))
    
    # Compute metrics
    logger.info("\n" + "=" * 60)
    logger.info("RESULTS")
    logger.info("=" * 60)
    
    accuracy = accuracy_score(true_labels, pred_labels)
    f1 = f1_score(true_labels, pred_labels, average="weighted", zero_division=0)
    precision = precision_score(true_labels, pred_labels, average="weighted", zero_division=0)
    recall = recall_score(true_labels, pred_labels, average="weighted", zero_division=0)
    
    logger.info(f"Accuracy:  {accuracy:.4f}")
    logger.info(f"F1 Score:  {f1:.4f}")
    logger.info(f"Precision: {precision:.4f}")
    logger.info(f"Recall:    {recall:.4f}")
    
    logger.info("\nClass-wise metrics:")
    logger.info(classification_report(true_labels, pred_labels, zero_division=0))


# ───────────────────────────────────────────────────────────────────────────
# Text Model Evaluation
# ───────────────────────────────────────────────────────────────────────────


def eval_text_model():
    logger.info("\n\n" + "=" * 60)
    logger.info("TEXT MODEL EVALUATION")
    logger.info("=" * 60)
    
    model_path = "./fine_tuned/text_model"
    if not Path(model_path).exists():
        logger.warning(f"Model path not found: {model_path}")
        logger.info("Train a model first using: python fine_tuning/train_text_model.py")
        return
    
    logger.info(f"Loading fine-tuned model from: {model_path}")
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForSequenceClassification.from_pretrained(model_path).to(DEVICE)
    model.eval()
    
    # Load test dataset
    logger.info("Loading test dataset...")
    try:
        ds = load_dataset("cybersectony/PhishingEmailDetectionv2.0", split="test")
    except:
        # If no official test split, use part of train
        full_ds = load_dataset("cybersectony/PhishingEmailDetectionv2.0", split="train")
        ds = full_ds.train_test_split(test_size=0.2, seed=42)["test"]
    
    logger.info(f"Test samples: {len(ds)}")
    
    # Get text and label columns
    text_col = None
    for col in ds.column_names:
        if col in ["text", "content", "email", "message"]:
            text_col = col
            break
    
    label_col = None
    for col in ds.column_names:
        if col in ["label", "labels", "class", "classification"]:
            label_col = col
            break
    
    true_labels = []
    pred_labels = []
    
    logger.info("Running predictions...")
    with torch.no_grad():
        for i, sample in enumerate(ds):
            if (i + 1) % 500 == 0:
                logger.info(f"  Processed {i + 1}/{len(ds)}")
            
            text = sample[text_col]
            if not isinstance(text, str):
                text = str(text)
            
            inputs = tokenizer(text, truncation=True, max_length=512, return_tensors="pt").to(DEVICE)
            logits = model(**inputs).logits
            pred_class_id = torch.argmax(logits, dim=1).item()
            
            true_label = sample[label_col]
            true_labels.append(true_label)
            pred_labels.append(model.config.id2label.get(pred_class_id, str(pred_class_id)))
    
    # Compute metrics
    logger.info("\n" + "=" * 60)
    logger.info("RESULTS")
    logger.info("=" * 60)
    
    accuracy = accuracy_score(true_labels, pred_labels)
    f1 = f1_score(true_labels, pred_labels, average="weighted", zero_division=0)
    precision = precision_score(true_labels, pred_labels, average="weighted", zero_division=0)
    recall = recall_score(true_labels, pred_labels, average="weighted", zero_division=0)
    
    logger.info(f"Accuracy:  {accuracy:.4f}")
    logger.info(f"F1 Score:  {f1:.4f}")
    logger.info(f"Precision: {precision:.4f}")
    logger.info(f"Recall:    {recall:.4f}")
    
    logger.info("\nClass-wise metrics:")
    logger.info(classification_report(true_labels, pred_labels, zero_division=0))


# ───────────────────────────────────────────────────────────────────────────
# Main
# ───────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logger.info("TrustEngine Model Evaluation Suite")
    logger.info(f"Device: {DEVICE}")
    
    try:
        eval_image_model()
    except Exception as e:
        logger.error(f"Image model evaluation failed: {e}")
    
    try:
        eval_text_model()
    except Exception as e:
        logger.error(f"Text model evaluation failed: {e}")
    
    logger.info("\n✓ Evaluation complete!")
