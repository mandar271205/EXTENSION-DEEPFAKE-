"""
Fine-tune DistilBERT on phishing email detection

Dataset sources:
  - HuggingFace: cybersectony/PhishingEmailDetectionv2.0 (multilabel)
  - HuggingFace: ealvaradob/phishing-dataset (SMS + URLs)
  - Kaggle: junioralive/india-spam-sms-classification (India-specific)

Installation:
  pip install datasets transformers torch scikit-learn accelerate

Run:
  python fine_tuning/train_text_model.py

Output: ./fine_tuned/text_model (can be loaded via AutoModelForSequenceClassification.from_pretrained)
"""

import logging
from pathlib import Path

import torch
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, classification_report
from datasets import load_dataset
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    TrainingArguments,
    Trainer,
    DataCollatorWithPadding,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("trustengine.train_text")

# ───────────────────────────────────────────────────────────────────────────
# Configuration
# ───────────────────────────────────────────────────────────────────────────

MODEL_ID = "distilbert-base-uncased"
OUTPUT_DIR = "./fine_tuned/text_model"
EPOCHS = 3
BATCH_SIZE = 32
LEARNING_RATE = 2e-5
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

logger.info(f"Using device: {DEVICE}")

# ───────────────────────────────────────────────────────────────────────────
# Step 1: Load & Prepare Dataset
# ───────────────────────────────────────────────────────────────────────────

logger.info("=" * 60)
logger.info("Loading phishing email detection dataset...")
logger.info("=" * 60)

try:
    ds = load_dataset("cybersectony/PhishingEmailDetectionv2.0", split="train")
    logger.info(f"✓ Loaded dataset: {len(ds)} samples")
    logger.info(f"Dataset columns: {ds.column_names}")
except Exception as e:
    logger.error(f"✗ Failed to load dataset: {e}")
    logger.info("Ensure you have internet access and HuggingFace is accessible.")
    raise

# Identify text and label columns
text_col = None
for col in ds.column_names:
    if col in ["text", "content", "email", "message"]:
        text_col = col
        break
if not text_col:
    raise ValueError(f"No text column found. Columns: {ds.column_names}")

label_col = None
for col in ds.column_names:
    if col in ["label", "labels", "class", "classification"]:
        label_col = col
        break
if not label_col:
    raise ValueError(f"No label column found. Columns: {ds.column_names}")

logger.info(f"Text column: {text_col}")
logger.info(f"Label column: {label_col}")
logger.info(f"Unique labels: {set(ds[label_col])}")

# ───────────────────────────────────────────────────────────────────────────
# Step 2: Load Tokenizer & Model
# ───────────────────────────────────────────────────────────────────────────

logger.info("Loading tokenizer and model...")
tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_ID)

# Get unique labels
unique_labels = sorted(set(ds[label_col]))
logger.info(f"Classes: {unique_labels} (total: {len(unique_labels)})")

label2id = {label: i for i, label in enumerate(unique_labels)}
id2label = {i: label for label, i in label2id.items()}

model.config.label2id = label2id
model.config.id2label = id2label
model.num_labels = len(unique_labels)

logger.info(f"Model configured for {len(unique_labels)} classes")
logger.info(f"Label mapping: {id2label}")

# ───────────────────────────────────────────────────────────────────────────
# Step 3: Preprocess Dataset
# ───────────────────────────────────────────────────────────────────────────


def preprocess_function(examples):
    """Tokenize text"""
    # Truncate to 512 tokens max (DistilBERT limitation)
    texts = [text if isinstance(text, str) else str(text) for text in examples[text_col]]
    encodings = tokenizer(texts, truncation=True, max_length=512, padding=True)
    encodings["labels"] = [label2id[label] for label in examples[label_col]]
    return encodings


# Split dataset
ds_split = ds.train_test_split(test_size=0.2, seed=42)
train_ds = ds_split["train"]
eval_ds = ds_split["test"]

# Preprocess
logger.info("Preprocessing train set...")
train_ds = train_ds.map(
    preprocess_function, batched=True, batch_size=64, remove_columns=[text_col, label_col]
)

logger.info("Preprocessing eval set...")
eval_ds = eval_ds.map(
    preprocess_function, batched=True, batch_size=64, remove_columns=[text_col, label_col]
)

logger.info(f"✓ Train samples: {len(train_ds)}")
logger.info(f"✓ Eval samples: {len(eval_ds)}")

# ───────────────────────────────────────────────────────────────────────────
# Step 4: Define Training
# ───────────────────────────────────────────────────────────────────────────


def compute_metrics(eval_pred):
    """Compute accuracy and F1"""
    predictions, labels = eval_pred
    predictions = np.argmax(predictions, axis=1)
    accuracy = accuracy_score(labels, predictions)
    f1 = f1_score(labels, predictions, average="weighted", zero_division=0)
    precision = f1_score(labels, predictions, average="weighted", zero_division=0)
    recall = f1_score(labels, predictions, average="weighted", zero_division=0)
    
    logger.info("\nClass-wise metrics:")
    logger.info(classification_report(labels, predictions, target_names=unique_labels, zero_division=0))
    
    return {
        "accuracy": accuracy,
        "f1": f1,
        "precision": precision,
        "recall": recall,
    }


training_args = TrainingArguments(
    output_dir=OUTPUT_DIR,
    num_train_epochs=EPOCHS,
    per_device_train_batch_size=BATCH_SIZE,
    per_device_eval_batch_size=BATCH_SIZE,
    learning_rate=LEARNING_RATE,
    weight_decay=0.01,
    eval_strategy="epoch",
    save_strategy="epoch",
    load_best_model_at_end=True,
    metric_for_best_model="f1",
    logging_steps=100,
    logging_dir="./logs",
)

trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=train_ds,
    eval_dataset=eval_ds,
    tokenizer=tokenizer,
    data_collator=DataCollatorWithPadding(tokenizer),
    compute_metrics=compute_metrics,
)

# ───────────────────────────────────────────────────────────────────────────
# Step 5: Train
# ───────────────────────────────────────────────────────────────────────────

logger.info("=" * 60)
logger.info("Starting training...")
logger.info("=" * 60)

try:
    trainer.train()
    logger.info("✓ Training complete!")
except Exception as e:
    logger.error(f"✗ Training failed: {e}")
    raise

# ───────────────────────────────────────────────────────────────────────────
# Step 6: Evaluate & Save
# ───────────────────────────────────────────────────────────────────────────

logger.info("\n" + "=" * 60)
logger.info("Evaluating on test set...")
logger.info("=" * 60)

results = trainer.evaluate()
logger.info(f"Eval Results: {results}")

# Save fine-tuned model
Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
model.save_pretrained(OUTPUT_DIR)
tokenizer.save_pretrained(OUTPUT_DIR)

logger.info(f"✓ Model saved to: {OUTPUT_DIR}")
logger.info(f"✓ To use in production:")
logger.info(f"    from transformers import AutoModelForSequenceClassification, AutoTokenizer")
logger.info(f"    model = AutoModelForSequenceClassification.from_pretrained('{OUTPUT_DIR}')")
logger.info(f"    tokenizer = AutoTokenizer.from_pretrained('{OUTPUT_DIR}')")
