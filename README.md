# TrustEngine / DeepGuard

Chrome extension + FastAPI backend for Gmail and Instagram message/image trust scanning.

## What Is Included

- `TrustEngine_Extension/` - Chrome MV3 extension
- `backend/` - FastAPI API server with `/api/v1` endpoints
- SQLite scan/contact storage
- Text phishing model wrapper for `cybersectony/phishing-email-detection-distilbert_v2.4.1`
- Image model wrapper for `prithivMLmods/AI-vs-Deepfake-vs-Real-Siglip2`

## Backend Setup

Use Python 3.11 for the backend. The ML stack, especially TensorFlow, is not reliable on Python 3.13 yet.

```powershell
cd C:\Users\harsh\OneDrive\Desktop\EXTENSION\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run:

```powershell
uvicorn main:app --host 127.0.0.1 --port 8001
```

Health check:

```text
http://127.0.0.1:8001/api/v1/healthz
```

## Extension Setup

1. Open `chrome://extensions`.
2. Enable Developer mode.
3. Click Load unpacked.
4. Select:

```text
C:\Users\harsh\OneDrive\Desktop\EXTENSION\TrustEngine_Extension
```

The extension uses:

```javascript
http://127.0.0.1:8001/api/v1
```

Change this in `TrustEngine_Extension/config.js` for production.

## API

- `POST /api/v1/verify/text`
- `POST /api/v1/verify/image`
- `POST /api/v1/contacts/enroll`
- `GET /api/v1/contacts`
- `DELETE /api/v1/contacts/{id}`
- `GET /api/v1/scans?limit=10`
- `GET /api/v1/healthz`
- `GET /api/v1/view-contacts`

## Privacy

Raw message text and image bytes are not stored. The backend stores only score, status, label, model version, and signal metadata.
