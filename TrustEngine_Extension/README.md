# TrustEngine Extension

Chrome MV3 extension for TrustEngine / DeepGuard.

## Features

- Scan selected Gmail or Instagram text from the context menu
- Scan Gmail or Instagram images from the context menu
- Optional hover auto-scan for visible messages
- Popup shows backend status and the real last scan result from `chrome.storage.local`
- Dashboard button opens the FastAPI dashboard at `/api/v1/view-contacts`

## Backend

The extension reads the API URL from `config.js`:

```javascript
const API_BASE = "http://127.0.0.1:8001/api/v1";
```

## Load In Chrome

1. Open `chrome://extensions`.
2. Enable Developer mode.
3. Click Load unpacked.
4. Select this folder.

## Context Menus

- Select text, right click, choose `Scan selected message with TrustEngine`.
- Right click an image, choose `Scan image with TrustEngine`.
