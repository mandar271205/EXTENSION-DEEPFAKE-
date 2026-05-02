// ── TrustEngine Content Script ────────────────────────────────────────────────
// Wrapped in an IIFE so we can use `return` to bail out early in sandboxed
// frames (e.g. Gmail sub-frames, Instagram DM iframes) without throwing an
// uncaught exception that would invalidate the extension context.
(function () {
  "use strict";

  // ── Guard: exit silently if chrome APIs are unavailable in this frame ────────
  if (typeof chrome === "undefined" || !chrome.runtime || !chrome.storage) {
    return; // silent — no listeners, no crash
  }

  // API_BASE is injected by config.js (loaded before this script).
  // Falls back to port 8001 which matches backend/config.py API_PORT default.
  const TRUSTENGINE_API_BASE =
    typeof API_BASE === "string" ? API_BASE : "http://127.0.0.1:8001/api/v1";

  let hoverScanEnabled = false;
  let hoverScanActive  = false;
  let hoverTimer       = null;
  let lastHoverText    = "";

  // Keep the last selected text before right-click clears the selection
  let lastSelectedText = "";
  document.addEventListener("mousedown", (e) => {
    if (e.button === 2) {
      // Right-click: capture selection BEFORE it gets cleared by the menu
      const sel = window.getSelection ? window.getSelection().toString().trim() : "";
      if (sel) lastSelectedText = sel;
    }
  }, true);

  // ── Safe wrapper: returns false if the extension was reloaded mid-session ────
  function isChromeAlive() {
    try {
      return !!(chrome && chrome.runtime && chrome.runtime.id);
    } catch {
      return false;
    }
  }

  function detectPlatform() {
    if (location.hostname.includes("instagram.com")) return "instagram";
    if (location.hostname.includes("mail.google.com")) return "gmail";
    return "unknown";
  }

  function getMessageText(target) {
    if (!target) return null;

    const igBubble = target.closest(
      "div[role='listitem'] div._aacl, ._ao3e, div[data-testid='message-text'], div[dir='auto']"
    );
    if (igBubble && location.hostname.includes("instagram.com")) {
      return cleanText(igBubble.innerText);
    }

    const gmailBubble = target.closest("div.adn, div.gs, div.nH, .ii.gt, .a3s.aiL");
    if (gmailBubble && location.hostname.includes("mail.google.com")) {
      const bodyEl = gmailBubble.querySelector("div.a3s, .ii.gt, .adP");
      return cleanText((bodyEl || gmailBubble).innerText);
    }

    return null;
  }

  function cleanText(value) {
    return (value || "").replace(/\s+/g, " ").trim();
  }

  function getClientId() {
    return new Promise((resolve) => {
      if (!isChromeAlive()) { resolve("anonymous"); return; }
      try {
        chrome.storage.local.get(["clientId"], ({ clientId }) => {
          if (chrome.runtime.lastError) { resolve("anonymous"); return; }
          if (clientId) { resolve(clientId); return; }
          const nextId = crypto.randomUUID
            ? crypto.randomUUID()
            : `client-${Date.now()}-${Math.random()}`;
          chrome.storage.local.set({ clientId: nextId }, () => resolve(nextId));
        });
      } catch {
        resolve("anonymous");
      }
    });
  }

  // ── Result Panel ─────────────────────────────────────────────────────────────
  // A persistent floating panel that stays until dismissed, so results aren't missed.
  let activePanel = null;

  function removePanel() {
    if (activePanel) {
      activePanel.style.opacity = "0";
      activePanel.style.transform = "translateY(-8px)";
      setTimeout(() => { if (activePanel) { activePanel.remove(); activePanel = null; } }, 280);
    }
  }

  function showPanel(result, anchor) {
    removePanel();

    const STATUS_CONFIG = {
      Scanning:  { icon: "⟳", bg: "linear-gradient(135deg,#1e40af,#2563eb)", border: "#3b82f6" },
      Authentic: { icon: "✔", bg: "linear-gradient(135deg,#14532d,#16a34a)", border: "#22c55e" },
      Uncertain: { icon: "⚠", bg: "linear-gradient(135deg,#78350f,#d97706)", border: "#f59e0b" },
      Imposter:  { icon: "✖", bg: "linear-gradient(135deg,#7f1d1d,#dc2626)", border: "#ef4444" },
      Offline:   { icon: "⚡", bg: "linear-gradient(135deg,#1e293b,#475569)", border: "#64748b" },
    };

    const cfg   = STATUS_CONFIG[result.status] || STATUS_CONFIG.Offline;
    const score = Math.round((Number(result.score) || 0) * 100);
    const isScanning = result.status === "Scanning";

    const panel = document.createElement("div");
    panel.id = "te-panel";
    panel.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px">
        <span style="font:700 11px/1 system-ui;letter-spacing:.08em;opacity:.7;text-transform:uppercase">TrustEngine</span>
        ${isScanning ? "" : `<button id="te-close" style="background:rgba(255,255,255,.15);border:none;color:#fff;cursor:pointer;border-radius:50%;width:20px;height:20px;font:700 13px/20px system-ui;padding:0;line-height:20px;text-align:center">×</button>`}
      </div>
      <div style="display:flex;align-items:center;gap:10px">
        <span style="font:700 26px/1 system-ui">${cfg.icon}</span>
        <div>
          <div style="font:700 15px/1.2 system-ui">${result.status}${isScanning ? "…" : ` · ${score}%`}</div>
          <div style="font:400 12px/1.4 system-ui;opacity:.85;margin-top:3px;max-width:230px">${result.label || ""}</div>
        </div>
      </div>
      ${result.signals && result.signals.rule_triggers && result.signals.rule_triggers.length
        ? `<div style="margin-top:8px;padding:5px 8px;background:rgba(0,0,0,.25);border-radius:5px;font:500 11px/1.5 system-ui">
            🚩 ${result.signals.rule_triggers.slice(0,2).join(" · ")}
           </div>`
        : ""}
    `;

    // Position: try to anchor near the element, else top-right
    let top = 16, right = 16, left = "auto";
    if (anchor && anchor.getBoundingClientRect) {
      const r = anchor.getBoundingClientRect();
      top  = Math.max(12, r.bottom + 10);
      left = Math.min(window.innerWidth - 300, Math.max(12, r.left)) + "px";
      right = "auto";
    }

    panel.style.cssText = `
      position: fixed;
      top: ${top}px;
      ${right !== "auto" ? `right:${right}px` : `left:${left}`};
      width: 280px;
      z-index: 2147483647;
      background: ${cfg.bg};
      border: 1.5px solid ${cfg.border};
      color: #fff;
      padding: 12px 14px;
      border-radius: 12px;
      font-family: system-ui, sans-serif;
      box-shadow: 0 16px 40px rgba(0,0,0,.5), 0 0 0 1px rgba(255,255,255,.08);
      opacity: 0;
      transform: translateY(-8px);
      transition: opacity .25s, transform .25s;
      pointer-events: ${isScanning ? "none" : "auto"};
    `;

    document.body.appendChild(panel);
    activePanel = panel;

    // Animate in
    requestAnimationFrame(() => {
      panel.style.opacity = "1";
      panel.style.transform = "translateY(0)";
    });

    // Spinning animation for scanning icon
    if (isScanning) {
      const iconEl = panel.querySelector("span[style*='26px']");
      if (iconEl) {
        iconEl.style.display = "inline-block";
        iconEl.style.animation = "te-spin 1s linear infinite";
        if (!document.getElementById("te-style")) {
          const s = document.createElement("style");
          s.id = "te-style";
          s.textContent = "@keyframes te-spin{to{transform:rotate(360deg)}}";
          document.head.appendChild(s);
        }
      }
      // Auto-dismiss scanning state after 15s if stuck
      setTimeout(() => {
        if (activePanel === panel) removePanel();
      }, 15000);
    } else {
      // Auto-dismiss after 8s; close button also works
      const closeBtn = panel.querySelector("#te-close");
      if (closeBtn) closeBtn.onclick = removePanel;
      setTimeout(() => {
        if (activePanel === panel) removePanel();
      }, 8000);
    }
  }

  // ── Scan Text ─────────────────────────────────────────────────────────────────
  async function scanText(text, anchor) {
    const normalized = cleanText(text);
    if (!normalized || normalized.length < 3) {
      showPanel({ status: "Offline", score: 0, label: "No text selected — select some text first, then right-click › Scan.", signals: {} }, null);
      return null;
    }

    showPanel({ status: "Scanning", score: 0, label: `Analysing ${normalized.length} characters…`, signals: {} }, anchor);

    try {
      const clientId = await getClientId();
      const controller = new AbortController();
      const tid = setTimeout(() => controller.abort(), 10000);

      const response = await fetch(`${TRUSTENGINE_API_BASE}/verify/text`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Client-Id": clientId
        },
        body: JSON.stringify({
          text: normalized,
          platform: detectPlatform(),
          context: { url: location.href }
        }),
        signal: controller.signal
      });
      clearTimeout(tid);

      let result;
      try { result = await response.json(); }
      catch { result = { detail: "Invalid JSON from server" }; }

      if (!response.ok) {
        console.warn(`[TrustEngine] verify/text ${response.status}:`, result);
        const detail = result?.detail;
        const msg = Array.isArray(detail)
          ? detail.map((e) => e.msg || String(e)).join("; ")
          : detail ? String(detail) : `Server error ${response.status}`;
        const fallback = offlineResult(msg);
        safeStorageSet({ lastResult: fallback, lastScanTime: Date.now() });
        showPanel(fallback, anchor);
        return fallback;
      }

      safeStorageSet({ lastResult: result, lastScanTime: Date.now() });
      showPanel(result, anchor);
      return result;

    } catch (err) {
      const msg = err.name === "AbortError"
        ? "Request timed out — is the backend running?"
        : "Backend unavailable — start the TrustEngine server";
      console.warn("[TrustEngine] scan error:", err);
      const fallback = offlineResult(msg);
      safeStorageSet({ lastResult: fallback, lastScanTime: Date.now() });
      showPanel(fallback, null);
      return fallback;
    }
  }

  // ── Scan Image ────────────────────────────────────────────────────────────────
  async function scanImageUrl(imageUrl, anchor) {
    if (!imageUrl) return null;

    showPanel({ status: "Scanning", score: 0, label: "Fetching and analysing image…", signals: {} }, anchor);

    try {
      const blob = await fetch(imageUrl).then((r) => r.blob());
      const form = new FormData();
      form.append("file", blob, "image.jpg");

      const clientId = await getClientId();
      const response = await fetch(`${TRUSTENGINE_API_BASE}/verify/image`, {
        method: "POST",
        headers: { "X-Client-Id": clientId },
        body: form
      });

      let result;
      try { result = await response.json(); }
      catch { result = { detail: "Invalid JSON from server" }; }

      if (!response.ok) {
        console.warn(`[TrustEngine] verify/image ${response.status}:`, result);
        const fallback = offlineResult(result?.detail || `Server error ${response.status}`);
        safeStorageSet({ lastResult: fallback, lastScanTime: Date.now() });
        showPanel(fallback, anchor);
        return fallback;
      }

      safeStorageSet({ lastResult: result, lastScanTime: Date.now() });
      showPanel(result, anchor);
      return result;

    } catch (err) {
      console.warn("[TrustEngine] image scan error:", err);
      const fallback = offlineResult("Backend unavailable");
      safeStorageSet({ lastResult: fallback, lastScanTime: Date.now() });
      showPanel(fallback, null);
      return fallback;
    }
  }

  // ── Helpers ───────────────────────────────────────────────────────────────────
  function safeStorageSet(data) {
    if (!isChromeAlive()) return;
    try { chrome.storage.local.set(data); } catch { /* extension reloaded */ }
  }

  function offlineResult(label) {
    return { status: "Offline", score: 0, label, signals: {}, model_version: "extension-fallback" };
  }

  // ── Hover scan ────────────────────────────────────────────────────────────────
  function enableHoverScan() {
    if (hoverScanActive) return;
    hoverScanActive = true;
    document.addEventListener("mouseover", onHoverScan, true);
  }

  function disableHoverScan() {
    hoverScanActive = false;
    clearTimeout(hoverTimer);
    document.removeEventListener("mouseover", onHoverScan, true);
  }

  function onHoverScan(event) {
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => {
      if (!isChromeAlive()) { disableHoverScan(); return; }
      const text = getMessageText(event.target);
      if (!text || text.length < 10 || text === lastHoverText) return;
      lastHoverText = text;
      scanText(text, event.target);
    }, 900);
  }

  // ── Init ──────────────────────────────────────────────────────────────────────
  if (!isChromeAlive()) return;

  try {
    chrome.storage.local.get(["hoverScanEnabled"], (data) => {
      if (chrome.runtime.lastError) return;
      hoverScanEnabled = Boolean(data.hoverScanEnabled);
      if (hoverScanEnabled) enableHoverScan();
    });
  } catch { /* extension reloaded before init */ }

  chrome.runtime.onMessage.addListener((message) => {
    if (!isChromeAlive()) return false;

    if (message.type === "TOGGLE_HOVER") {
      hoverScanEnabled = Boolean(message.enabled);
      safeStorageSet({ hoverScanEnabled });
      if (hoverScanEnabled) enableHoverScan();
      else disableHoverScan();
      return false;
    }

    if (message.type === "SCAN_TEXT") {
      // Prefer the text passed by background.js (from context menu selectionText),
      // then fall back to whatever was selected just before right-click.
      const text = message.text
        || window.getSelection().toString().trim()
        || lastSelectedText;
      scanText(text, null);
      return false;
    }

    if (message.type === "SCAN_IMAGE") {
      scanImageUrl(message.src, null);
      return false;
    }

    return false;
  });

})(); // end IIFE
