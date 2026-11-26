// DOM giả tối thiểu cho test controller của popup bằng Node (không cần jsdom).
"use strict";

class FakeElement {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.attributes = {};
    this.dataset = {};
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

module.exports = { FakeElement, fakeDocument, serialize, memoryStorage };
