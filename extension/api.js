/*
 * Nơi DUY NHẤT trong extension biết URL server và gọi `fetch` (design D15).
 *
 * - Content script và popup gửi message theo ý nghĩa (`health`, `getSubs`, `createJob`,
 *   `getJob`, …) tới background; background chuyển cho `handleMessage`.
 * - `getSubs` đi qua danh sách nguồn đọc theo thứ tự ưu tiên: phụ đề nạp tay từ file `.srt`
 *   (`createFileSource`, improve-extension-ux D42) → server local → nguồn phụ (`extraReadSources`),
 *   thêm nguồn mới mà không đổi content script/popup.
 * - Thao tác ghi (`createJob`, `getJob`) chỉ đi tới server local.
 * - Bảng Kiểm tra bản dịch (add-translation-review, D35): `getReview`, `retranslate`, `setIgnored`,
 *   `allowWord`, `unallowWord` — CHỈ tới server local, kể cả `getReview` (nguồn khác không có báo cáo).
 * - Key dịch vụ AI và tra từ (remove-glossary-add-word-lookup D109, D110, D124): `getKeys`, `getPublicKey`,
 *   `putKey` (payload đã mã hoá ở popup), `deleteKey`, `verifyKey`, `lookup` — CHỈ tới server local.
 *   Extension không bao giờ gửi key kèm job hay tra từ, và không gọi thẳng dịch vụ AI nào.
 * - Dịch vụ chép lời ưu tiên (add-transcriber-picker D213): `setTranscriber` lưu tên dịch vụ, hoặc `null` để về mặc định
 *   của server — CHỈ tới server local, extension không lưu lựa chọn này.
 * - Voice sub (add-voice-sub D154): `getVoice` lấy giọng đọc của một câu, chỉ gửi ID video và số thứ tự câu — CHỈ tới
 *   server local.
 * - File giọng Việt trọn video (add-voice-audio-file D192): `getVoiceTrack` xem tình trạng và chi phí, `createVoiceTrack` tạo
 *   file với số ký tự người dùng đã xác nhận — CHỈ tới server local.
 * Payload được kiểm tra trước khi gọi mạng.
 *
 * Script thường (không module): background nạp bằng `importScripts`, popup nạp bằng
 * thẻ <script>, unit test nạp bằng `require`.
 */
(function (root) {
  "use strict";

  const DEFAULT_SERVER_URL = "http://127.0.0.1:8765";
  const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost"]);
  const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
  const FORCE_STAGES = new Set(["source", "translation", "cues"]);
  const DEFAULT_TIMEOUT_MS = 5000;
  const VERIFY_TIMEOUT_MS = 20000; // server chờ dịch vụ tối đa 15 giây
  const LOOKUP_TIMEOUT_MS = 25000; // server chờ OpenAI tối đa 20 giây (D110)
  const VOICE_TIMEOUT_MS = 45000; // server gọi Google tối đa hai lần, mỗi lần 20 giây (D161)
  const MAX_PAYLOAD_CHARS = 4096;
  const MODEL_RE = /^[A-Za-z0-9._:-]{1,64}$/;
  const TRANSCRIBER_RE = /^[a-z0-9_-]{1,32}$/;

  const Providers = root.VietsubProviders || (typeof require === "function" ? require("./providers.js") : null);
  const Langs = root.VietsubLangs || (typeof require === "function" ? require("./langs.js") : null);

  class ApiError extends Error {
    /**
     * @param {"unreachable"|"http"|"invalid"} kind
     * @param {string} message
     * @param {{status?: number, serverUrl?: string}} [extra]
     */
    constructor(kind, message, extra = {}) {
      super(message);
      this.name = "ApiError";
      this.kind = kind;
      if (extra.status !== undefined) this.status = extra.status;
      if (extra.serverUrl !== undefined) this.serverUrl = extra.serverUrl;
      if (extra.code !== undefined) this.code = extra.code; // mã lỗi của server, vd. tra từ `no_key` (D110)
    }

    toJSON() {
      const out = { kind: this.kind, message: this.message };
      if (this.status !== undefined) out.status = this.status;
      if (this.serverUrl !== undefined) out.serverUrl = this.serverUrl;
      if (this.code !== undefined) out.code = this.code;
      return out;
    }
  }

  /**
   * Chuẩn hoá địa chỉ server: chỉ nhận `http://127.0.0.1[:cổng]` hoặc `http://localhost[:cổng]`,
   * không path/query/hash/user. Trả origin (vd. "http://127.0.0.1:8765") hoặc ném ApiError("invalid").
   */
  function normalizeServerUrl(input) {
    const text = typeof input === "string" ? input.trim() : "";
    if (!text) throw new ApiError("invalid", "Địa chỉ server đang trống.");
    let url;
    try {
      url = new URL(text);
    } catch (_) {
      throw new ApiError("invalid", `Địa chỉ server không hợp lệ: ${text}`);
    }
    if (url.protocol !== "http:") {
      throw new ApiError("invalid", "Địa chỉ server phải bắt đầu bằng http:// (server chạy local).");
    }
    if (!LOOPBACK_HOSTS.has(url.hostname)) {
      throw new ApiError("invalid", "Chỉ hỗ trợ server trên máy này: 127.0.0.1 hoặc localhost.");
    }
    if (url.username || url.password || url.search || url.hash || (url.pathname && url.pathname !== "/")) {
      throw new ApiError("invalid", "Địa chỉ server chỉ gồm host và cổng, vd. http://127.0.0.1:8765");
    }
    return url.origin;
  }

  function checkVideoId(videoId) {
    if (typeof videoId !== "string" || !VIDEO_ID_RE.test(videoId)) {
      throw new ApiError("invalid", `ID video không hợp lệ: ${String(videoId)}`);
    }
  }

  function checkForce(force) {
    if (force === undefined || force === null || force === true) return;
    if (typeof force === "string" && FORCE_STAGES.has(force)) return;
    throw new ApiError("invalid", `Giá trị force không hợp lệ: ${String(force)}`);
  }

  const isText = (v) => typeof v === "string" && v.trim().length > 0;

  function checkIds(ids) {
    if (!Array.isArray(ids) || ids.length === 0 || !ids.every((i) => Number.isInteger(i) && i >= 0)) {
      throw new ApiError("invalid", "Danh sách câu phải là các số nguyên, không rỗng.");
    }
  }

  function checkSid(sid) {
    if (!Number.isInteger(sid) || sid < 0) throw new ApiError("invalid", `Số thứ tự câu không hợp lệ: ${String(sid)}`);
  }

  function checkConfirmedChars(chars) {
    if (!Number.isInteger(chars) || chars < 0) throw new ApiError("invalid", `Số ký tự đã xác nhận không hợp lệ: ${String(chars)}`);
  }

  function checkWord(word) {
    if (!isText(word) || word.length > 100) throw new ApiError("invalid", "Từ không hợp lệ.");
  }

  function checkProvider(provider) {
    if (!Providers.isProvider(provider)) throw new ApiError("invalid", `Dịch vụ không hỗ trợ: ${String(provider)}`);
  }

  /** Tên dịch vụ chép lời, hoặc `null` (mặc định của server). Danh sách tên hợp lệ do server quyết định (D213). */
  function checkTranscriber(name) {
    if (name === null || (typeof name === "string" && TRANSCRIBER_RE.test(name))) return;
    throw new ApiError("invalid", `Dịch vụ chép lời không hợp lệ: ${String(name)}`);
  }

  /** Payload key đã mã hoá ở popup (D124): ba chuỗi base64, không trường nào khác. */
  function checkEncryptedKey(payload) {
    const fields = ["wrapped_key", "iv", "ciphertext"];
    const ok =
      payload && typeof payload === "object" && Object.keys(payload).sort().join() === [...fields].sort().join() &&
      fields.every((f) => typeof payload[f] === "string" && /^[A-Za-z0-9+/]+=*$/.test(payload[f]) && payload[f].length <= MAX_PAYLOAD_CHARS);
    if (!ok) throw new ApiError("invalid", "Payload key không hợp lệ.");
  }

  /** Request tra từ (D110): `{text, sentence, src, tgt, model?}` — không có key. */
  function lookupBody(req) {
    const r = req || {};
    const text = typeof r.text === "string" ? r.text.replace(/\s+/g, " ").trim() : "";
    const sentence = typeof r.sentence === "string" ? r.sentence.replace(/\s+/g, " ").trim() : "";
    if (!text || text.length > 100) throw new ApiError("invalid", "Từ cần tra phải có 1–100 ký tự.");
    if (!sentence || sentence.length > 1000) throw new ApiError("invalid", "Câu ngữ cảnh phải có 1–1000 ký tự.");
    try {
      Langs.pairKey(r.src, r.tgt);
    } catch (err) {
      throw new ApiError("invalid", err.message);
    }
    const body = { text, sentence, src: r.src, tgt: r.tgt };
    const model = typeof r.model === "string" ? r.model.trim() : "";
    if (model) {
      if (!MODEL_RE.test(model)) throw new ApiError("invalid", `Tên model không hợp lệ: ${model}`);
      body.model = model;
    }
    return body;
  }

  /**
   * Nguồn đọc phụ đề nạp tay (D42): khoá `srt:<id>` trong `chrome.storage.local`, giá trị
   * `{v, files: {en?, vi?}, cues, savedAt}`. Dữ liệu hỏng (không có mảng `cues`) coi như không có.
   * @param {{getItem: (key: string) => Promise<any>}} deps
   */
  function createFileSource(deps) {
    return {
      name: "file",
      // "không có bản nạp tay" chỉ là tra storage trên máy, không phải câu trả lời của một server:
      // không được che lỗi kết nối của server local (`readSubs`)
      quietMiss: true,
      async getSubs(videoId) {
        let value;
        try {
          value = await deps.getItem(`srt:${videoId}`);
        } catch (_) {
          return null; // không đọc được storage → để server trả lời
        }
        if (!value || typeof value !== "object" || !Array.isArray(value.cues)) return null;
        const files = value.files && typeof value.files === "object" ? value.files : {};
        // bản lưu cũ từ cues.json có thể còn `glossary`/`terms`: bỏ qua (D116)
        const cues = value.cues.map((c) => (c && "terms" in c ? (({ terms, ...rest }) => rest)(c) : c));
        return { cues, files };
      },
    };
  }

  /**
   * Nguồn server local: đọc lẫn ghi.
   * @param {{fetch: Function, getServerUrl: () => Promise<string>, timeoutMs?: number, extensionId?: string}} deps
   */
  function createLocalServer(deps) {
    const timeoutMs = deps.timeoutMs ?? DEFAULT_TIMEOUT_MS;

    /**
     * Chrome không gửi `Origin` cho GET/PUT/DELETE từ service worker có host_permissions, nên extension tự xưng bằng
     * `X-Vietsub-Extension: <id>` để qua kiểm tra D125 của `/keys*`, `/transcriber`, `/lookup`, `/subs/{id}/voice` và
     * `/subs/{id}/voice-track`.
     */
    function requestHeaders(hasBody) {
      const headers = {};
      if (hasBody) headers["Content-Type"] = "application/json";
      if (deps.extensionId) headers["X-Vietsub-Extension"] = deps.extensionId;
      return Object.keys(headers).length ? headers : undefined;
    }

    async function request(path, { method = "GET", body, timeout } = {}) {
      const serverUrl = normalizeServerUrl(await deps.getServerUrl());
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeout ?? timeoutMs);
      let res;
      try {
        res = await deps.fetch(serverUrl + path, {
          method,
          headers: requestHeaders(body !== undefined),
          body: body === undefined ? undefined : JSON.stringify(body),
          signal: controller.signal,
        });
      } catch (_) {
        // mã `timeout`: hết giờ chờ, server có thể vẫn chạy (Voice sub coi là lỗi tạm thời)
        const code = controller.signal.aborted ? "timeout" : undefined;
        throw new ApiError("unreachable", `Không kết nối được server vietsub tại ${serverUrl}.`, { serverUrl, code });
      } finally {
        clearTimeout(timer);
      }
      let data = null;
      try {
        data = await res.json();
      } catch (_) {
        data = null;
      }
      if (!res.ok) {
        const message = data && typeof data.message === "string" ? data.message : null;
        const detail = data && typeof data.detail === "string" ? data.detail : message || `HTTP ${res.status}`;
        const code = data && typeof data.error === "string" ? data.error : undefined;
        throw new ApiError("http", detail, { status: res.status, serverUrl, code });
      }
      return data;
    }

    return {
      name: "local",
      /** Bước sớm nhất có kết quả cũ trong cache (`stale_from` của `GET /subs`), hoặc null. */
      staleFrom: (data) => (data && typeof data.stale_from === "string" ? data.stale_from : null),
      health: () => request("/health"),
      /** cues.json, hoặc null khi server trả 404 (chưa có phụ đề). */
      async getSubs(videoId) {
        try {
          return await request(`/subs/${encodeURIComponent(videoId)}`);
        } catch (err) {
          if (err instanceof ApiError && err.kind === "http" && err.status === 404) return null;
          throw err;
        }
      },
      createJob(videoId, force) {
        const body = { video_id: videoId };
        if (force !== undefined && force !== null) body.force = force;
        return request("/jobs", { method: "POST", body });
      },
      getJob: (jobId) => request(`/jobs/${encodeURIComponent(jobId)}`),
      getReview: (videoId) => request(`/subs/${encodeURIComponent(videoId)}/review`),
      retranslate: (videoId, ids) =>
        request(`/subs/${encodeURIComponent(videoId)}/review/retranslate`, { method: "POST", body: { ids } }),
      setIgnored: (videoId, key, ignored) =>
        request(`/subs/${encodeURIComponent(videoId)}/review/ignore`, { method: "POST", body: { key, ignored } }),
      allowWord: (word) => request("/review/allowlist", { method: "POST", body: { word } }),
      unallowWord: (word) => request("/review/allowlist", { method: "DELETE", body: { word } }),
      getKeys: () => request("/keys"),
      getPublicKey: () => request("/keys/public-key"),
      putKey: (provider, payload) => request(`/keys/${provider}`, { method: "PUT", body: payload }),
      deleteKey: (provider) => request(`/keys/${provider}`, { method: "DELETE" }),
      verifyKey: (provider) => request(`/keys/${provider}/verify`, { method: "POST", timeout: VERIFY_TIMEOUT_MS }),
      setTranscriber: (name) => request("/transcriber", { method: "PUT", body: { provider: name } }),
      lookup: (body) => request("/lookup", { method: "POST", body, timeout: LOOKUP_TIMEOUT_MS }),
      getVoice: (videoId, sid) =>
        request(`/subs/${encodeURIComponent(videoId)}/voice`, { method: "POST", body: { sid }, timeout: VOICE_TIMEOUT_MS }),
      getVoiceTrack: (videoId) => request(`/subs/${encodeURIComponent(videoId)}/voice-track`),
      createVoiceTrack: (videoId, confirmedChars) =>
        request(`/subs/${encodeURIComponent(videoId)}/voice-track`, { method: "POST", body: { confirmed_chars: confirmedChars } }),
    };
  }

  /**
   * Đọc phụ đề qua danh sách nguồn theo thứ tự ưu tiên.
   * Nguồn đầu tiên có phụ đề thắng; không nguồn nào có → not_found,
   * trừ khi mọi nguồn đều lỗi kết nối → ném ApiError("unreachable") của nguồn đầu.
   * Nguồn có `quietMiss` (phụ đề nạp tay) trả `null` thì không tính là đã trả lời.
   * @param {Array<{name: string, quietMiss?: boolean, getSubs: (id: string) => Promise<object|null>}>} sources
   */
  async function readSubs(sources, videoId) {
    const unreachable = [];
    let otherError = null;
    let anyAnswered = false;
    for (const source of sources) {
      try {
        const data = await source.getSubs(videoId);
        // `staleFrom` (align-cue-timing D75): chỉ server local tính được; nguồn khác luôn null
        if (data) {
          const staleFrom = source.staleFrom ? source.staleFrom(data) : null;
          return { status: "found", source: source.name, data, staleFrom };
        }
        if (!source.quietMiss) anyAnswered = true;
      } catch (err) {
        if (err instanceof ApiError && err.kind === "unreachable") unreachable.push(err);
        else if (!otherError) otherError = err;
      }
    }
    if (anyAnswered) return { status: "not_found" };
    if (otherError) throw otherError;
    if (unreachable.length) throw unreachable[0];
    return { status: "not_found" };
  }

  /**
   * Nguồn đọc theo thứ tự `[...firstReadSources, local, ...extraReadSources]` (D42).
   * @param {{fetch: Function, getServerUrl: () => Promise<string>, timeoutMs?: number,
   *          firstReadSources?: Array<{name: string, getSubs: Function}>,
   *          extraReadSources?: Array<{name: string, getSubs: Function}>}} deps
   */
  function createClient(deps) {
    const local = createLocalServer(deps);
    const readSources = [...(deps.firstReadSources || []), local, ...(deps.extraReadSources || [])];
    return {
      health: () => local.health(),
      getSubs(videoId) {
        checkVideoId(videoId);
        return readSubs(readSources, videoId);
      },
      createJob(videoId, force) {
        checkVideoId(videoId);
        checkForce(force);
        return local.createJob(videoId, force);
      },
      getJob(jobId) {
        if (typeof jobId !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(jobId)) {
          throw new ApiError("invalid", `job_id không hợp lệ: ${String(jobId)}`);
        }
        return local.getJob(jobId);
      },
      getReview(videoId) {
        checkVideoId(videoId);
        return local.getReview(videoId);
      },
      retranslate(videoId, ids) {
        checkVideoId(videoId);
        checkIds(ids);
        return local.retranslate(videoId, ids);
      },
      setIgnored(videoId, key, ignored) {
        checkVideoId(videoId);
        if (!isText(key) || typeof ignored !== "boolean") throw new ApiError("invalid", "Khoá vấn đề hoặc trạng thái bỏ qua không hợp lệ.");
        return local.setIgnored(videoId, key, ignored);
      },
      allowWord(word) {
        checkWord(word);
        return local.allowWord(word.trim());
      },
      unallowWord(word) {
        checkWord(word);
        return local.unallowWord(word.trim());
      },
      getKeys: () => local.getKeys(),
      getPublicKey: () => local.getPublicKey(),
      putKey(provider, payload) {
        checkProvider(provider);
        checkEncryptedKey(payload);
        return local.putKey(provider, payload);
      },
      deleteKey(provider) {
        checkProvider(provider);
        return local.deleteKey(provider);
      },
      verifyKey(provider) {
        checkProvider(provider);
        return local.verifyKey(provider);
      },
      setTranscriber(name) {
        checkTranscriber(name);
        return local.setTranscriber(name);
      },
      lookup(req) {
        return local.lookup(lookupBody(req));
      },
      getVoice(videoId, sid) {
        checkVideoId(videoId);
        checkSid(sid);
        return local.getVoice(videoId, sid);
      },
      getVoiceTrack(videoId) {
        checkVideoId(videoId);
        return local.getVoiceTrack(videoId);
      },
      createVoiceTrack(videoId, confirmedChars) {
        checkVideoId(videoId);
        checkConfirmedChars(confirmedChars);
        return local.createVoiceTrack(videoId, confirmedChars);
      },
    };
  }

  /** Xử lý một message → `{ok: true, result}` hoặc `{ok: false, error}`; không bao giờ ném. */
  async function handleMessage(client, msg) {
    try {
      if (!msg || typeof msg.type !== "string") throw new ApiError("invalid", "Message thiếu type.");
      let result;
      switch (msg.type) {
        case "health":
          result = await client.health();
          break;
        case "getSubs":
          result = await client.getSubs(msg.videoId);
          break;
        case "createJob":
          result = await client.createJob(msg.videoId, msg.force);
          break;
        case "getJob":
          result = await client.getJob(msg.jobId);
          break;
        case "getReview":
          result = await client.getReview(msg.videoId);
          break;
        case "retranslate":
          result = await client.retranslate(msg.videoId, msg.ids);
          break;
        case "setIgnored":
          result = await client.setIgnored(msg.videoId, msg.key, msg.ignored);
          break;
        case "allowWord":
          result = await client.allowWord(msg.word);
          break;
        case "unallowWord":
          result = await client.unallowWord(msg.word);
          break;
        case "getKeys":
          result = await client.getKeys();
          break;
        case "getPublicKey":
          result = await client.getPublicKey();
          break;
        case "putKey":
          result = await client.putKey(msg.provider, msg.payload);
          break;
        case "deleteKey":
          result = await client.deleteKey(msg.provider);
          break;
        case "verifyKey":
          result = await client.verifyKey(msg.provider);
          break;
        case "setTranscriber":
          result = await client.setTranscriber(msg.provider);
          break;
        case "lookup":
          result = await client.lookup(msg.request);
          break;
        case "getVoice":
          result = await client.getVoice(msg.videoId, msg.sid);
          break;
        case "getVoiceTrack":
          result = await client.getVoiceTrack(msg.videoId);
          break;
        case "createVoiceTrack":
          result = await client.createVoiceTrack(msg.videoId, msg.confirmedChars);
          break;
        default:
          throw new ApiError("invalid", `Message không hỗ trợ: ${msg.type}`);
      }
      return { ok: true, result };
    } catch (err) {
      const error = err instanceof ApiError ? err.toJSON() : { kind: "http", message: String((err && err.message) || err) };
      return { ok: false, error };
    }
  }

  const api = {
    DEFAULT_SERVER_URL,
    LOOKUP_TIMEOUT_MS,
    ApiError,
    normalizeServerUrl,
    createLocalServer,
    createFileSource,
    readSubs,
    createClient,
    handleMessage,
  };

  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubApi = api;
})(typeof self !== "undefined" ? self : this);
