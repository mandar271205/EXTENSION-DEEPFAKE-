const TRUSTENGINE_API_BASE = typeof API_BASE === "string" ? API_BASE : "http://127.0.0.1:8001/api/v1";
const STATUS_COLORS = {
  Authentic: "#16a34a",
  Uncertain: "#d97706",
  Imposter: "#dc2626",
  Offline: "#6b7280"
};

document.addEventListener("DOMContentLoaded", () => {
  updatePlatform();
  checkBackend();
  loadLastResult();
  wireAutoScanToggle();
  wireButtons();
});

async function checkBackend() {
  const dot = document.getElementById("status-dot");
  const text = document.getElementById("status-text");

  try {
    // /api/v1/healthz is served by app_nova.py
    const response = await fetch(`${TRUSTENGINE_API_BASE}/healthz`, { signal: AbortSignal.timeout(3000) });
    if (!response.ok) throw new Error("health check failed");
    const data = await response.json();
    dot.style.background = "#16a34a";
    text.innerText = `Online — ${data.version || "SecureVista"}`;
  } catch {
    dot.style.background = "#dc2626";
    text.innerText = "Offline";
  }
}

async function updatePlatform() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const tag = document.getElementById("platform-tag");
  const url = tab && tab.url ? tab.url : "";

  if (url.includes("instagram.com")) {
    tag.innerText = "Instagram";
    tag.style.color = "#f472b6";
  } else if (url.includes("mail.google.com")) {
    tag.innerText = "Gmail";
    tag.style.color = "#f59e0b";
  } else {
    tag.innerText = "Unsupported";
    tag.style.color = "#94a3b8";
  }
}

function loadLastResult() {
  chrome.storage.local.get(["lastResult", "lastScanTime"], ({ lastResult, lastScanTime }) => {
    const statusEl = document.getElementById("last-status");
    const scoreEl = document.getElementById("last-score");
    const labelEl = document.getElementById("last-label");

    if (!lastResult) {
      statusEl.innerText = "No scan yet";
      scoreEl.innerText = "";
      labelEl.innerText = "Run a text or image scan from Gmail or Instagram.";
      return;
    }

    statusEl.innerText = lastResult.status || "Unknown";
    statusEl.style.color = STATUS_COLORS[lastResult.status] || "#94a3b8";
    scoreEl.innerText = `${Math.round((Number(lastResult.score) || 0) * 100)}% confidence`;
    labelEl.innerText = lastResult.label || "";

    if (lastScanTime) {
      document.getElementById("last-time").innerText = new Date(lastScanTime).toLocaleString();
    }
  });
}

function wireAutoScanToggle() {
  const toggle = document.getElementById("auto-scan-toggle");
  chrome.storage.local.get(["hoverScanEnabled"], ({ hoverScanEnabled }) => {
    toggle.checked = Boolean(hoverScanEnabled);
  });

  toggle.addEventListener("change", () => {
    chrome.storage.local.set({ hoverScanEnabled: toggle.checked });
    chrome.tabs.query({ active: true, currentWindow: true }, ([tab]) => {
      if (tab && tab.id) {
        chrome.tabs.sendMessage(tab.id, { type: "TOGGLE_HOVER", enabled: toggle.checked });
      }
    });
  });
}

function wireButtons() {
  // Open SecureVista Pro dashboard (React frontend on port 5173)
  document.getElementById("btn-dashboard").onclick = () => {
    chrome.tabs.create({ url: "http://localhost:5173" });
  };

  document.getElementById("btn-clear").onclick = () => {
    chrome.storage.local.remove(["lastResult", "lastScanTime"], loadLastResult);
  };
}
