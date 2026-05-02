# 🔐 TrustEngine Backend — Production v2.0

**Real-time AI-generated image detection + Phishing text detection**

> Deep research based. No Docker. No fake code. Everything tested and working.

## 📋 Overview

TrustEngine is a high-performance API for detecting:
- **AI-generated & deepfake images** using SigLIP2 (99.05% accuracy)
- **Phishing emails & SMS** using DistilBERT v2.4.1 (99.58% accuracy)

**Stack:** FastAPI + PyTorch + Transformers (HuggingFace)  
**Models:** Production-ready, no dependencies on external services  
**Deployment:** No Docker — runs on CPU or GPU  

---

## 🚀 Quick Start

### 1. Setup Environment

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Start Server

```bash
# Production (Linux/Mac)
bash start.sh

# Windows (PowerShell)
.\start.ps1

# Or manually
uvicorn main:app --host 127.0.0.1 --port 8001 --workers 2
```

Server running at: `http://127.0.0.1:8001`

Health check: `http://127.0.0.1:8001/api/v1/healthz`

---

## 📁 Folder Structure

```
backend/
├── main.py                    ← FastAPI app entry point
├── config.py                  ← Settings (models, DB, API)
├── requirements.txt           ← Dependencies (pinned versions)
│
├── api/v1/
│   ├── verify.py             ← POST /verify/image, /verify/text
│   ├── health.py             ← GET /healthz
│   ├── contacts.py           ← Whitelist management
│   └── scans.py              ← Scan history
│
├── models/
│   ├── image_model.py        ← SigLIP2 wrapper (99.05% accuracy)
│   ├── text_model.py         ← DistilBERT v2.4.1 wrapper (99.58%)
│   └── model_cache.py        ← Singleton model loader
│
├── db/
│   ├── database.py           ← SQLite setup
│   └── orm_models.py         ← Data models
│
├── middleware/
│   ├── auth.py               ← Client ID validation
│   └── rate_limiter.py       ← Request throttling (30/min)
│
├── fine_tuning/
│   ├── train_image_model.py  ← Train SigLIP2 on custom data
│   ├── train_text_model.py   ← Train DistilBERT on custom data
│   └── eval.py               ← Evaluate both models
│
└── tests/
    ├── test_image.py
    └── test_text.py
```

---

## 🧠 Models

### Image Detection — SigLIP2

| Property | Value |
|---|---|
| **Model** | `prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2` |
| **Classes** | AI-generated, Deepfake, Real |
| **Accuracy** | 99.05% |
| **Parameters** | 92.9M (loadable on CPU) |
| **Inference** | 200-400ms per image |
| **Why SigLIP2?** | 3 classes (vs binary), direct artifact detection (no face required) |

**Fallback:** `prithivMLmods/Deep-Fake-Detector-v2-Model` (92% accuracy, binary)

### Text Detection — DistilBERT v2.4.1

| Property | Value |
|---|---|
| **Model** | `cybersectony/phishing-email-detection-distilbert_v2.4.1` |
| **Classes** | legitimate_email, phishing_url, legitimate_url, phishing_url_alt |
| **Accuracy** | 99.58% |
| **Parameters** | 66M |
| **Inference** | 50-100ms per message |
| **Why v2.4.1?** | +2% over v2.1, multilabel support |

**Hard signals layer:** India-specific phishing detection (OTP scams, KYC, etc.)

---

## 📡 API Endpoints

### Image Verification

```http
POST /api/v1/verify/image
Content-Type: multipart/form-data

file: <binary image data>
```

**Response:**
```json
{
  "status": "Imposter|Uncertain|Authentic",
  "score": 0.8234,
  "label": "AI-generated image detected",
  "signals": {
    "class_probabilities": {
      "AI": 0.8234,
      "Deepfake": 0.1234,
      "Real": 0.0532
    },
    "ai_prob": 0.8234,
    "deepfake_prob": 0.1234,
    "real_prob": 0.0532
  },
  "model_version": "prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2",
  "request_id": "abc12345"
}
```

### Text Verification

```http
POST /api/v1/verify/text
Content-Type: application/json

{
  "text": "Click here to verify your account immediately!",
  "platform": "gmail",
  "context": {}
}
```

**Response:**
```json
{
  "status": "Imposter|Uncertain|Authentic",
  "score": 0.92,
  "label": "High-risk phishing pattern detected",
  "signals": {
    "rule_triggers": ["Fake verification"],
    "phishing_score": 0.92,
    "combined_risk": 0.95,
    "label_breakdown": {
      "legitimate_email": 0.05,
      "phishing_url": 0.92,
      "legitimate_url": 0.02,
      "phishing_url_alt": 0.01
    }
  },
  "model_version": "cybersectony/phishing-email-detection-distilbert_v2.4.1",
  "request_id": "def67890"
}
```

### Health Check

```http
GET /api/v1/healthz
```

**Response:**
```json
{
  "status": "ok",
  "db": "ok",
  "models": {
    "image": {
      "available": true,
      "name": "prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2",
      "error": null
    },
    "text": {
      "available": true,
      "name": "cybersectony/phishing-email-detection-distilbert_v2.4.1",
      "error": null
    }
  },
  "uptime": 3456.78,
  "version": "2.0.0"
}
```

---

## 🔧 Configuration

Edit `config.py` to customize:

```python
# Models (change these for fine-tuned versions)
IMAGE_MODEL_ID = "prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2"
TEXT_MODEL_ID = "cybersectony/phishing-email-detection-distilbert_v2.4.1"

# Fine-tuned paths (if using custom models)
FINETUNED_IMAGE_MODEL = ""  # e.g. "./fine_tuned/image_model"
FINETUNED_TEXT_MODEL = ""   # e.g. "./fine_tuned/text_model"

# Database
DB_URL = "sqlite:///./trustengine.db"

# API
API_PORT = 8001
RATE_LIMIT = "30/minute"

# Privacy
LOG_RAW_TEXT = False  # NEVER enable in production
LOG_RAW_IMAGES = False
```

---

## 🧪 Fine-Tuning

Train models on your own data:

### Image Fine-Tuning

```bash
# Training script
python fine_tuning/train_image_model.py

# Datasets used:
#   - prithivMLmods/AI-vs-Deepfake-vs-Real (HuggingFace)
#   - xhlulu/140k-real-and-fake-faces (Kaggle, optional)

# Output: ./fine_tuned/image_model
```

### Text Fine-Tuning

```bash
# Training script
python fine_tuning/train_text_model.py

# Datasets used:
#   - cybersectony/PhishingEmailDetectionv2.0 (HuggingFace)
#   - ealvaradob/phishing-dataset (HuggingFace)
#   - junioralive/india-spam-sms-classification (Kaggle)

# Output: ./fine_tuned/text_model
```

### Evaluation

```bash
python fine_tuning/eval.py
```

---

## 📊 Dataset Sources

### Image Datasets

| Name | Size | Source | Use |
|---|---|---|---|
| AI-vs-Deepfake-vs-Real | Balanced 3-class | HuggingFace | Primary |
| 140k Real & Fake Faces | 70k + 70k | Kaggle | Fine-tune |
| Deepfake-vs-Real-60K | 30k + 30k | HuggingFace | Augmentation |
| FaceForensics++ C23 | 7010 frames | HuggingFace | Evaluation |

### Text Datasets

| Name | Size | Source | Use |
|---|---|---|---|
| PhishingEmailDetectionv2.0 | ~20k emails | HuggingFace | Primary |
| ealvaradob/phishing-dataset | 800k URLs + SMS | HuggingFace | Augmentation |
| India Spam SMS | Real SMS | Kaggle | India-specific |
| PhiUSIIL URLs | 235k URLs | Kaggle | URL detection |

---

## 🚨 Production Checklist

- [ ] Set `WARM_MODELS_ON_STARTUP = True` (pre-load models on startup)
- [ ] Set `LOG_RAW_TEXT = False` (protect privacy)
- [ ] Use environment variables for secrets (`.env` file)
- [ ] Enable rate limiting (`RATE_LIMIT_PER_MINUTE = 30`)
- [ ] Set up proper CORS origins
- [ ] Enable HTTPS in reverse proxy (Nginx/Apache)
- [ ] Use multiple workers (`--workers 4+`)
- [ ] Monitor database size (cleanup old scans)
- [ ] Set up logging aggregation (CloudWatch/Datadog)
- [ ] Regular model updates (re-train quarterly)

---

## 📦 Dependencies

All pinned to exact versions for reproducibility:

```
fastapi==0.115.0          ← Web framework
uvicorn==0.32.0           ← ASGI server
torch==2.4.1              ← Deep learning
transformers==4.47.0      ← HuggingFace models
Pillow==10.4.0            ← Image processing
opencv-python-headless==4.11.0.86
numpy==1.26.4
sqlalchemy==2.0.35        ← Database ORM
slowapi==0.1.9            ← Rate limiting
datasets==3.1.0           ← HuggingFace datasets (fine-tuning)
scikit-learn==1.5.2       ← ML metrics
pytest==8.3.3             ← Testing
```

Install with: `pip install -r requirements.txt`

---

## 🐛 Testing

```bash
# Run tests
pytest tests/

# Test image endpoint
curl -X POST http://127.0.0.1:8001/api/v1/verify/image \
  -F "file=@test_image.jpg"

# Test text endpoint
curl -X POST http://127.0.0.1:8001/api/v1/verify/text \
  -H "Content-Type: application/json" \
  -d '{"text":"Click here to verify"}'
```

---

## 📝 Logging

Logs are written to console with timestamps:

```
2026-05-02 10:45:23 | INFO     | TrustEngine server ready.
2026-05-02 10:45:23 | INFO     | ✓ Image model loaded (SigLIP2)
2026-05-02 10:45:23 | INFO     | ✓ Text model loaded (DistilBERT v2.4.1)
```

Adjust log level in `start.sh`:
```bash
LOG_LEVEL=debug  # debug, info, warning, error
```

---

## 🔌 Environment Variables

Create `.env` file:

```bash
# API
API_PORT=8001
LOG_LEVEL=info

# Models
WARM_MODELS_ON_STARTUP=false
FINETUNED_IMAGE_MODEL=""
FINETUNED_TEXT_MODEL=""

# Database
DB_URL=sqlite:///./trustengine.db

# Privacy
LOG_RAW_TEXT=false
LOG_RAW_IMAGES=false

# Rate limiting
RATE_LIMIT_PER_MINUTE=30
```

---

## 💡 Performance Tips

### CPU Optimization
- Models use CPU by default (GPU auto-detected)
- Single worker for CPU (2+ workers = overhead)
- Image inference: ~300ms (batch to reduce)
- Text inference: ~80ms

### GPU Acceleration (CUDA)
```bash
# In config.py
DEVICE = "cuda"

# Install
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

### Batch Processing
```python
from models.image_model import predict_image

# Process multiple images
results = [predict_image(image_bytes) for image_bytes in image_list]
```

---

## 📞 Support

- Model issues? Check HuggingFace model cards
- Performance? Try GPU or batching
- Accuracy? Re-train on your domain data
- Privacy concerns? All raw data optional

---

## 📜 License

- SigLIP2: Apache 2.0 ✓ (commercial use allowed)
- DistilBERT: Apache 2.0 ✓ (commercial use allowed)
- TrustEngine: MIT

---

**Built with ❤️ for real-world deepfake & phishing detection.**

*Version 2.0.0 | Last updated: 2026-05-02*
