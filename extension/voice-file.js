/*
 * File giọng Việt nạp tay (add-voice-audio-file D188, D196, D197): đọc và kiểm file, lưu trên máy, chuyển sang trang.
 *
 * - `readVoiceFile(file)`: đọc tag `VIETSUB` và thời lượng của file Ogg Opus. Chỉ đọc phần đầu và phần cuối file.
 * - `createVoiceStore(deps)`: nơi DUY NHẤT của extension dùng IndexedDB (manifest.test.js kiểm). Kho `voice` có mục
 *   `draft` (một bản nháp duy nhất, như `srtDraft`) và `video:<id>` (file đã áp dụng).
 *   `chrome.storage.local["voice:<id>"]` chỉ giữ `{name, sentences, duration, savedAt}`, để content script nghe
 *   `storage.onChanged`.
 * - `createChunkHandler(store)`: phía service worker, trả từng mảnh của file cho message `getVoiceFileChunk`.
 * - `receiveVoiceFile(deps)`: phía content script, xin từng mảnh rồi ghép lại thành `Blob`.
 *
 * Content script chạy trong origin của YouTube, nên ở đó chỉ được dùng `receiveVoiceFile`, không tạo kho.
 *
 * Script thường (không module): background nạp bằng `importScripts`, popup bằng thẻ <script>, unit test bằng `require`.
 */
(function (root) {
  "use strict";

  const TRACK_VERSION = 1; // `TRACK_VERSION` của server/vietsub/voice_track.py
  const MIME = "audio/ogg";
  const CHUNK_BYTES = 4 * 1024 * 1024;
  const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;

  /** Lỗi có `code` để nơi gọi phân biệt; `message` là câu hiện cho người dùng. */
  class VoiceFileError extends Error {
    constructor(code, message) {
      super(message);
      this.name = "VoiceFileError";
      this.code = code;
    }
  }

  const notVietsub = () => new VoiceFileError("not_vietsub", "Đây không phải file giọng do vietsub tạo.");
  const corrupt = () => new VoiceFileError("corrupt", "File giọng bị hỏng hoặc tải chưa xong: hãy tải lại từ dashboard.");
  const otherVersion = () =>
    new VoiceFileError("version", "File giọng do một phiên bản vietsub khác tạo: cập nhật extension và server, rồi tạo lại file.");
  const otherVideo = (id) => new VoiceFileError("video_mismatch", `File này thuộc video ${id}, không phải video đang mở.`);

  // ------------------------------------------------------------------ đọc Ogg

  const PAGE_HEADER = 27;
  const MAX_PAGE = PAGE_HEADER + 255 + 255 * 255;
  const FLAG_CONTINUED = 1;
  const FLAG_EOS = 4;
  const OPUS_RATE = 48000; // granule của Opus luôn tính ở 48 kHz
  const HEAD_BYTES = 64 * 1024;
  /** Tag dài hơn chừng này thì chắc chắn không phải của vietsub (950 câu chỉ mất 19 KB), vd. nhạc kèm ảnh bìa lớn. */
  const MAX_HEAD_BYTES = 4 * 1024 * 1024;

  const viewOf = (bytes) => new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);

  function startsWith(bytes, text, at = 0) {
    if (at + text.length > bytes.length) return false;
    for (let i = 0; i < text.length; i++) if (bytes[at + i] !== text.charCodeAt(i)) return false;
    return true;
  }

  /** Trang Ogg bắt đầu ở `at` → `{flags, granule, serial, laces, body, end}`; thiếu byte → `null`; không phải trang → ném. */
  function readPage(bytes, at) {
    const left = bytes.length - at;
    if (!startsWith(bytes, "OggS".slice(0, Math.max(0, left)), at)) throw corrupt();
    if (left < PAGE_HEADER) return null;
    if (bytes[at + 4] !== 0) throw corrupt();
    const count = bytes[at + 26];
    const body = at + PAGE_HEADER + count;
    if (body > bytes.length) return null;
    const laces = bytes.subarray(at + PAGE_HEADER, body);
    const end = laces.reduce((sum, n) => sum + n, body);
    if (end > bytes.length) return null;
    const view = viewOf(bytes);
    return { flags: bytes[at + 5], granule: Number(view.getBigInt64(at + 6, true)), serial: view.getUint32(at + 14, true), laces, body, end };
  }

  function concat(parts) {
    const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
    let at = 0;
    for (const p of parts) {
      out.set(p, at);
      at += p.length;
    }
    return out;
  }

  /**
   * Hai gói đầu của luồng (`OpusHead`, `OpusTags`), ghép qua nhiều trang nếu cần.
   * `null` khi `bytes` (phần đầu file) chưa chứa hết hai gói.
   */
  function readHeaderPackets(bytes) {
    const packets = [];
    let parts = []; // phần của gói chưa hết
    let open = false; // gói cuối của trang trước còn tiếp ở trang sau
    let serial = null;
    let at = 0;
    while (packets.length < 2) {
      const page = at < bytes.length ? readPage(bytes, at) : null;
      if (!page) return null;
      at = page.end;
      if (serial === null) serial = page.serial;
      if (page.serial !== serial) continue; // luồng khác nằm xen kẽ
      if (open !== !!(page.flags & FLAG_CONTINUED)) throw corrupt(); // mất trang
      let pos = page.body;
      for (const lace of page.laces) {
        parts.push(bytes.subarray(pos, pos + lace));
        pos += lace;
        open = lace === 255;
        if (open) continue;
        packets.push(concat(parts));
        parts = [];
        if (packets.length === 1 && !startsWith(packets[0], "OpusHead")) throw notVietsub(); // Vorbis, FLAC, Theora…
      }
    }
    return { head: packets[0], tags: packets[1], serial };
  }

  /** Giá trị của tag `VIETSUB` trong gói `OpusTags`. */
  function vietsubTag(packet) {
    if (!startsWith(packet, "OpusTags")) throw corrupt();
    const view = viewOf(packet);
    let at = 8;
    const length = () => {
      if (at + 4 > packet.length) throw corrupt();
      const n = view.getUint32(at, true);
      at += 4;
      return n;
    };
    const take = () => {
      const n = length();
      if (n > packet.length - at) throw corrupt();
      at += n;
      return packet.subarray(at - n, at);
    };
    take(); // tên bộ mã hoá
    // mỗi vòng đọc ít nhất 4 byte, nên số tag sai cũng chỉ chạy tới hết gói
    for (let left = length(); left > 0; left--) {
      const tag = take();
      const name = new TextDecoder().decode(tag.subarray(0, 8));
      if (name.toUpperCase() !== "VIETSUB=") continue;
      try {
        return new TextDecoder("utf-8", { fatal: true }).decode(tag.subarray(8));
      } catch (_) {
        throw corrupt();
      }
    }
    throw notVietsub();
  }

  /** Nội dung tag → `{videoId, segments}`; mốc câu phải tăng dần và không chồng nhau. */
  function parseTag(text) {
    let data;
    try {
      data = JSON.parse(text);
    } catch (_) {
      throw corrupt();
    }
    if (!data || typeof data !== "object" || Array.isArray(data)) throw corrupt();
    if (data.v !== TRACK_VERSION) throw otherVersion();
    const { video_id: videoId, segments } = data;
    if (typeof videoId !== "string" || !VIDEO_ID_RE.test(videoId)) throw corrupt();
    if (!Array.isArray(segments) || !segments.length) throw corrupt();
    let last = 0;
    for (const seg of segments) {
      if (!Array.isArray(seg) || seg.length !== 3) throw corrupt();
      const [sid, start, end] = seg;
      const ok = Number.isInteger(sid) && sid >= 0 && Number.isFinite(start) && Number.isFinite(end) && start >= last && end >= start;
      if (!ok) throw corrupt();
      last = end;
    }
    return { videoId, segments };
  }

  /**
   * Granule của trang cuối. File tải thiếu thì trang cuối bị cắt, hoặc không có cờ kết thúc luồng.
   * `bytes` là phần cuối file, đủ dài để chứa trọn một trang.
   */
  function lastGranule(bytes, serial) {
    for (let at = bytes.length - PAGE_HEADER; at >= 0; at--) {
      if (!startsWith(bytes, "OggS", at) || bytes[at + 4] !== 0) continue;
      const page = readPage(bytes, at);
      if (!page || page.end !== bytes.length) continue; // chữ "OggS" tình cờ có trong âm thanh
      if (page.serial !== serial || !(page.flags & FLAG_EOS)) break;
      return page.granule;
    }
    throw corrupt();
  }

  /**
   * Đọc và kiểm một file giọng. Chỉ ném `VoiceFileError`: `not_vietsub`, `corrupt`, `version`, `video_mismatch` (khi có
   * `videoId` mà file thuộc video khác), `unreadable`.
   * @param {Blob} file
   * @param {string} [videoId]
   * @returns {Promise<{videoId: string, segments: Array<[number, number, number]>, duration: number}>}
   */
  async function readVoiceFile(file, videoId) {
    const read = async (from, to) => {
      try {
        return new Uint8Array(await file.slice(from, to).arrayBuffer());
      } catch (_) {
        throw new VoiceFileError("unreadable", "Không đọc được file: file có thể đã bị xoá hoặc đổi chỗ.");
      }
    };
    let packets = null;
    for (let size = HEAD_BYTES; !packets; size *= 4) {
      const bytes = await read(0, Math.min(size, file.size));
      if (bytes.length >= 4 && !startsWith(bytes, "OggS")) throw notVietsub();
      packets = readHeaderPackets(bytes);
      if (packets) break;
      if (size >= file.size) throw corrupt();
      if (size >= MAX_HEAD_BYTES) throw notVietsub();
    }
    const { head, tags, serial } = packets;
    const info = parseTag(vietsubTag(tags));
    if (videoId !== undefined && info.videoId !== videoId) throw otherVideo(info.videoId);
    if (head.length < 19) throw corrupt();
    const preSkip = viewOf(head).getUint16(10, true);
    const granule = lastGranule(await read(Math.max(0, file.size - MAX_PAGE), file.size), serial);
    const duration = (granule - preSkip) / OPUS_RATE;
    if (!(duration > 0)) throw corrupt();
    return { ...info, duration };
  }

  // ------------------------------------------------------------------ kho lưu (D196)

  const DB_NAME = "vietsub-voice";
  const STORE_NAME = "voice";
  const DRAFT = "draft";
  const slotOf = (videoId) => `video:${videoId}`;
  const metaName = (videoId) => `voice:${videoId}`;

  function checkVideoId(videoId) {
    if (typeof videoId !== "string" || !VIDEO_ID_RE.test(videoId)) {
      throw new VoiceFileError("invalid", `ID video không hợp lệ: ${String(videoId)}`);
    }
  }

  /** Lỗi khi ghi file → câu cho người dùng. */
  function saveErrorText(err) {
    if (err instanceof VoiceFileError) return err.message;
    const text = String((err && err.message) || err);
    if ((err && err.name === "QuotaExceededError") || /quota/i.test(text)) return "Máy không đủ chỗ lưu, hãy giải phóng dung lượng ổ đĩa rồi thử lại.";
    return `Không lưu được: ${text}`;
  }

  /**
   * Kho file giọng. Mỗi thao tác mở kho rồi đóng lại, vì service worker có thể bị dừng bất kỳ lúc nào.
   * @param {{storage: {get: Function, set: Function, remove: Function}, idb?: IDBFactory, now?: () => number}} deps
   *   `storage` là `chrome.storage.local`.
   */
  function createVoiceStore(deps) {
    const { storage } = deps;
    const idb = deps.idb || root.indexedDB;
    const now = deps.now || Date.now;

    function open() {
      return new Promise((resolve, reject) => {
        const req = idb.open(DB_NAME, 1);
        req.onupgradeneeded = () => req.result.createObjectStore(STORE_NAME);
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error);
      });
    }

    /**
     * Chạy `run(objectStore)` trong một giao dịch. Chỉ xong khi giao dịch đã `complete`: hết chỗ có thể chỉ lộ ra lúc
     * chốt giao dịch, sau khi lệnh ghi đã báo thành công.
     */
    async function transact(mode, run) {
      const db = await open();
      try {
        return await new Promise((resolve, reject) => {
          const tx = db.transaction(STORE_NAME, mode);
          const req = run(tx.objectStore(STORE_NAME));
          tx.oncomplete = () => resolve(req.result);
          tx.onabort = tx.onerror = () => reject(tx.error || req.error || new Error("giao dịch bị huỷ"));
        });
      } finally {
        db.close();
      }
    }

    const read = (slot) => transact("readonly", (s) => s.get(slot));
    const write = (slot, record) => transact("readwrite", (s) => s.put(record, slot));
    const erase = (slot) => transact("readwrite", (s) => s.delete(slot));

    /** Phần hiện trong popup: không kèm nội dung file. */
    const summary = ({ videoId, name, segments, duration, savedAt }) => ({ videoId, name, sentences: segments.length, duration, savedAt });

    return {
      /** Bản nháp, có thể của video khác; `null` khi không có. */
      async getDraft() {
        const record = await read(DRAFT);
        return record ? summary(record) : null;
      },

      /** Lưu file đã qua `readVoiceFile` làm bản nháp, thay bản nháp cũ. */
      async saveDraft(file, info) {
        const record = { ...info, name: file.name, blob: file.slice(0, file.size, MIME), savedAt: now() };
        await write(DRAFT, record);
        return summary(record);
      },

      clearDraft: () => erase(DRAFT),

      /** `{name, sentences, duration, savedAt}` của file đang dùng, hoặc `null`. */
      async getApplied(videoId) {
        checkVideoId(videoId);
        return (await storage.get(metaName(videoId)))[metaName(videoId)] || null;
      },

      /**
       * Đưa bản nháp `draft` vào dùng: file trước, `voice:<id>` sau, nên content script được báo khi file đã đọc được.
       * Lỗi ở bước nào thì file cũ, `voice:<id>` cũ và bản nháp cũng còn nguyên.
       */
      async applyDraft(draft) {
        checkVideoId(draft.videoId);
        const record = await read(DRAFT);
        if (!record || record.videoId !== draft.videoId || record.savedAt !== draft.savedAt) {
          throw new VoiceFileError("draft_missing", "File đã chọn không còn, hãy chọn lại.");
        }
        const slot = slotOf(draft.videoId);
        const previous = await read(slot);
        const savedAt = now();
        await write(slot, { ...record, savedAt });
        const meta = { name: record.name, sentences: record.segments.length, duration: record.duration, savedAt };
        try {
          await storage.set({ [metaName(draft.videoId)]: meta });
        } catch (err) {
          // trả file cũ về chỗ; việc này cũng lỗi thì vẫn báo lỗi gốc
          await (previous ? write(slot, previous) : erase(slot)).catch(() => {});
          throw err;
        }
        await erase(DRAFT).catch(() => {}); // còn sót nháp thì chỉ hiện lại ở lần mở popup sau
        return meta;
      },

      /** Gỡ file đang dùng: `voice:<id>` trước, để không lúc nào `voice:<id>` trỏ tới file đã xoá. */
      async remove(videoId) {
        checkVideoId(videoId);
        await storage.remove(metaName(videoId));
        await erase(slotOf(videoId)).catch(() => {}); // sót file thì không ai đọc tới, lần áp dụng sau ghi đè
      },

      /** Bản ghi đầy đủ `{videoId, name, blob, segments, duration, savedAt}` của file đang dùng, hoặc `undefined`. */
      async getFile(videoId) {
        checkVideoId(videoId);
        return read(slotOf(videoId));
      },
    };
  }

  // ------------------------------------------------------------------ chuyển mảnh (D197)

  const MISSING = "File giọng không còn trên máy này: mở popup và nạp lại file.";
  const CHANGED = "File giọng vừa được thay bằng file khác.";

  /** Đổi từng đoạn 32 KB: truyền cả mảnh 4 MB vào một lời gọi hàm thì tràn stack. */
  function toBase64(bytes) {
    const STEP = 0x8000;
    const parts = [];
    for (let i = 0; i < bytes.length; i += STEP) parts.push(String.fromCharCode.apply(null, bytes.subarray(i, i + STEP)));
    return root.btoa(parts.join(""));
  }

  function fromBase64(text) {
    const raw = root.atob(text);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    return bytes;
  }

  /**
   * Phía service worker: `{type: "getVoiceFileChunk", videoId, offset}` →
   * `{ok: true, result: {videoId, offset, size, savedAt, duration, segments, data}}`, `data` là base64 của tối đa 4 MB.
   * Lỗi: `{ok: false, error: {kind: "voice_file", code, message}}`, `code` là `voice_file_missing` (chưa nạp hoặc Chrome
   * đã dọn), `voice_file_unreadable` hoặc `invalid`.
   */
  function createChunkHandler(store, { chunkBytes = CHUNK_BYTES } = {}) {
    async function chunk({ videoId, offset }) {
      const record = await store.getFile(videoId);
      if (!record) throw new VoiceFileError("voice_file_missing", MISSING);
      const { blob, segments, duration, savedAt } = record;
      if (!Number.isInteger(offset) || offset < 0 || offset >= blob.size) {
        throw new VoiceFileError("invalid", `Vị trí trong file giọng không hợp lệ: ${String(offset)}`);
      }
      const bytes = new Uint8Array(await blob.slice(offset, offset + chunkBytes).arrayBuffer());
      return { videoId, offset, size: blob.size, savedAt, duration, segments, data: toBase64(bytes) };
    }

    return {
      /** Promise của phản hồi, hoặc `null` khi message không dành cho module này. */
      handle(msg) {
        if (!msg || msg.type !== "getVoiceFileChunk") return null;
        return chunk(msg).then(
          (result) => ({ ok: true, result }),
          (err) => {
            const known = err instanceof VoiceFileError;
            const code = known ? err.code : "voice_file_unreadable";
            const message = known ? err.message : "Không đọc được file giọng đã lưu: mở popup và nạp lại file.";
            return { ok: false, error: { kind: "voice_file", code, message } };
          },
        );
      },
    };
  }

  /**
   * Phía content script: xin từng mảnh rồi ghép lại. Ném `VoiceFileError`: mã lỗi của service worker,
   * `voice_file_changed` khi file bị thay giữa chừng, `aborted` khi `signal` bị huỷ (không xin thêm mảnh nào).
   * @param {{send: (msg: object) => Promise<{ok: boolean, result?: any, error?: any}>, videoId: string,
   *          signal?: AbortSignal}} deps
   * @returns {Promise<{blob: Blob, segments: Array<[number, number, number]>, duration: number, savedAt: number}>}
   */
  async function receiveVoiceFile({ send, videoId, signal }) {
    const checkAborted = () => {
      if (signal && signal.aborted) throw new VoiceFileError("aborted", "Đã huỷ lấy file giọng.");
    };
    const parts = [];
    let first = null;
    let offset = 0;
    do {
      checkAborted();
      const res = await send({ type: "getVoiceFileChunk", videoId, offset });
      checkAborted();
      if (!res || !res.ok) {
        const error = (res && res.error) || {};
        throw new VoiceFileError(error.code || error.kind || "extension", error.message || "Không liên lạc được với extension.");
      }
      const got = res.result;
      if (!first) first = got;
      if (got.savedAt !== first.savedAt || got.size !== first.size) throw new VoiceFileError("voice_file_changed", CHANGED);
      const bytes = fromBase64(got.data);
      // mảnh rỗng sẽ làm vòng lặp này không bao giờ dừng
      if (got.offset !== offset || !bytes.length || offset + bytes.length > first.size) {
        throw new VoiceFileError("voice_file_unreadable", "Mảnh file giọng không đúng dạng.");
      }
      parts.push(bytes);
      offset += bytes.length;
    } while (offset < first.size);
    const { segments, duration, savedAt } = first;
    return { blob: new root.Blob(parts, { type: MIME }), segments, duration, savedAt };
  }

  const api = {
    CHUNK_BYTES,
    VoiceFileError,
    readVoiceFile,
    saveErrorText,
    createVoiceStore,
    createChunkHandler,
    receiveVoiceFile,
  };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubVoiceFile = api;
})(typeof self !== "undefined" ? self : globalThis);
