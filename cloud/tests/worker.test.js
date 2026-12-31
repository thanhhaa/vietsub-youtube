// add-cloud-dashboard 7.2, 7.3: route, header và kiểm JWT Access của Worker. Không gọi mạng.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it, before } from "node:test";

import { SignJWT, createLocalJWKSet, exportJWK, generateKeyPair } from "jose";

import { DASHBOARD_CSP, handleRequest, verifyAccess } from "../src/worker.js";

const HTML = readFileSync(new URL("../../server/vietsub/static/dashboard.html", import.meta.url), "utf8");
const ORIGIN = "https://vietsub-dashboard.example.workers.dev";
const VID = "abc123def45";
const INDEX = JSON.stringify({ videos: [{ video_id: VID }], totals: { count: 1, duration: 60, cost_usd: 0.1 },
                               synced_at: "2026-11-25T08:30:00+07:00" });
const VI_DISPOSITION = "attachment; filename=\"Lec 1_ Dot product _ MIT [abc123def45].vi.srt\"; " +
  "filename*=UTF-8''Lec%201%EF%BC%9A%20Dot%20product%20%EF%BD%9C%20MIT%20%5Babc123def45%5D.vi.srt";

const OGG = new Uint8Array([0x4f, 0x67, 0x67, 0x53, 0x00, 0xff, 0x80, 0x0a]); // "OggS" kèm byte không phải UTF-8
const OGG_DISPOSITION = "attachment; filename=\"Intro to LLMs [abc123def45].vi.ogg\"; " +
  "filename*=UTF-8''Intro%20to%20LLMs%20%5Babc123def45%5D.vi.ogg";

/** R2 giả: ghi lại mọi key được `get`; không có put/delete. */
function fakeBucket(objects = {}) {
  const gets = [];
  return {
    gets,
    async get(key) {
      gets.push(key);
      const o = objects[key];
      if (!o) return null;
      return {
        body: o.body,
        httpEtag: '"etag-1"',
        text: async () => o.body,
        writeHttpMetadata(headers) {
          if (o.contentType) headers.set("Content-Type", o.contentType);
          if (o.contentDisposition) headers.set("Content-Disposition", o.contentDisposition);
        },
      };
    },
  };
}

function fullBucket() {
  return fakeBucket({
    "index.json": { body: INDEX, contentType: "application/json" },
    [`videos/${VID}/vi.srt`]: { body: "1\n00:00:01,000 --> 00:00:02,000\nXin chào\n",
      contentType: "application/x-subrip; charset=utf-8", contentDisposition: VI_DISPOSITION },
    [`videos/${VID}/vi.ogg`]: { body: OGG, contentType: "audio/ogg", contentDisposition: OGG_DISPOSITION },
  });
}

const allow = async () => true;

function call(path, { method = "GET", bucket = fullBucket(), verify = allow, headers = {}, env = {} } = {}) {
  const request = new Request(ORIGIN + path, { method, headers });
  return handleRequest(request, { BUCKET: bucket, ...env }, { html: HTML, verify });
}

describe("Route của Worker", () => {
  it("/ chuyển hướng tới /dashboard", async () => {
    const r = await call("/");
    assert.equal(r.status, 302);
    assert.equal(r.headers.get("Location"), "/dashboard");
  });

  it("/dashboard trả đúng dashboard.html kèm header bảo mật", async () => {
    const r = await call("/dashboard");
    assert.equal(r.status, 200);
    assert.equal(await r.text(), HTML);
    assert.match(r.headers.get("Content-Type"), /^text\/html/);
    assert.equal(r.headers.get("Content-Security-Policy"), DASHBOARD_CSP);
    assert.equal(r.headers.get("Cache-Control"), "private, no-cache");
    assert.equal(r.headers.get("X-Robots-Tag"), "noindex");
  });

  it("/videos trả index.json", async () => {
    const bucket = fullBucket();
    const r = await call("/videos", { bucket });
    assert.equal(r.status, 200);
    assert.deepEqual(await r.json(), JSON.parse(INDEX));
    assert.equal(r.headers.get("Content-Type"), "application/json");
    assert.equal(r.headers.get("Cache-Control"), "private, no-cache");
    assert.deepEqual(bucket.gets, ["index.json"]);
  });

  it("chưa đồng bộ lần nào: /videos trả danh sách rỗng", async () => {
    const r = await call("/videos", { bucket: fakeBucket() });
    assert.equal(r.status, 200);
    const body = await r.json();
    assert.deepEqual(body.videos, []);
    assert.equal(body.totals.count, 0);
  });

  for (const [method, path] of [["POST", "/videos"], ["PUT", `/videos/${VID}/files/vi.srt`],
                                ["DELETE", `/videos/${VID}/files/vi.srt`], ["PATCH", "/dashboard"]]) {
    it(`${method} ${path} trả 405 và không đụng R2`, async () => {
      const bucket = fullBucket();
      const r = await call(path, { method, bucket });
      assert.equal(r.status, 405);
      assert.equal(r.headers.get("X-Robots-Tag"), "noindex");
      assert.deepEqual(bucket.gets, []);
    });
  }

  for (const path of ["/jobs", "/health", "/subs/abc123def45", "/dashboard/", "/videos/abc123def45",
                      "/index.json"]) {
    it(`đường dẫn lạ ${path} trả 404`, async () => {
      const bucket = fullBucket();
      const r = await call(path, { bucket });
      assert.equal(r.status, 404);
      assert.equal(r.headers.get("X-Robots-Tag"), "noindex");
      assert.deepEqual(bucket.gets, []);
    });
  }

  it("HEAD giống GET nhưng không có body", async () => {
    for (const path of ["/dashboard", "/videos", `/videos/${VID}/files/vi.srt`]) {
      const get = await call(path);
      const head = await call(path, { method: "HEAD" });
      assert.equal(head.status, 200, path);
      assert.equal(head.headers.get("Content-Type"), get.headers.get("Content-Type"), path);
      assert.equal(await head.text(), "", path);
      assert.equal(head.body, null, path);
    }
  });
});

describe("Tải file từ Worker", () => {
  it("trả file với Content-Type và Content-Disposition đã lưu", async () => {
    const bucket = fullBucket();
    const r = await call(`/videos/${VID}/files/vi.srt`, { bucket });
    assert.equal(r.status, 200);
    assert.match(await r.text(), /Xin chào/);
    assert.equal(r.headers.get("Content-Type"), "application/x-subrip; charset=utf-8");
    assert.equal(r.headers.get("Content-Disposition"), VI_DISPOSITION);
    assert.equal(r.headers.get("X-Robots-Tag"), "noindex");
    assert.deepEqual(bucket.gets, [`videos/${VID}/vi.srt`]);
  });

  it("file giọng: trả nguyên từng byte với header đã lưu", async () => {
    const bucket = fullBucket();
    const r = await call(`/videos/${VID}/files/vi.ogg`, { bucket });
    assert.equal(r.status, 200);
    assert.deepEqual(new Uint8Array(await r.arrayBuffer()), OGG);
    assert.equal(r.headers.get("Content-Type"), "audio/ogg");
    assert.equal(r.headers.get("Content-Disposition"), OGG_DISPOSITION);
    assert.deepEqual(bucket.gets, [`videos/${VID}/vi.ogg`]);
  });

  it("file chưa có trên R2 trả 404", async () => {
    const r = await call(`/videos/${VID}/files/en.srt`);
    assert.equal(r.status, 404);
    const voice = await call(`/videos/${VID}/files/vi.ogg`, { bucket: fakeBucket() });
    assert.equal(voice.status, 404);
  });

  for (const name of ["index.json", "..%2F..%2Findex.json", "meta.json", "review.md", "track.ogg", "%2E%2E"]) {
    it(`không đọc object khác: ${name} trả 404`, async () => {
      const bucket = fullBucket();
      const r = await call(`/videos/${VID}/files/${name}`, { bucket });
      assert.equal(r.status, 404);
      assert.deepEqual(bucket.gets, []);
    });
  }

  it("đường dẫn có ../ được chuẩn hoá thành route khác, không đọc object", async () => {
    const bucket = fullBucket();
    const r = await call(`/videos/${VID}/files/../../index.json`, { bucket });
    assert.equal(r.status, 404);
    assert.deepEqual(bucket.gets, []);
  });

  for (const id of ["abc", "abc123def45x", "abc123def4!", "%2E%2E%2Findex"]) {
    it(`ID không hợp lệ ${id} trả 422`, async () => {
      const bucket = fullBucket();
      const r = await call(`/videos/${id}/files/vi.srt`, { bucket });
      assert.equal(r.status, 422);
      assert.deepEqual(bucket.gets, []);
    });
  }
});

describe("Kiểm JWT của Cloudflare Access", () => {
  const TEAM = "https://vietsub-test.cloudflareaccess.com";
  const AUD = "aud-of-the-access-app";
  const env = { TEAM_DOMAIN: TEAM, POLICY_AUD: AUD };
  let key;
  let otherKey;
  let jwks;

  before(async () => {
    key = await generateKeyPair("RS256");
    otherKey = await generateKeyPair("RS256");
    const jwk = { ...(await exportJWK(key.publicKey)), kid: "k1", alg: "RS256" };
    jwks = createLocalJWKSet({ keys: [jwk] });
  });

  async function token({ signer = key.privateKey, aud = AUD, iss = TEAM, exp = "5m" } = {}) {
    return new SignJWT({ email: "owner@example.com" })
      .setProtectedHeader({ alg: "RS256", kid: "k1" })
      .setIssuer(iss)
      .setAudience(aud)
      .setIssuedAt()
      .setExpirationTime(exp)
      .sign(signer);
  }

  function withJwt(path, jwt, { method = "GET", envOverride = env, bucket = fullBucket() } = {}) {
    const headers = jwt ? { "Cf-Access-Jwt-Assertion": jwt } : {};
    return call(path, { method, headers, bucket, env: envOverride,
                        verify: (req, e) => verifyAccess(req, e, jwks) });
  }

  async function assertForbidden(response, bucket) {
    assert.equal(response.status, 403);
    assert.equal(response.headers.get("X-Robots-Tag"), "noindex");
    const body = await response.text();
    assert.ok(!body.includes(VID) && !body.includes("videos"), body);
    if (bucket) assert.deepEqual(bucket.gets, []);
  }

  it("JWT hợp lệ thì vào được", async () => {
    const r = await withJwt("/videos", await token());
    assert.equal(r.status, 200);
  });

  it("không có header thì 403, không đọc R2", async () => {
    const bucket = fullBucket();
    await assertForbidden(await withJwt("/videos", null, { bucket }), bucket);
  });

  it("chữ ký bằng khoá khác thì 403", async () => {
    await assertForbidden(await withJwt("/videos", await token({ signer: otherKey.privateKey })));
  });

  it("JWT hết hạn thì 403", async () => {
    const past = Math.floor(Date.now() / 1000) - 60;
    await assertForbidden(await withJwt("/videos", await token({ exp: past })));
  });

  it("sai audience thì 403", async () => {
    await assertForbidden(await withJwt("/videos", await token({ aud: "another-access-app" })));
  });

  it("sai issuer thì 403", async () => {
    await assertForbidden(await withJwt("/videos", await token({ iss: "https://evil.cloudflareaccess.com" })));
  });

  it("thiếu POLICY_AUD thì 403 cả với JWT hợp lệ", async () => {
    const jwt = await token();
    await assertForbidden(await withJwt("/dashboard", jwt, { envOverride: { TEAM_DOMAIN: TEAM } }));
    await assertForbidden(await withJwt("/dashboard", jwt, { envOverride: { POLICY_AUD: AUD } }));
  });

  it("POST không JWT thì 403 (kiểm trước 405)", async () => {
    await assertForbidden(await withJwt("/videos", null, { method: "POST" }));
  });

  it("đường dẫn lạ không JWT thì 403 (kiểm trước 404)", async () => {
    await assertForbidden(await withJwt("/jobs", null));
  });

  it("TEAM_DOMAIN có dấu / cuối vẫn khớp issuer", async () => {
    const r = await withJwt("/videos", await token(), { envOverride: { TEAM_DOMAIN: TEAM + "/", POLICY_AUD: AUD } });
    assert.equal(r.status, 200);
  });

  it("TEAM_DOMAIN có nhiều dấu / cuối vẫn khớp issuer", async () => {
    const r = await withJwt("/videos", await token(), { envOverride: { TEAM_DOMAIN: TEAM + "///", POLICY_AUD: AUD } });
    assert.equal(r.status, 200);
  });

  it("TEAM_DOMAIN có chuỗi / rất dài ở giữa: từ chối ngay, không chạy O(n²) (CodeQL js/polynomial-redos)", async () => {
    const jwt = await token();
    const started = performance.now();
    await assertForbidden(await withJwt("/videos", jwt, {
      envOverride: { TEAM_DOMAIN: TEAM + "/".repeat(200_000) + "x", POLICY_AUD: AUD },
    }));
    const elapsed = performance.now() - started;
    assert.ok(elapsed < 1000, `mất ${Math.round(elapsed)} ms`);
  });
});
