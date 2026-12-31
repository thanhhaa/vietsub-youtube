/*
 * Tab "Dịch vụ AI" của popup (remove-glossary-add-word-lookup D108, D109, D118, D124).
 *
 * - Trạng thái key lấy từ server (`GET /keys` qua background); extension không lưu gì về key.
 * - "Lưu": lấy public key của server, mã hoá lai bằng Web Crypto (AES-GCM 256 cho `{provider, key, ts}`, khoá AES
 *   bọc bằng RSA-OAEP SHA-256), gửi payload đã mã hoá; ô nhập được xoá trắng ngay, hàng chỉ hiện dạng che do server
 *   trả. Ô rỗng không gửi gì.
 * - "Xoá" chỉ gỡ key trong kho key; key từ `server/.env` không có nút "Xoá". "Kiểm tra" nhờ server gửi request đọc.
 * - Tên kho key (macOS Keychain, Windows Credential Manager…) lấy từ `key_store.label` của server (D141). Kho không dùng
 *   được → báo cách khắc phục và khoá "Lưu"; "Kiểm tra" vẫn dùng được với key trong `server/.env`.
 * - Server tắt → báo cần chạy server, mọi nút và ô bị vô hiệu. Server từ chối origin (403 D125) → chỉ dòng
 *   `VIETSUB_EXTENSION_ID=<id của extension>` cần thêm vào `server/.env`.
 * - Nhóm "CHÉP LỜI" (add-transcriber-picker D213–D216): dịch vụ thử đầu tiên lưu ở server (`PUT /transcriber`), extension
 *   không lưu. Dịch vụ nào có key lấy từ các hàng key ở trên; thứ tự thử lấy nguyên từ server.
 * - Cài đặt không bí mật `aiSettings = {targetLang, lookupModel}` ở `chrome.storage.local`.
 *
 * `createKeysTab(deps)` nhận DOM, hàm `send` (message tới background), storage và Web Crypto qua tham số để test
 * bằng Node không cần Chrome.
 */
(function (root) {
  "use strict";

  const Providers = root.VietsubProviders || (typeof require === "function" ? require("./providers.js") : null);
  const Langs = root.VietsubLangs || (typeof require === "function" ? require("./langs.js") : null);
  const Lookup = root.VietsubLookup || (typeof require === "function" ? require("./lookup.js") : null);

  const SERVER_HINT = "Cần chạy server local: mở Terminal, vào thư mục server/ của bản vietsub đang dùng (repo hoặc worktree) rồi chạy\nuv run vietsub serve";
  const PYTHON_HINT =
    "Server đang chạy bằng Python dùng chung, script khác chạy cùng Python đọc được key trong Keychain. " +
    "Chạy server/scripts/setup-python.sh rồi khởi động lại server.";
  const DEFAULT_STORE_LABEL = "kho key của hệ điều hành"; // server cũ không trả `key_store`
  const NO_STORE_HINT =
    "Máy chạy server chưa có kho key mà vietsub dùng được nên không lưu được key ở đây.\n" +
    "Linux: cài và mở khoá Secret Service (vd. sudo apt install gnome-keyring) hoặc KWallet rồi khởi động lại server. " +
    "Nếu đã đặt PYTHON_KEYRING_BACKEND hoặc keyringrc.cfg thì bỏ cấu hình đó.\n" +
    "Hoặc đặt key trong server/.env (vd. OPENAI_API_KEY=…) rồi khởi động lại server.";
  const DEFAULT_TRANSCRIBER_LABEL = "Mặc định của server";
  const ORIGIN_CODES = new Set(["extension_id_missing", "forbidden_origin"]);

  /** Server từ chối vì `VIETSUB_EXTENSION_ID` trống/khác (D125): chỉ đúng dòng cần thêm vào `server/.env`. */
  function originHint(extensionId) {
    const line = `VIETSUB_EXTENSION_ID=${extensionId || "<ID ở chrome://extensions>"}`;
    return `Server từ chối extension này. Thêm (hoặc sửa) dòng sau trong server/.env rồi khởi động lại server:\n${line}`;
  }
  // Lý do mà người dùng phải sửa ở trang của dịch vụ: thông báo đầy đủ hiện ở dòng riêng dưới ô nhập, vì cột trạng thái
  // hẹp và cắt chữ (add-voice-sub D160).
  const FIX_REASONS = new Set(["api_disabled", "no_credit"]);
  const MODEL_RE = /^[A-Za-z0-9._:-]{1,64}$/;
  const { AI_SETTINGS_KEY, normalizeAiSettings } = Lookup; // dùng chung với service worker

  // ------------------------------------------------------------------ mã hoá (D124)

  function toB64(bytes) {
    const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    let s = "";
    for (let i = 0; i < arr.length; i += 1) s += String.fromCharCode(arr[i]);
    return btoa(s);
  }

  function fromB64(text) {
    const s = atob(text);
    const out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i += 1) out[i] = s.charCodeAt(i);
    return out;
  }

  /**
   * Payload `{wrapped_key, iv, ciphertext}` (base64) cho `PUT /keys/{provider}`; khớp `transport_crypto.py`.
   * @param {Crypto} cryptoImpl `crypto` của trình duyệt hoặc `globalThis.crypto` của Node
   */
  async function encryptKey(publicKeyB64, provider, key, nowMs, cryptoImpl) {
    const c = cryptoImpl || root.crypto;
    const subtle = c.subtle;
    const publicKey = await subtle.importKey("spki", fromB64(publicKeyB64), { name: "RSA-OAEP", hash: "SHA-256" }, false, [
      "encrypt",
    ]);
    const aesKey = await subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
    const iv = c.getRandomValues(new Uint8Array(12));
    const plain = new TextEncoder().encode(JSON.stringify({ provider, key, ts: nowMs }));
    const ciphertext = await subtle.encrypt({ name: "AES-GCM", iv }, aesKey, plain);
    plain.fill(0);
    const rawAes = new Uint8Array(await subtle.exportKey("raw", aesKey));
    const wrapped = await subtle.encrypt({ name: "RSA-OAEP" }, publicKey, rawAes);
    rawAes.fill(0);
    return { wrapped_key: toB64(wrapped), iv: toB64(iv), ciphertext: toB64(ciphertext) };
  }

  // ------------------------------------------------------------------ trạng thái hiển thị

  /** Dòng trạng thái của một dịch vụ từ `status` của server (và kết quả kiểm tra gần nhất nếu có). */
  function statusText(status, verify) {
    let base;
    if (!status || !status.present) base = "Chưa có";
    else if (status.source === "env") base = `Từ server/.env · ${status.mask}`;
    else base = `Đã lưu · ${status.mask}`;
    if (!verify) return { text: base, cls: status && status.present ? "" : "muted" };
    if (verify.valid) return { text: `${base} · hợp lệ`, cls: "ok" };
    const why = verify.reason === "api_disabled" ? "API chưa bật" : verify.message || verify.reason;
    return { text: `${base} · không hợp lệ: ${why}`, cls: "bad" };
  }

  /** Phần `transcriber` của server (D213), hoặc null khi server bản cũ không trả hay trả sai dạng. */
  function parseTranscriber(raw) {
    if (!raw || typeof raw !== "object" || !Array.isArray(raw.options) || !Array.isArray(raw.order)) return null;
    return { selected: typeof raw.selected === "string" ? raw.selected : null, order: raw.order, options: raw.options };
  }

  // ------------------------------------------------------------------ controller

  /**
   * @param {{doc: Document, els: {list: Element, notice: Element, target: HTMLSelectElement,
   *          model: HTMLInputElement, modelMsg: Element, storeLabel?: Element,
   *          transcriber: {section: Element, select: HTMLSelectElement, order: Element, warn: Element, msg: Element}}, send: (msg: object) => Promise<{ok: boolean, result?: any,
   *          error?: any}>, storage: {get: Function, set: Function}, crypto?: Crypto, now?: () => number,
   *          extensionId?: string}} deps (`extensionId`: hiện trong gợi ý khi server từ chối origin)
   */
  function createKeysTab(deps) {
    const { doc, els, send, storage } = deps;
    const now = deps.now || (() => Date.now());
    const rows = new Map(); // provider → {status, input, msg, save, verify, del, toggle, state}
    let serverUp = false;
    let busy = false;
    let storeLabel = DEFAULT_STORE_LABEL;
    let storeAvailable = true;
    const picker = els.transcriber;
    let transcriber = null; // trạng thái server trả gần nhất; null = chưa đọc được hoặc server bản cũ
    let pendingChoice; // giá trị đang lưu (undefined = không có gì đang lưu)
    let pickerRev = 0; // tăng mỗi lần bắt đầu và kết thúc lưu: bỏ qua `GET /keys` cũ về sau đó

    function el(tag, cls, text) {
      const node = doc.createElement(tag);
      if (cls) node.className = cls;
      if (text !== undefined) node.textContent = text;
      return node;
    }

    function setNotice(lines) {
      const shown = lines.filter(Boolean);
      els.notice.textContent = shown.join("\n\n");
      els.notice.hidden = shown.length === 0;
    }

    function setMsg(row, text, cls) {
      row.msg.textContent = text || "";
      row.msg.className = `hint key-msg ${cls || ""}`.trim();
      row.msg.hidden = !text;
    }

    function renderRow(provider) {
      const row = rows.get(provider);
      const st = statusText(row.state.status, row.state.verify);
      row.status.textContent = st.text;
      row.status.className = `key-status ${st.cls}`.trim();
      const off = !serverUp || busy;
      row.input.disabled = row.save.disabled = row.toggle.disabled = off || !storeAvailable;
      row.verify.disabled = off || !(row.state.status && row.state.status.present);
      row.del.hidden = !(row.state.status && row.state.status.source === "keychain");
      row.del.disabled = off;
    }

    function renderAll() {
      for (const p of rows.keys()) renderRow(p);
      renderTranscriber();
      els.target.disabled = false;
      els.model.disabled = false;
    }

    /** Key của dịch vụ chép lời theo hàng key đang hiện, gồm cả key từ `server/.env` (D214). */
    function lacksKey(name) {
      const option = transcriber.options.find((o) => o.name === name);
      const row = option && rows.get(option.key_provider);
      return Boolean(row) && !(row.state.status && row.state.status.present);
    }

    function addChoice(value, text, disabled) {
      const opt = el("option", null, text);
      opt.value = value;
      opt.disabled = disabled;
      picker.select.append(opt);
    }

    function renderTranscriber() {
      picker.select.disabled = !serverUp || busy || !transcriber;
      picker.select.textContent = "";
      picker.order.hidden = !transcriber;
      picker.warn.hidden = true;
      if (!transcriber) {
        addChoice("", "—", false); // chưa biết server đang dùng gì
        picker.select.value = "";
        return;
      }
      addChoice("", DEFAULT_TRANSCRIBER_LABEL, false);
      for (const { name } of transcriber.options) {
        const missing = lacksKey(name);
        addChoice(name, Providers.transcriberLabel(name) + (missing ? " · chưa có key" : ""), missing);
      }
      picker.select.value = (pendingChoice === undefined ? transcriber.selected : pendingChoice) || "";
      picker.order.textContent = `Thứ tự thử: ${transcriber.order.map(Providers.transcriberLabel).join(" → ")}`;

      const { selected, order } = transcriber;
      if (selected === null || !lacksKey(selected)) return;
      const next = order.find((name) => !lacksKey(name));
      const label = Providers.transcriberLabel(selected);
      picker.warn.textContent = next
        ? `${label} chưa có key nên dịch vụ kế tiếp có key, ${Providers.transcriberLabel(next)}, sẽ được dùng.`
        : `${label} chưa có key, các dịch vụ còn lại cũng vậy nên chưa chép lời được.`;
      picker.warn.hidden = false;
    }

    function setTranscriberMsg(text) {
      picker.msg.textContent = text;
      picker.msg.hidden = !text;
    }

    /** Lưu lựa chọn ngay khi đổi; lỗi thì ô chọn về giá trị server đang giữ. */
    async function onTranscriberChange() {
      if (busy || !serverUp || !transcriber) return;
      const hadFocus = doc.activeElement === picker.select;
      pendingChoice = picker.select.value || null;
      pickerRev += 1;
      setTranscriberMsg("");
      await withBusy(async () => {
        const res = await send({ type: "setTranscriber", provider: pendingChoice });
        const saved = res && res.ok ? parseTranscriber(res.result) : null;
        const code = res && res.error && res.error.code;
        if (saved) transcriber = saved;
        else if (code === "settings_write_failed") setTranscriberMsg(errorText(res)); // đã nêu "Không lưu được…" kèm đường dẫn
        else setTranscriberMsg(`Không lưu được: ${res && res.ok ? "server trả dữ liệu không hợp lệ." : errorText(res)}`);
        pendingChoice = undefined;
        pickerRev += 1;
      });
      // ô bị khoá lúc lưu nên mất focus: trả lại cho người dùng bàn phím
      if (hadFocus && (!doc.activeElement || doc.activeElement === doc.body)) picker.select.focus();
    }

    function build() {
      els.list.textContent = "";
      for (const p of Providers.PROVIDERS) {
        const item = el("div", "row key-row");
        item.dataset.provider = p.id;
        const head = el("div", "row-main");
        const name = el("div", "label");
        name.append(el("span", null, p.label), el("span", "hint key-kind", ` · ${p.keyKind} · ${p.note}`));
        const status = el("span", "key-status");
        head.append(name, status);

        const line = el("div", "key-line");
        const wrap = el("div", "key-input");
        const input = el("input", "field");
        input.type = "password";
        input.autocomplete = "off";
        input.spellcheck = false;
        input.placeholder = `Dán ${p.keyKind} mới`;
        input.setAttribute("aria-label", `${p.keyKind} ${p.label}`);
        const toggle = el("button", "btn btn-secondary key-toggle", "Hiện");
        toggle.type = "button";
        toggle.title = "Hiện/ẩn key đang gõ (key đã lưu không xem lại được)";
        wrap.append(input, toggle);
        const save = el("button", "btn btn-primary", "Lưu");
        const verify = el("button", "btn btn-secondary", "Kiểm tra");
        const del = el("button", "btn btn-danger", "Xoá");
        for (const b of [save, verify, del]) b.type = "button";
        line.append(wrap, save, verify, del);

        const msg = el("p", "hint key-msg");
        msg.hidden = true;
        item.append(head, line, msg);
        els.list.append(item);

        const row = { status, input, toggle, save, verify, del, msg, state: { status: null, verify: null } };
        rows.set(p.id, row);
        toggle.addEventListener("click", () => {
          input.type = input.type === "password" ? "text" : "password";
          toggle.textContent = input.type === "password" ? "Hiện" : "Ẩn";
        });
        save.addEventListener("click", () => onSave(p.id));
        input.addEventListener("keydown", (e) => {
          if (e.key === "Enter") onSave(p.id);
        });
        verify.addEventListener("click", () => onVerify(p.id));
        del.addEventListener("click", () => onDelete(p.id));
      }
    }

    function applyStatus(status) {
      const row = status && rows.get(status.provider);
      if (!row) return;
      row.state.status = status;
      row.state.verify = null;
    }

    function errorText(res) {
      const err = (res && res.error) || {};
      if (err.kind === "unreachable") return "Không kết nối được server local.";
      if (err.code === "key_store_error") return `${err.message || "Kho key bị khoá hoặc từ chối."} Mở khoá kho key rồi thử lại.`;
      return err.message || "Lỗi không rõ.";
    }

    /** Trạng thái kho key từ server (D141); server cũ không có trường này → coi như dùng được. */
    function applyStore(store) {
      storeLabel = (store && store.label) || DEFAULT_STORE_LABEL;
      storeAvailable = !store || store.available !== false;
      if (els.storeLabel) els.storeLabel.textContent = storeLabel;
    }

    /** Lưu/xoá bị từ chối vì máy không có kho key: khoá "Lưu" và nêu cách khắc phục. */
    function noteStoreError(res) {
      if (!res || !res.error || res.error.code !== "key_store_unavailable") return;
      applyStore({ label: null, available: false });
      setNotice([NO_STORE_HINT]);
    }

    /** Tải trạng thái từ server. Server tắt → báo và vô hiệu mọi nút. */
    async function refresh() {
      const rev = pickerRev;
      const res = await send({ type: "getKeys" });
      if (!res || !res.ok) {
        serverUp = false;
        const err = (res && res.error) || {};
        if (err.kind === "unreachable") setNotice([SERVER_HINT]);
        else if (ORIGIN_CODES.has(err.code)) setNotice([err.message, originHint(deps.extensionId)]);
        else setNotice([`${errorText(res)}\n${SERVER_HINT}`]);
        renderAll();
        return false;
      }
      serverUp = true;
      for (const st of res.result.keys || []) applyStatus(st);
      applyStore(res.result.key_store);
      if (rev === pickerRev) {
        transcriber = parseTranscriber(res.result.transcriber);
        picker.section.hidden = !transcriber;
        setTranscriberMsg("");
      }
      setNotice([storeAvailable ? "" : NO_STORE_HINT, res.result.dedicated_python === false ? PYTHON_HINT : ""]);
      if (typeof res.result.default_lookup_model === "string") els.model.placeholder = res.result.default_lookup_model;
      renderAll();
      return true;
    }

    async function withBusy(fn) {
      busy = true;
      renderAll();
      try {
        return await fn();
      } finally {
        busy = false;
        renderAll();
      }
    }

    async function onSave(provider) {
      const row = rows.get(provider);
      if (busy || !serverUp || !storeAvailable) return;
      let key = row.input.value.trim();
      if (!key) {
        setMsg(row, "Cần nhập key trước khi lưu.", "bad");
        return;
      }
      row.input.value = ""; // xoá trắng ngay, kể cả khi lưu lỗi (người dùng dán lại)
      row.input.type = "password";
      row.toggle.textContent = "Hiện";
      await withBusy(async () => {
        try {
          const pub = await send({ type: "getPublicKey" });
          if (!pub || !pub.ok) {
            setMsg(row, errorText(pub), "bad");
            return;
          }
          const payload = await encryptKey(pub.result.public_key, provider, key, now(), deps.crypto);
          key = null; // không giữ key trong biến sau khi mã hoá
          const res = await send({ type: "putKey", provider, payload });
          if (!res || !res.ok) {
            noteStoreError(res);
            setMsg(row, `Không lưu được: ${errorText(res)}`, "bad");
            return;
          }
          applyStatus(res.result);
          setMsg(row, `Đã lưu vào ${storeLabel}.`, "ok");
        } catch (_) {
          key = null;
          setMsg(row, "Không mã hoá được key để gửi tới server.", "bad");
        }
      });
    }

    async function onVerify(provider) {
      const row = rows.get(provider);
      if (busy || !serverUp) return;
      await withBusy(async () => {
        setMsg(row, "Đang kiểm tra…", "");
        const res = await send({ type: "verifyKey", provider });
        if (!res || !res.ok) {
          setMsg(row, `Không kiểm tra được: ${errorText(res)}`, "bad");
          return;
        }
        if (res.result.status) applyStatus(res.result.status);
        row.state.verify = { valid: res.result.valid, reason: res.result.reason, message: res.result.message };
        setMsg(row, !res.result.valid && FIX_REASONS.has(res.result.reason) ? res.result.message : "", "bad");
      });
    }

    async function onDelete(provider) {
      const row = rows.get(provider);
      if (busy || !serverUp) return;
      await withBusy(async () => {
        const res = await send({ type: "deleteKey", provider });
        if (!res || !res.ok) {
          noteStoreError(res);
          setMsg(row, `Không xoá được: ${errorText(res)}`, "bad");
          return;
        }
        applyStatus(res.result);
        const rest = res.result.present ? "; đang dùng key trong server/.env" : "";
        setMsg(row, `Đã xoá khỏi ${storeLabel}${rest}.`, "");
      });
    }

    // --- ngôn ngữ đích và model tra từ ---------------------------------------------

    async function loadAiSettings() {
      const got = (await storage.get(AI_SETTINGS_KEY)) || {};
      const s = normalizeAiSettings(got[AI_SETTINGS_KEY]);
      els.target.textContent = "";
      for (const [code, info] of Object.entries(Langs.TARGET_LANGS)) {
        const opt = doc.createElement("option");
        opt.value = code;
        opt.textContent = info.label;
        els.target.append(opt);
      }
      els.target.value = s.targetLang;
      els.model.value = s.lookupModel;
      return s;
    }

    async function saveAiSettings() {
      const model = els.model.value.trim();
      if (model && !MODEL_RE.test(model)) {
        els.modelMsg.textContent = "Tên model chỉ gồm chữ, số và . _ : -";
        els.modelMsg.hidden = false;
        return false;
      }
      els.modelMsg.hidden = true;
      await storage.set({ [AI_SETTINGS_KEY]: { targetLang: Langs.normalizeTarget(els.target.value), lookupModel: model } });
      return true;
    }

    build();
    renderTranscriber();
    picker.select.addEventListener("change", onTranscriberChange);
    els.target.addEventListener("change", saveAiSettings);
    els.model.addEventListener("change", saveAiSettings);

    return { refresh, loadAiSettings, saveAiSettings, rows, onSave, onVerify, onDelete };
  }

  const api = { encryptKey, statusText, normalizeAiSettings, createKeysTab, originHint, AI_SETTINGS_KEY, SERVER_HINT, PYTHON_HINT, NO_STORE_HINT, DEFAULT_STORE_LABEL };
  root.VietsubPopupKeys = api;
  if (typeof module === "object" && module.exports) module.exports = api;

  // Popup thật: tự khởi động khi có DOM và chrome.
  if (typeof document !== "undefined" && typeof chrome !== "undefined" && chrome.runtime && document.getElementById("keys-list")) {
    const tab = createKeysTab({
      doc: document,
      els: {
        list: document.getElementById("keys-list"),
        notice: document.getElementById("keys-notice"),
        target: document.getElementById("ai-target"),
        model: document.getElementById("ai-model"),
        modelMsg: document.getElementById("ai-model-msg"),
        storeLabel: document.getElementById("keys-store-label"),
        transcriber: {
          section: document.getElementById("transcriber-section"),
          select: document.getElementById("transcriber"),
          order: document.getElementById("transcriber-order"),
          warn: document.getElementById("transcriber-warn"),
          msg: document.getElementById("transcriber-msg"),
        },
      },
      send: (msg) => new Promise((resolve) => chrome.runtime.sendMessage(msg, (res) => resolve(res || { ok: false, error: {} }))),
      storage: chrome.storage.local,
      extensionId: chrome.runtime.id,
    });
    tab.loadAiSettings();
    tab.refresh();
    document.addEventListener("vietsub-tab", (e) => {
      if (e.detail === "ai") tab.refresh();
    });
  }
})(typeof self !== "undefined" ? self : globalThis);
