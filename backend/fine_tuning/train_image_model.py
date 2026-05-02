"""
Fine-tune SigLIP2 on AI-vs-Deepfake-vs-Real dataset

Dataset sources:
  - HuggingFace: prithivMLmods/AI-vs-Deepfake-vs-Real (3 classes)
  - Kaggle: xhlulu/140k-real-and-fake-faces (2 classes, optional)

Installation:
  pip install datasets transformers torch scikit-learn accelerate pillow

Run:
  python fine_tuning/train_image_model.py

Output: ./fine_tuned/image_model (can be loaded via SiglipForImageClassification.from_pretrained)
"""

import os
import logging
from pathlib import Path

import torch
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, classification_report
from datasets import load_dataset, concatenate_datasets, Image as ImageFeature
from transformers import (
    AutoImageProcessor,
    SiglipForImageClassification,
    TrainingArguments,
    Trainer,
    DataCollatorWithPadding,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("trustengine.train_image")

# ───────────────────────────────────────────────────────────────────────────
# Configuration
# ───────────────────────────────────────────────────────────────────────────

MODEL_ID = "google/siglip-so400m-patch14-224"  # SigLIP base
OUTPUT_DIR = "./fine_tuned/image_model"
EPOCHS = 3
BATCH_SIZE = 16
LEARNING_RATE = 2e-5
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

logger.info(f"Using device: {DEVICE}")

# ───────────────────────────────────────────────────────────────────────────
# Step 1: Load & Prepare Dataset
# ───────────────────────────────────────────────────────────────────────────

logger.info("=" * 60)
logger.info("Loading AI-vs-Deepfake-vs-Real dataset from HuggingFace...")
logger.info("=" * 60)

try:
    ds = load_dataset("prithivMLmods/AI-vs-Deepfake-vs-Real", split="train")
    logger.info(f"✓ Loaded dataset: {len(ds)} samples")
    logger.info(f"Dataset columns: {ds.column_names}")
except Exception as e:
    logger.error(f"✗ Failed to load dataset: {e}")
    logger.info("Ensure you have internet access and HuggingFace is accessible.")
    raise

# Cast image column
if "image" not in ds.column_names:
    if "img" in ds.column_names:
        ds = ds.rename_column("img", "image")
    else:
        raise ValueError(f"No image column found. Columns: {ds.column_names}")

ds = ds.cast_column("image", ImageFeature())

# Get label column name
label_col = None
for col in ds.column_names:
    if col in ["label", "labels", "class"]:
        label_col = col
        break
if not label_col:
    raise ValueError(f"No label column found. Columns: {ds.column_names}")

logger.info(f"Label column: {label_col}")
logger.info(f"Unique labels: {set(ds[label_col])}")

# ───────────────────────────────────────────────────────────────────────────
# Step 2: Load Processor & Model
# ───────────────────────────────────────────────────────────────────────────

logger.info("Loading processor and model...")
processor = AutoImageProcessor.from_pretrained(MODEL_ID)
model = SiglipForImageClassification.from_pretrained(MODEL_ID)

# Update model for 3-class classification (AI, Deepfake, Real)
# Get unique labels and create mapping
unique_labels = sorted(set(ds[label_col]))
logger.info(f"Classes: {unique_labels} (total: {len(unique_labels)})")

label2id = {label: i for i, label in enumerate(unique_labels)}
id2label = {i: label for label, i in label2id.items()}

model.config.label2id = label2id
model.config.id2label = id2label
model.num_labels = len(unique_labels)

# Reinitialize classifier head for new number of classes
model.image_projection = torch.nn.Identity()
model.logit_scale = torch.nn.Parameter(torch.ones([]) * 2.6592)

logger.info(f"Model configured for {len(unique_labels)} classes")
logger.info(f"Label mapping: {id2label}")

# ───────────────────────────────────────────────────────────────────────────
# Step 3: Preprocess Dataset
# ───────────────────────────────────────────────────────────────────────────


def preprocess_function(examples):
    """Convert PIL images to tensor format"""
    images = [img.convert("RGB") if hasattr(img, "convert") else img for img in examples["image"]]
    inputs = processor(images=images, return_tensors="pt", padding=True)
    inputs["labels"] = torch.tensor([label2id[label] for label in examples[label_col]])
    return inputs


# Split dataset
ds_split = ds.train_test_split(test_size=0.2, seed=42)
train_ds = ds_split["train"]
eval_ds = ds_split["test"]

# Preprocess
logger.info("Preprocessing train set...")
train_ds = train_ds.map(preprocess_function, batched=True, batch_size=32, remove_columns=["image", label_col])

logger.info("Preprocessing eval set...")
eval_ds = eval_ds.map(preprocess_function, batched=True, batch_size=32, remove_columns=["image", label_col])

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
    return {"accuracy": accuracy, "f1": f1}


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
    logging_steps=50,
    logging_dir="./logs",
    remove_unused_columns=False,
)

trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=train_ds,
    eval_dataset=eval_ds,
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
processor.save_pretrained(OUTPUT_DIR)

logger.info(f"✓ Model saved to: {OUTPUT_DIR}")
logger.info(f"✓ To use in production:")
logger.info(f"    from transformers import SiglipForImageClassification")
logger.info(f"    model = SiglipForImageClassification.from_pretrained('{OUTPUT_DIR}')")
