/*
 * Service worker: nạp api.js (nơi duy nhất gọi server) và chuyển tiếp message
 * từ content script / popup. Không giữ trạng thái — service worker MV3 có thể bị
 * dừng bất kỳ lúc nào, nên địa chỉ server được đọc lại từ storage mỗi request.
 */
importScripts("providers.js", "langs.js", "glossary-store.js", "api.js", "lookup.js", "voice-file.js");

const { createClient, createFileSource, handleMessage, normalizeServerUrl, DEFAULT_SERVER_URL } = self.VietsubApi;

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
  extensionId: chrome.runtime.id, // header X-Vietsub-Extension (D125)
  // phụ đề nạp tay (popup ghi `srt:<id>` khi bấm Áp dụng) đứng trước server local (D42)
  firstReadSources: [createFileSource({ getItem: async (key) => (await chrome.storage.local.get(key))[key] })],
});

// Tra từ (D110): kết quả lưu vào sổ từ `glossary:<src>-<tgt>` khi người dùng chọn lưu.
const lookups = self.VietsubLookup.createLookupHandler({
  client,
  store: self.VietsubGlossary.createGlossaryStore(chrome.storage.local),
  storage: chrome.storage.local,
});

// File giọng Việt nạp tay (add-voice-audio-file D197): content script không đọc được kho file của extension nên xin từng mảnh.
const voiceFiles = self.VietsubVoiceFile.createChunkHandler(self.VietsubVoiceFile.createVoiceStore({ storage: chrome.storage.local }));

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  (lookups.handle(msg) || voiceFiles.handle(msg) || handleMessage(client, msg)).then(sendResponse);
  return true; // phản hồi bất đồng bộ
});
