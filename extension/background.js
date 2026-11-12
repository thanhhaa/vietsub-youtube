/*
 * Service worker: nạp api.js (nơi duy nhất gọi server) và chuyển tiếp message
 * từ content script / popup. Không giữ trạng thái — service worker MV3 có thể bị
 * dừng bất kỳ lúc nào, nên địa chỉ server được đọc lại từ storage mỗi request.
 */
importScripts("api.js");

const { createClient, handleMessage, normalizeServerUrl, DEFAULT_SERVER_URL } = self.VietsubApi;

async function getServerUrl() {
  const { serverUrl } = await chrome.storage.local.get("serverUrl");
  if (!serverUrl) return DEFAULT_SERVER_URL;
  try {
    return normalizeServerUrl(serverUrl);
  } catch (_) {
    return DEFAULT_SERVER_URL; // giá trị hỏng trong storage → dùng mặc định
  }
}

const client = createClient({
  fetch: (...args) => fetch(...args),
  getServerUrl,
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  handleMessage(client, msg).then(sendResponse);
  return true; // phản hồi bất đồng bộ
});
