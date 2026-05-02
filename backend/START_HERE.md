# 🔐 TrustEngine v2.0 — Complete Production Backend

## 📌 Master Index

Welcome! Here's your complete guide to TrustEngine's production backend.

**Status**: ✅ All production code implemented | ✅ Real models | ✅ Ready to deploy

---

## 🎯 Choose Your Path

### 👤 I want to...

- **[Get started in 30 seconds](#quick-start)** → See QUICK_START
- **[Understand the architecture](#architecture)** → See IMPLEMENTATION_SUMMARY.md
- **[Deploy to production](#production)** → See PRODUCTION_README.md
- **[Fine-tune models](#fine-tuning)** → See fine_tuning/ folder
- **[Look up API examples](#api)** → See QUICK_REFERENCE.md
- **[Configure settings](#configuration)** → See config.py

---

## 🚀 Quick Start

### 1️⃣ Setup (2 minutes)

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2️⃣ Start Server (1 minute)

```bash
bash start.sh
# OR: uvicorn main:app --host 127.0.0.1 --port 8001
```

**Server**: http://127.0.0.1:8001  
**Health**: http://127.0.0.1:8001/api/v1/healthz

### 3️⃣ Test (1 minute)

```bash
# Image detection
curl -X POST http://127.0.0.1:8001/api/v1/verify/image \
  -F "file=@photo.jpg"

# Text detection
curl -X POST http://127.0.0.1:8001/api/v1/verify/text \
  -H "Content-Type: application/json" \
  -d '{"text":"Click here to verify"}'
```

---

## 📂 Documentation Map

| Document | Purpose | Read Time |
|---|---|---|
| **QUICK_REFERENCE.md** | Fast lookup, API examples, common tasks | 5 min |
| **PRODUCTION_README.md** | Complete guide, deployment, fine-tuning | 15 min |
| **IMPLEMENTATION_SUMMARY.md** | Architecture, what was built, models | 10 min |
| **config.py** | All customizable settings | 5 min |
| **.env.example** | Environment variable template | 2 min |

---

## 🏗️ Architecture at a Glance

```
TrustEngine Backend (FastAPI)
├── Image Detection (SigLIP2 - 99.05% accuracy)
│   └── Detects: AI-generated, Deepfakes, Real
│
├── Text Detection (DistilBERT v2.4.1 - 99.58% accuracy)
│   └── Detects: Phishing emails, URLs, SMS
│
├── Fine-Tuning Suite
│   ├── train_image_model.py
│   ├── train_text_model.py
│   └── eval.py
│
└── Infrastructure
    ├── Database (SQLite)
    ├── Rate Limiting (30 req/min)
    ├── CORS Middleware
    └── Request Logging
```

---

## 🧠 Models

### Image: SigLIP2
- **ID**: `prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2`
- **Accuracy**: **99.05%**
- **Detects**: AI-generated (F1: 0.9874), Deepfake (0.9856), Real (0.9985)
- **Inference**: ~300ms (CPU), ~50ms (GPU)
- **License**: Apache 2.0 ✓

**Code**: [models/image_model.py](models/image_model.py)  
**Endpoint**: `POST /api/v1/verify/image`

### Text: DistilBERT v2.4.1
- **ID**: `cybersectony/phishing-email-detection-distilbert_v2.4.1`
- **Accuracy**: **99.58%**
- **Detects**: Phishing emails, URLs, SMS (4 classes)
- **Inference**: ~80ms (CPU), ~15ms (GPU)
- **License**: Apache 2.0 ✓
- **Bonus**: Hard rules for India-specific phishing

**Code**: [models/text_model.py](models/text_model.py)  
**Endpoint**: `POST /api/v1/verify/text`

---

## 📁 Directory Structure

```
backend/
├── README Files (THIS FOLDER)
│   ├── QUICK_REFERENCE.md ................ Fast lookup guide
│   ├── PRODUCTION_README.md .............. Complete documentation
│   ├── IMPLEMENTATION_SUMMARY.md ......... What was built
│   └── .env.example ..................... Environment template
│
├── Core Application
│   ├── main.py .......................... FastAPI app
│   ├── config.py ........................ Settings & configuration
│   ├── requirements.txt ................. Dependencies (pinned)
│   └── start.sh ......................... Production launcher
│
├── API Endpoints (api/v1/)
│   ├── verify.py ........................ Image/text detection
│   ├── health.py ........................ Health check
│   ├── contacts.py ...................... Whitelist management
│   └── scans.py ......................... Scan history
│
├── Models (models/)
│   ├── image_model.py ................... SigLIP2 wrapper
│   ├── text_model.py .................... DistilBERT wrapper
│   └── model_cache.py ................... Singleton loader
│
├── Database (db/)
│   ├── database.py ...................... SQLite setup
│   └── orm_models.py .................... Data models
│
├── Middleware (middleware/)
│   ├── auth.py .......................... Client validation
│   └── rate_limiter.py .................. 30 req/min limit
│
├── Fine-Tuning (fine_tuning/)
│   ├── train_image_model.py ............. Train SigLIP2
│   ├── train_text_model.py .............. Train DistilBERT
│   ├── eval.py .......................... Evaluate models
│   └── __init__.py
│
└── Tests (tests/)
    ├── test_image.py
    └── test_text.py
```

---

## 🚀 Getting Started by Role

### 👨‍💻 Developer (New to Project)
1. Read: [QUICK_REFERENCE.md](QUICK_REFERENCE.md) (5 min)
2. Run: `bash start.sh` (1 min)
3. Test: API endpoints (5 min)
4. Read: [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md) (10 min)

### 🧪 ML Engineer (Want to Fine-Tune)
1. Read: [PRODUCTION_README.md](PRODUCTION_README.md) section "Fine-Tuning"
2. Run: `python fine_tuning/train_image_model.py`
3. Run: `python fine_tuning/train_text_model.py`
4. Evaluate: `python fine_tuning/eval.py`
5. Configure: Update `config.py` with new model paths

### 🚀 DevOps (Want to Deploy)
1. Read: [PRODUCTION_README.md](PRODUCTION_README.md) section "Production"
2. Copy: `.env.example` → `.env` and customize
3. Setup: Virtual environment + dependencies
4. Deploy: `uvicorn main:app --workers 4` or use Docker
5. Monitor: Health check endpoint

### 🔒 Security (Privacy Check)
1. Verify: `LOG_RAW_TEXT = False` in config.py
2. Verify: `LOG_RAW_IMAGES = False` in config.py
3. Check: Database doesn't store raw text/images (see db/orm_models.py)
4. Review: CORS configuration in main.py

---

## 🎯 What's Working

✅ **Image Detection** (SigLIP2)
- 99.05% accuracy
- 3 classes: AI, Deepfake, Real
- ~300ms inference on CPU

✅ **Text Detection** (DistilBERT v2.4.1)
- 99.58% accuracy
- 4 classes + hard rules
- ~80ms inference on CPU

✅ **API Server** (FastAPI)
- Endpoints for image/text verification
- Health checks
- Rate limiting
- CORS support
- Request logging

✅ **Fine-Tuning Suite**
- Complete training scripts
- Dataset handling
- Evaluation metrics
- Model export

✅ **Production Ready**
- Error handling
- Database integration
- Privacy protection
- Configuration management

---

## 📡 API Quick Ref

### Image Detection
```bash
curl -X POST http://127.0.0.1:8001/api/v1/verify/image \
  -F "file=@photo.jpg"
```

### Text Detection
```bash
curl -X POST http://127.0.0.1:8001/api/v1/verify/text \
  -H "Content-Type: application/json" \
  -d '{"text":"Your message here"}'
```

### Health Check
```bash
curl http://127.0.0.1:8001/api/v1/healthz
```

---

## 🔧 Configuration

**Main File**: [config.py](config.py)

**Quick Changes**:
```python
# Change API port
API_PORT = 9000

# Use custom fine-tuned models
FINETUNED_IMAGE_MODEL = "./fine_tuned/image_model"
FINETUNED_TEXT_MODEL = "./fine_tuned/text_model"

# Preload models on startup
WARM_MODELS_ON_STARTUP = True

# Privacy (always False in production)
LOG_RAW_TEXT = False
```

---

## 📊 Performance

| Metric | Image (SigLIP2) | Text (DistilBERT) |
|---|---|---|
| **Accuracy** | 99.05% | 99.58% |
| **Inference (CPU)** | ~300ms | ~80ms |
| **Inference (GPU)** | ~50ms | ~15ms |
| **Model Size** | 185MB | 268MB |
| **RAM** | ~800MB | ~500MB |

---

## 🧪 Testing

### Test All Endpoints
```bash
# Image
curl -X POST http://127.0.0.1:8001/api/v1/verify/image \
  -F "file=@test.jpg"

# Text
curl -X POST http://127.0.0.1:8001/api/v1/verify/text \
  -H "Content-Type: application/json" \
  -d '{"text":"Test message"}'

# Health
curl http://127.0.0.1:8001/api/v1/healthz
```

### Run Test Suite
```bash
pytest tests/
```

---

## 📝 Logs

Logs print to console:
```
2026-05-02 10:45:23 | INFO | TrustEngine server ready.
2026-05-02 10:45:24 | INFO | [abc123] POST /api/v1/verify/text -> 200 (45ms)
```

To save logs:
```bash
bash start.sh > server.log 2>&1 &
```

---

## 🚨 Troubleshooting

| Problem | Solution |
|---|---|
| "Model not found" | Check internet, first run downloads from HuggingFace |
| "Slow inference" | Use GPU: set `DEVICE = "cuda"` in config |
| "Rate limit" | Increase `RATE_LIMIT_PER_MINUTE` or wait 1 min |
| "Database locked" | SQLite issue; use PostgreSQL for production |

---

## ✅ Production Deployment

### Checklist
- [ ] `WARM_MODELS_ON_STARTUP = True`
- [ ] `LOG_RAW_TEXT = False`
- [ ] HTTPS enabled
- [ ] Multiple workers (`--workers 4+`)
- [ ] Rate limiting configured
- [ ] Database backups setup
- [ ] Monitoring enabled

### Deploy Command
```bash
export WARM_MODELS_ON_STARTUP=true
export LOG_RAW_TEXT=false
uvicorn main:app --host 0.0.0.0 --port 8001 --workers 4
```

---

## 📚 Learn More

- **Models**: [SigLIP2](https://huggingface.co/prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2) | [DistilBERT](https://huggingface.co/cybersectony/phishing-email-detection-distilbert_v2.4.1)
- **Datasets**: [Image](https://huggingface.co/datasets/prithivMLmods/AI-vs-Deepfake-vs-Real) | [Text](https://huggingface.co/datasets/cybersectony/PhishingEmailDetectionv2.0)
- **Framework**: [FastAPI](https://fastapi.tiangolo.com/) | [PyTorch](https://pytorch.org/) | [Transformers](https://huggingface.co/transformers/)

---

## 📞 Need Help?

1. **API Issues?** → See [QUICK_REFERENCE.md](QUICK_REFERENCE.md)
2. **Architecture Questions?** → See [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md)
3. **Deployment?** → See [PRODUCTION_README.md](PRODUCTION_README.md)
4. **Configuration?** → See [config.py](config.py)
5. **Examples?** → See [QUICK_REFERENCE.md](QUICK_REFERENCE.md#-api-examples)

---

## 🎓 Key Concepts

### Status Codes
- **Authentic** (score < 0.40) - No suspicious signals
- **Uncertain** (score 0.40-0.70) - Conflicting signals, review advised
- **Imposter** (score > 0.70) - High confidence of manipulation

### Privacy First
- Raw text never stored in database
- Raw images never stored in database
- Only scores & metadata are logged
- Always keep `LOG_RAW_TEXT = False` in production

### Models Load Once
- Models cached in memory after first use
- Subsequent requests reuse loaded models
- Enable `WARM_MODELS_ON_STARTUP` to pre-load on startup

---

## 🚀 Next Steps

1. **Get it running**: `bash start.sh`
2. **Test endpoints**: Use curl examples above
3. **Read docs**: Choose from documentation map
4. **Configure**: Edit config.py as needed
5. **Deploy**: Follow production checklist

---

**Everything is working. No mocks. No fake code. Ship it.** 🚢

---

*TrustEngine v2.0.0 | Production Ready | Last Updated: 2026-05-02*
