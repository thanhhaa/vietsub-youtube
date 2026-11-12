/*
 * Nơi DUY NHẤT trong extension biết URL server và gọi `fetch` (design D15).
 *
 * - Content script và popup gửi message theo ý nghĩa (`health`, `getSubs`, `createJob`,
 *   `getJob`, `reglossary`) tới background; background chuyển cho `handleMessage`.
 * - `getSubs` đi qua danh sách nguồn đọc theo thứ tự ưu tiên. MVP chỉ có server local;
 *   change add-cloud-sync thêm nguồn cloud vào sau mà không đổi content script/popup.
 * - Thao tác ghi (`createJob`, `getJob`, `reglossary`) chỉ đi tới server local.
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

  /**
   * Nguồn server local: đọc lẫn ghi.
   * @param {{fetch: Function, getServerUrl: () => Promise<string>, timeoutMs?: number}} deps
   */
  function createLocalServer(deps) {
    const timeoutMs = deps.timeoutMs ?? DEFAULT_TIMEOUT_MS;

    async function request(path, { method = "GET", body } = {}) {
      const serverUrl = normalizeServerUrl(await deps.getServerUrl());
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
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
    };
  }

  /**
   * Đọc phụ đề qua danh sách nguồn theo thứ tự ưu tiên.
   * Nguồn đầu tiên có phụ đề thắng; không nguồn nào có → not_found,
   * trừ khi mọi nguồn đều lỗi kết nối → ném ApiError("unreachable") của nguồn đầu.
   * @param {Array<{name: string, getSubs: (id: string) => Promise<object|null>}>} sources
   */
  async function readSubs(sources, videoId) {
    const unreachable = [];
    let otherError = null;
    let anyAnswered = false;
    for (const source of sources) {
      try {
        const data = await source.getSubs(videoId);
        anyAnswered = true;
        if (data) return { status: "found", source: source.name, data };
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
   * @param {{fetch: Function, getServerUrl: () => Promise<string>, timeoutMs?: number,
   *          extraReadSources?: Array<{name: string, getSubs: Function}>}} deps
   */
  function createClient(deps) {
    const local = createLocalServer(deps);
    const readSources = [local, ...(deps.extraReadSources || [])];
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
    ApiError,
    normalizeServerUrl,
    createLocalServer,
    readSubs,
    createClient,
    handleMessage,
  };

  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubApi = api;
})(typeof self !== "undefined" ? self : this);
