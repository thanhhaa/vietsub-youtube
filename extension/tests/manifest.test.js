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
  for (const host of ["api.openai.com", "api.deepgram.com", "api.rev.ai", "api.assemblyai.com"]) {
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
