chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "scan_message",
      title: "Scan selected message with TrustEngine",
      contexts: ["selection"]
    });

    chrome.contextMenus.create({
      id: "scan_image",
      title: "Scan image with TrustEngine",
      contexts: ["image"]
    });
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (!tab || !tab.id) return;

  if (info.menuItemId === "scan_message") {
    chrome.tabs.sendMessage(tab.id, {
      type: "SCAN_TEXT",
      text: info.selectionText || ""
    });
  }

  if (info.menuItemId === "scan_image") {
    chrome.tabs.sendMessage(tab.id, {
      type: "SCAN_IMAGE",
      src: info.srcUrl || ""
    });
  }
});
