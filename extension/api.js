/*
 * Nơi DUY NHẤT trong extension biết URL server và gọi `fetch` (design D15).
 *
 * - Content script và popup gửi message theo ý nghĩa (`health`, `getSubs`, `createJob`,
 *   `getJob`, `reglossary`) tới background; background chuyển cho `handleMessage`.
 * - `getSubs` đi qua danh sách nguồn đọc theo thứ tự ưu tiên: phụ đề nạp tay từ file `.srt`
 *   (`createFileSource`, improve-extension-ux D42) → server local → nguồn phụ (`extraReadSources`),
 *   thêm nguồn mới mà không đổi content script/popup.
 * - Thao tác ghi (`createJob`, `getJob`, `reglossary`) chỉ đi tới server local.
 * - Bảng Kiểm tra bản dịch (add-translation-review, D35): `getReview`, `retranslate`, `suggest`,
 *   `saveGlossary`, `setIgnored`, `allowWord` — CHỈ tới server local, kể cả `getReview`
 *   (nguồn khác không có báo cáo). Payload được kiểm tra trước khi gọi mạng.
 *
 * Script thường (không module): background nạp bằng `importScripts`, popup nạp bằng
 * thẻ <script>, unit test nạp bằng `require`.
 */
(function (root) {
  "use strict";

  const DEFAULT_SERVER_URL = "http://127.0.0.1:8765";
  const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost"]);
  const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
  const FORCE_STAGES = new Set(["source", "glossary", "translation", "cues"]);
  const DEFAULT_TIMEOUT_MS = 5000;
  const SAVE_GLOSSARY_TIMEOUT_MS = 30000; // gồm ghi file ghi đè + reglossary (D35)
  const MAX_PHRASES = 20;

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
    }

    toJSON() {
      const out = { kind: this.kind, message: this.message };
      if (this.status !== undefined) out.status = this.status;
      if (this.serverUrl !== undefined) out.serverUrl = this.serverUrl;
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

  function checkPhrases(phrases) {
    if (!Array.isArray(phrases) || phrases.length === 0 || phrases.length > MAX_PHRASES || !phrases.every(isText)) {
      throw new ApiError("invalid", `Cần 1–${MAX_PHRASES} cụm từ không rỗng.`);
    }
  }

  function checkGlossaryEdit(terms, exclude) {
    const t = terms || [];
    const x = exclude || [];
    if (!Array.isArray(t) || !Array.isArray(x)) throw new ApiError("invalid", "terms/exclude phải là danh sách.");
    if (t.length + x.length === 0 || t.length + x.length > MAX_PHRASES) {
      throw new ApiError("invalid", `Cần 1–${MAX_PHRASES} mục glossary.`);
    }
    for (const item of t) {
      if (!item || !isText(item.en) || !isText(item.vi)) throw new ApiError("invalid", "Thuật ngữ và nghĩa không được rỗng.");
      if (item.aliases !== undefined && (!Array.isArray(item.aliases) || !item.aliases.every(isText))) {
        throw new ApiError("invalid", "aliases phải là danh sách chuỗi.");
      }
    }
    if (!x.every(isText)) throw new ApiError("invalid", "Từ loại trừ không được rỗng.");
  }

  /** `unallow` (D45): danh sách ≤ 20 từ không rỗng cần gỡ khỏi danh sách cho phép. */
  function checkUnallow(unallow) {
    if (unallow === undefined || unallow === null) return;
    if (!Array.isArray(unallow) || unallow.length > MAX_PHRASES || !unallow.every(isText)) {
      throw new ApiError("invalid", `unallow phải là danh sách tối đa ${MAX_PHRASES} từ không rỗng.`);
    }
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
        // nạp từ cues.json (`kind: "cues"`, add-cues-json-import D48) có glossary; nạp từ .srt thì không
        const glossary = Array.isArray(value.glossary) ? value.glossary : [];
        return { cues: value.cues, glossary, files };
      },
    };
  }

  /**
   * Nguồn server local: đọc lẫn ghi.
   * @param {{fetch: Function, getServerUrl: () => Promise<string>, timeoutMs?: number}} deps
   */
  function createLocalServer(deps) {
    const timeoutMs = deps.timeoutMs ?? DEFAULT_TIMEOUT_MS;

    async function request(path, { method = "GET", body, timeout } = {}) {
      const serverUrl = normalizeServerUrl(await deps.getServerUrl());
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeout ?? timeoutMs);
      let res;
      try {
        res = await deps.fetch(serverUrl + path, {
          method,
          headers: body === undefined ? undefined : { "Content-Type": "application/json" },
          body: body === undefined ? undefined : JSON.stringify(body),
          signal: controller.signal,
        });
      } catch (_) {
        throw new ApiError("unreachable", `Không kết nối được server vietsub tại ${serverUrl}.`, { serverUrl });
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
        const detail = data && typeof data.detail === "string" ? data.detail : `HTTP ${res.status}`;
        throw new ApiError("http", detail, { status: res.status, serverUrl });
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
      reglossary: (videoId) => request(`/subs/${encodeURIComponent(videoId)}/reglossary`, { method: "POST" }),
      getReview: (videoId) => request(`/subs/${encodeURIComponent(videoId)}/review`),
      retranslate: (videoId, ids) =>
        request(`/subs/${encodeURIComponent(videoId)}/review/retranslate`, { method: "POST", body: { ids } }),
      suggest: (videoId, phrases) =>
        request(`/subs/${encodeURIComponent(videoId)}/review/suggest`, { method: "POST", body: { phrases } }),
      saveGlossary: (videoId, terms, exclude, unallow) =>
        request(`/subs/${encodeURIComponent(videoId)}/review/glossary`, {
          method: "POST",
          body: unallow && unallow.length ? { terms, exclude, unallow } : { terms, exclude },
          timeout: SAVE_GLOSSARY_TIMEOUT_MS,
        }),
      setIgnored: (videoId, key, ignored) =>
        request(`/subs/${encodeURIComponent(videoId)}/review/ignore`, { method: "POST", body: { key, ignored } }),
      /** `resolve` (D45): đồng thời gỡ mục `từ: ~` khớp; `videoId`: áp lại glossary của video đó. */
      allowWord(word, resolve, videoId) {
        const body = { word };
        if (resolve !== undefined) body.resolve = resolve;
        if (videoId) body.video_id = videoId;
        return request("/review/allowlist", { method: "POST", body, timeout: resolve ? SAVE_GLOSSARY_TIMEOUT_MS : undefined });
      },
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
      reglossary(videoId) {
        checkVideoId(videoId);
        return local.reglossary(videoId);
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
      suggest(videoId, phrases) {
        checkVideoId(videoId);
        checkPhrases(phrases);
        return local.suggest(videoId, phrases);
      },
      saveGlossary(videoId, terms, exclude, unallow) {
        checkVideoId(videoId);
        checkGlossaryEdit(terms, exclude);
        checkUnallow(unallow);
        return local.saveGlossary(videoId, terms || [], exclude || [], (unallow || []).map((w) => w.trim()));
      },
      setIgnored(videoId, key, ignored) {
        checkVideoId(videoId);
        if (!isText(key) || typeof ignored !== "boolean") throw new ApiError("invalid", "Khoá vấn đề hoặc trạng thái bỏ qua không hợp lệ.");
        return local.setIgnored(videoId, key, ignored);
      },
      allowWord(word, resolve, videoId) {
        if (!isText(word) || word.length > 100) throw new ApiError("invalid", "Từ không hợp lệ.");
        if (resolve !== undefined && typeof resolve !== "boolean") throw new ApiError("invalid", "resolve phải là true/false.");
        if (videoId !== undefined && videoId !== null) checkVideoId(videoId);
        return local.allowWord(word.trim(), resolve, videoId || undefined);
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
        case "reglossary":
          result = await client.reglossary(msg.videoId);
          break;
        case "getReview":
          result = await client.getReview(msg.videoId);
          break;
        case "retranslate":
          result = await client.retranslate(msg.videoId, msg.ids);
          break;
        case "suggest":
          result = await client.suggest(msg.videoId, msg.phrases);
          break;
        case "saveGlossary":
          result = await client.saveGlossary(msg.videoId, msg.terms, msg.exclude, msg.unallow);
          break;
        case "setIgnored":
          result = await client.setIgnored(msg.videoId, msg.key, msg.ignored);
          break;
        case "allowWord":
          result = await client.allowWord(msg.word, msg.resolve, msg.videoId);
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
    SAVE_GLOSSARY_TIMEOUT_MS,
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
