// Chạy: cd extension && node --test
// Kiểm icon của extension: manifest khai báo đủ cỡ, file PNG có thật, đúng cỡ, có kênh alpha.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.join(__dirname, "..");
const manifest = JSON.parse(fs.readFileSync(path.join(ROOT, "manifest.json"), "utf8"));
const SIZES = ["16", "32", "48", "128"];
const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

/** Đọc chữ ký và chunk IHDR (24 byte đầu) của file PNG. */
function readPngHeader(file) {
  const buf = fs.readFileSync(file).subarray(0, 26);
  return {
    signatureOk: buf.subarray(0, 8).equals(PNG_SIGNATURE) && buf.toString("ascii", 12, 16) === "IHDR",
    width: buf.readUInt32BE(16),
    height: buf.readUInt32BE(20),
    colorType: buf[25], // 6 = RGBA
  };
}

function assertPngIcon(relPath, size) {
  const file = path.join(ROOT, relPath);
  assert.ok(fs.existsSync(file), `không thấy file icon ${relPath}`);
  const png = readPngHeader(file);
  assert.ok(png.signatureOk, `${relPath} không phải PNG`);
  assert.equal(png.width, size, `${relPath} rộng ${png.width}, cần ${size}`);
  assert.equal(png.height, size, `${relPath} cao ${png.height}, cần ${size}`);
  assert.equal(png.colorType, 6, `${relPath} không phải PNG RGBA (color type ${png.colorType})`);
}

for (const [label, icons] of [
  ["icons", manifest.icons],
  ["action.default_icon", manifest.action && manifest.action.default_icon],
]) {
  test(`manifest ${label} khai báo đủ cỡ 16/32/48/128, trỏ tới PNG RGBA đúng cỡ`, () => {
    assert.ok(icons && typeof icons === "object", `manifest thiếu ${label}`);
    assert.deepEqual(Object.keys(icons).sort((a, b) => a - b), SIZES);
    for (const size of SIZES) assertPngIcon(icons[size], Number(size));
  });
}

test("header popup hiện icon PNG thay cho ô chữ \"Vi\"", () => {
  const html = fs.readFileSync(path.join(ROOT, "popup.html"), "utf8");
  const header = (html.match(/<header>[\s\S]*?<\/header>/) || [""])[0];
  assert.ok(header, "popup.html không có <header>");
  const img = header.match(/<img\b[^>]*\bclass="app-icon"[^>]*>/);
  assert.ok(img, "header thiếu <img class=\"app-icon\">");
  const src = (img[0].match(/\bsrc="([^"]+)"/) || [])[1];
  assert.ok(src, "<img class=\"app-icon\"> thiếu src");
  assertPngIcon(src, 64);
  assert.doesNotMatch(header, /class="app-icon"[^>]*>\s*Vi\s*</, "header vẫn còn ô chữ \"Vi\"");
});

// --- remove-glossary-add-word-lookup 6.2: extension không gọi thẳng dịch vụ AI (D109) ------------

test("manifest không có host của dịch vụ AI hay <all_urls>", () => {
  const text = JSON.stringify(manifest);
  for (const host of ["api.openai.com", "api.deepgram.com", "api.rev.ai", "api.assemblyai.com", "googleapis.com"]) {
    assert.ok(!text.includes(host), `manifest có host ${host}`);
  }
  assert.ok(!text.includes("<all_urls>"));
  for (const pattern of manifest.host_permissions || []) {
    assert.match(pattern, /^(http:\/\/(127\.0\.0\.1|localhost)\/\*|https:\/\/www\.youtube\.com\/\*)$/);
  }
});

test("Gợi ý chạy server không ghi cứng thư mục repo (chạy được cả từ worktree)", () => {
  const dir = path.join(__dirname, "..");
  const hits = fs.readdirSync(dir).filter((f) => /\.(js|html)$/.test(f))
    .filter((f) => /cd\s+vietsub-youtube\b|vietsub-youtube\/server/.test(fs.readFileSync(path.join(dir, f), "utf8")));
  assert.deepEqual(hits, []);
});

// --- remove-glossary-add-word-lookup 7.4: quét mã nguồn (spec youtube-overlay "Kiểm tra lưu trữ của extension",
// "Extension không gọi thẳng dịch vụ AI", D109) ------------------------------------------------------------------

const SOURCES = fs.readdirSync(ROOT).filter((f) => /\.(js|html|json)$/.test(f))
  .map((f) => ({ file: f, text: fs.readFileSync(path.join(ROOT, f), "utf8") }));

test("Không file nào chứa host của dịch vụ AI hay header Authorization", () => {
  const bad = /api\.openai\.com|openai\.com\/v1|api\.deepgram\.com|api\.rev\.ai|api\.assemblyai\.com|googleapis\.com|\bAuthorization\b|\bBearer\s/;
  assert.deepEqual(SOURCES.filter((s) => bad.test(s.text)).map((s) => s.file), []);
});

test("Chỉ api.js gọi mạng (qua fetch được background truyền vào)", () => {
  const net = /\bfetch\(|XMLHttpRequest|new WebSocket|sendBeacon|EventSource/;
  const users = SOURCES.filter((s) => s.file.endsWith(".js") && net.test(s.text)).map((s) => s.file).sort();
  assert.deepEqual(users, ["api.js", "background.js"]);
});

test("Không dùng localStorage, sessionStorage hay storage.session; chỉ voice-file.js dùng IndexedDB (D196)", () => {
  const users = (re) => SOURCES.filter((s) => re.test(s.text)).map((s) => s.file);
  assert.deepEqual(users(/\blocalStorage\b|\bsessionStorage\b|storage\.session/), []);
  assert.deepEqual(users(/\bindexedDB\b/), ["voice-file.js"]);
});

test("voice-file.js, nơi duy nhất dùng IndexedDB, không có gì liên quan tới key của dịch vụ AI (D196)", () => {
  const { text } = SOURCES.find((s) => s.file === "voice-file.js");
  const secretish = /key|token|secret|password|credential|wrapped|cipher|crypto|VietsubApi|VietsubProviders|serverUrl|aiSettings/i;
  assert.deepEqual(text.split("\n").filter((line) => secretish.test(line)), []);
});

test("File giọng: popup và service worker nạp voice-file.js; popup-voice.js nạp trước popup.js", () => {
  assert.match(fs.readFileSync(path.join(ROOT, "background.js"), "utf8"), /importScripts\([^)]*"voice-file\.js"/);
  const html = fs.readFileSync(path.join(ROOT, "popup.html"), "utf8");
  const scripts = [...html.matchAll(/<script src="([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(scripts.filter((f) => !fs.existsSync(path.join(ROOT, f))), []);
  const order = ["cues.js", "voice-duck.js", "voice-sub.js", "voice-file.js", "popup-voice.js", "popup.js"].map((f) => scripts.indexOf(f));
  assert.ok(!order.includes(-1), `popup.html thiếu script: ${order}`);
  assert.deepEqual([...order].sort((a, b) => a - b), order);
});

test("Mọi lệnh ghi chrome.storage không chứa tên trường kiểu khoá bí mật", () => {
  const secretish = /api_?key|access_?token|secret|password|\bkey\s*:/i;
  const hits = [];
  for (const { file, text } of SOURCES) {
    for (const m of text.matchAll(/storage(?:\.(?:local|sync))?\.set\(([^;]*)/g)) {
      if (secretish.test(m[1])) hits.push(`${file}: ${m[0].slice(0, 80)}`);
    }
  }
  assert.deepEqual(hits, []);
});

// --- remove-glossary-add-word-lookup 7.2: lỗi đo trên Chrome thật (2026-11-26) --------------------------------------

test("Overlay nằm trên thanh điều khiển YouTube (z-index > 59), nếu không bấm từ sẽ trúng .ytp-chrome-bottom", () => {
  const css = fs.readFileSync(path.join(ROOT, "overlay.css"), "utf8");
  const block = (css.match(/\.vietsub-root\s*\{[^}]*\}/) || [""])[0];
  const z = Number((block.match(/z-index:\s*(\d+)/) || [])[1]);
  assert.ok(z > 59, `.vietsub-root z-index = ${z}`);
  assert.match(block, /pointer-events:\s*none/);
});

test("Chọn từ dùng pointer events: preventDefault trên pointerdown làm mất mousedown/mouseup", () => {
  const js = fs.readFileSync(path.join(ROOT, "content.js"), "utf8");
  for (const t of ["pointerdown", "pointerover"]) assert.match(js, new RegExp(`ui\\.en\\.addEventListener\\("${t}"`));
  assert.match(js, /document\.addEventListener\("pointerup", \(\) => finishSelection\(\)/);
  assert.doesNotMatch(js, /ui\.en\.addEventListener\("mouse(down|over|up)"/);
  assert.doesNotMatch(js, /document\.addEventListener\("mouseup"/);
});

test("Nút Tải lại trang nằm ở header, trước tab Phụ đề (thấy được ở mọi tab)", () => {
  const html = fs.readFileSync(path.join(ROOT, "popup.html"), "utf8");
  const header = (html.match(/<header>[\s\S]*?<\/header>/) || [""])[0];
  const reload = header.indexOf('id="header-reload"');
  assert.ok(reload > 0, "header thiếu #header-reload");
  assert.ok(reload < header.indexOf('id="tab-subs"'), "nút phải đứng trước tab Phụ đề");
  assert.match(fs.readFileSync(path.join(ROOT, "popup.js"), "utf8"), /const btnReload = \$\("header-reload"\)/);
});

test("Task 8.3: mô tả, header popup và README không còn nói khung thuật ngữ do server tạo", () => {
  const read = (f) => fs.readFileSync(path.join(__dirname, "..", f), "utf8");
  const manifest = JSON.parse(read("manifest.json"));
  assert.match(manifest.description, /tra nghĩa/);
  assert.doesNotMatch(manifest.description, /khung thuật ngữ/);
  const popup = read("popup.html");
  assert.doesNotMatch(popup, /Nghĩa tiếng Việt của thuật ngữ|EN, VI và khung thuật ngữ/);
  const readme = read("README.md");
  for (const old of ["Gợi ý nghĩa", "Loại trừ thuật ngữ", "glossary_overrides", "Thiếu thuật ngữ", "Tab **Câu (n)**, **Glossary (n)**"]) {
    assert.ok(!readme.includes(old), `README còn "${old}"`);
  }
  for (const tab of ["**Phụ đề**", "**Glossary**", "**Dịch vụ AI**"]) assert.ok(readme.includes(tab), `README thiếu tab ${tab}`);
  assert.match(readme, /## Tra từ trên phụ đề/);
});

test("Khung thuật ngữ rộng tới 90% như vùng phụ đề, nghĩa thường gặp không xuống dòng (nghiệm thu 10.2)", () => {
  const css = fs.readFileSync(path.join(ROOT, "overlay.css"), "utf8");
  const block = (css.match(/\.vietsub-terms\s*\{[^}]*\}/) || [""])[0];
  const w = Number((block.match(/max-width:\s*(\d+)%/) || [])[1]);
  assert.ok(w >= 90, `.vietsub-terms max-width = ${w}%`);
});

test("Bảng Kiểm tra có nút Chọn tất cả dùng selectAllInfo, rồi dịch lại chung một job (D129)", () => {
  const js = fs.readFileSync(path.join(ROOT, "panel.js"), "utf8");
  assert.match(js, /R\.selectAllInfo\(st\.report, st\.tab, st\.chip, st\.selected\)/);
  assert.match(js, /`Chọn tất cả \(\$\{all\.ids\.length\}\)`/);
  assert.match(js, /doRetranslate\(\[\.\.\.st\.selected\]\)/);
});

// --- add-voice-sub 4.4, 4.5 ------------------------------------------------------------------------------------------

test("Content script: mọi file có thật; voice-sub.js nạp sau cues.js và trước content.js", () => {
  const files = manifest.content_scripts[0].js;
  assert.deepEqual(files.filter((f) => !fs.existsSync(path.join(ROOT, f))), []);
  assert.equal(new Set(files).size, files.length);
  const at = files.indexOf("voice-sub.js");
  assert.ok(at > files.indexOf("cues.js"), "voice-sub.js phải đứng sau cues.js");
  assert.equal(files.at(-1), "content.js");
  assert.ok(at >= 0 && at < files.length - 1, "voice-sub.js phải đứng trước content.js");
});

test("Phát từ file giọng: content script nạp đủ module, mỗi file đứng sau file nó cần (add-voice-audio-file D198)", () => {
  const files = manifest.content_scripts[0].js;
  const order = ["cues.js", "voice-file.js", "voice-duck.js", "voice-sub.js", "voice-track.js", "content.js"].map((f) => files.indexOf(f));
  assert.ok(!order.includes(-1), `content_scripts thiếu file: ${order}`);
  assert.deepEqual([...order].sort((a, b) => a - b), order);
});

test("Content script không tạo kho file giọng: ở đó IndexedDB là của trang YouTube (D196)", () => {
  const files = manifest.content_scripts[0].js.filter((f) => f !== "voice-file.js"); // file này chỉ định nghĩa hàm
  assert.deepEqual(files.filter((f) => /createVoiceStore|createChunkHandler/.test(fs.readFileSync(path.join(ROOT, f), "utf8"))), []);
});

test("File giọng không thêm quyền hay bề mặt nào cho trang web: không web_accessible_resources, chỉ quyền storage", () => {
  assert.deepEqual(manifest.permissions, ["storage"]);
  assert.equal(manifest.web_accessible_resources, undefined);
});

test("Nút Voice sub: overlay.css phân biệt ba trạng thái và ẩn được dù YouTube ép display", () => {
  const css = fs.readFileSync(path.join(ROOT, "overlay.css"), "utf8");
  assert.match(css, /\.vietsub-voice-btn\.ytp-button\[hidden\]\s*\{\s*display:\s*none !important/);
  const rule = (state) => (css.match(new RegExp(`\\.vietsub-voice-btn\\[data-state="${state}"\\][^{]*\\{([^}]*)\\}`)) || [])[1];
  const rules = ["off", "preparing", "on"].map(rule);
  for (const r of rules) assert.ok(r && r.trim(), "thiếu quy tắc cho một trạng thái");
  assert.equal(new Set(rules).size, 3);
});

test("Mọi thanh kéo của popup được áp ngay khi kéo: popup.js và content.js cùng danh sách khoá", () => {
  const html = fs.readFileSync(path.join(ROOT, "popup.html"), "utf8");
  const ids = [...html.matchAll(/<input class="slider" type="range" id="(\w+)"/g)].map((m) => m[1]).sort();
  assert.ok(ids.includes("voiceDuck"));
  assert.match(html, /id="voiceDuck" min="0" max="100" step="5"/);
  const popup = fs.readFileSync(path.join(ROOT, "popup.js"), "utf8");
  const content = fs.readFileSync(path.join(ROOT, "content.js"), "utf8");
  const listed = (js) => JSON.parse(js.match(/for \(const key of (\["bottomOffset"[^\]]*\])\)/)[1]).sort();
  assert.deepEqual(listed(popup), ids);
  assert.deepEqual(listed(content), ids);
  assert.deepEqual([...popup.matchAll(/bindSlider\("(\w+)"\)/g)].map((m) => m[1]).sort(), ids);
});

// Chữ từ .srt, cues.json và server chỉ được đưa vào DOM bằng textContent/createTextNode. `cleanCueText` (cues.js) bỏ thẻ
// cho dễ đọc, không phải bộ lọc HTML an toàn; cảnh báo CodeQL js/incomplete-multi-character-sanitization ở đó
// được bỏ qua dựa vào điều kiện này.
test("mã chạy của extension không ghi chuỗi thành HTML", () => {
  const HTML_SINK = /innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|createContextualFragment|srcdoc|setHTML/;
  const files = fs.readdirSync(ROOT).filter((f) => /\.(js|html)$/.test(f));
  assert.ok(files.includes("cues.js") && files.includes("popup.js") && files.includes("content.js"));
  for (const file of files) {
    fs.readFileSync(path.join(ROOT, file), "utf8").split("\n").forEach((line, i) => {
      assert.ok(!HTML_SINK.test(line), `${file}:${i + 1} ghi HTML: ${line.trim()}`);
    });
  }
});
