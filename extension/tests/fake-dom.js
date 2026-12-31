// DOM giả tối thiểu cho test controller của popup bằng Node (không cần jsdom).
"use strict";

class FakeElement {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.attributes = {};
    this.dataset = {};
    this.style = {};
    this.listeners = {};
    this.className = "";
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.type = "";
    this.placeholder = "";
    this.title = "";
    this._text = "";
  }
  get textContent() {
    return this._text + this.children.map((c) => (typeof c === "string" ? c : c.textContent)).join("");
  }
  set textContent(v) {
    this._text = String(v);
    this.children = [];
  }
  append(...nodes) {
    for (const n of nodes) this.children.push(n);
  }
  appendChild(n) {
    this.children.push(n);
    return n;
  }
  replaceChildren(...nodes) {
    this._text = "";
    this.children = [...nodes];
  }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
  }
  addEventListener(type, fn) {
    (this.listeners[type] = this.listeners[type] || []).push(fn);
  }
  async dispatch(type, event = {}) {
    for (const fn of this.listeners[type] || []) await fn({ type, target: this, ...event });
  }
  /** Mọi phần tử con (kể cả chính nó) thoả `pred`. */
  findAll(pred) {
    const out = [];
    const walk = (n) => {
      if (typeof n === "string") return;
      if (pred(n)) out.push(n);
      n.children.forEach(walk);
    };
    walk(this);
    return out;
  }
  find(pred) {
    return this.findAll(pred)[0] || null;
  }
}

const fakeDocument = {
  createElement: (tag) => new FakeElement(tag),
  createTextNode: (text) => String(text),
};

/** Toàn bộ chữ, value, placeholder, title, thuộc tính của cây phần tử — để quét rò rỉ. */
function serialize(node) {
  if (typeof node === "string") return node;
  return [node._text, node.value, node.placeholder, node.title, JSON.stringify(node.attributes),
    JSON.stringify(node.dataset), ...node.children.map(serialize)].join("|");
}

/** Giả `chrome.storage.local`. */
function memoryStorage(initial) {
  const data = { ...(initial || {}) };
  return {
    data,
    async get(key) {
      if (key === null || key === undefined) return structuredClone(data);
      return key in data ? { [key]: structuredClone(data[key]) } : {};
    },
    async set(obj) {
      for (const [k, v] of Object.entries(obj)) data[k] = structuredClone(v);
    },
    async remove(key) {
      delete data[key];
    },
  };
}

/**
 * Giả phần `indexedDB` mà voice-file.js dùng: lệnh ghi báo thành công trước, chỉ có hiệu lực khi giao dịch chốt xong.
 * `failCommit(slots)` trả lỗi thì giao dịch bị huỷ, như khi Chrome hết chỗ. `data` là nội dung kho đã chốt.
 */
function fakeIndexedDB({ failCommit = () => null } = {}) {
  let data = null;
  const fake = {
    failCommit,
    modes: [], // chế độ của từng giao dịch
    open: 0, // số kết nối chưa đóng
    get data() {
      return Object.fromEntries(data || []);
    },
  };
  const later = (fn) => setImmediate(fn);
  const transaction = (_name, mode) => {
    fake.modes.push(mode);
    const pending = new Map(data);
    const written = [];
    const tx = { error: null };
    const change = (slot, fn) => {
      if (mode !== "readwrite") throw new Error("ReadOnlyError");
      fn();
      written.push(slot);
      return {};
    };
    tx.objectStore = () => ({
      get: (slot) => ({ result: pending.get(slot) }),
      put: (value, slot) => change(slot, () => pending.set(slot, value)),
      delete: (slot) => change(slot, () => pending.delete(slot)),
    });
    later(() => {
      tx.error = written.length ? fake.failCommit(written) : null;
      if (tx.error) return tx.onabort();
      if (written.length) data = pending;
      return tx.oncomplete();
    });
    return tx;
  };
  fake.idb = {
    open() {
      const req = { result: { transaction, createObjectStore: () => (data = new Map()), close: () => (fake.open -= 1) } };
      later(() => {
        fake.open += 1;
        if (!data) req.onupgradeneeded();
        req.onsuccess();
      });
      return req;
    },
  };
  return fake;
}

module.exports = { FakeElement, fakeDocument, serialize, memoryStorage, fakeIndexedDB };
