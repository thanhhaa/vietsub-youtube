// Worker chỉ đọc phục vụ dashboard vietsub từ R2 (add-cloud-dashboard D91–D93).
//
// Mọi request đi qua verifyAccess (JWT của Cloudflare Access, D92) trước khi tới route nào.
// Route: GET|HEAD /, /dashboard, /videos, /videos/{id}/files/{name}. Không có route ghi.
// File này không import dashboard.html để chạy được trong `node --test`; entry `index.js`
// đóng gói HTML (module Text) rồi gọi createWorker(html).

import { createRemoteJWKSet, jwtVerify } from "jose";

// Phải giống nguyên văn DASHBOARD_CSP trong server/vietsub/api.py (test_cloud_worker.py kiểm).
export const DASHBOARD_CSP = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' https://i.ytimg.com";

export const INDEX_KEY = "index.json";
export const FILE_NAMES = new Set(["en.srt", "vi.srt", "cues.json", "vi.ogg"]);
const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/; // cùng quy tắc với server/vietsub/ids.py
const FILE_ROUTE = /^\/videos\/([^/]+)\/files\/([^/]+)$/;
const EMPTY_LIBRARY = { videos: [], totals: { count: 0, duration: 0, cost_usd: 0 } };
const NO_CACHE = "private, no-cache";

function respond(request, body, status, headers = {}) {
  const h = new Headers(headers);
  h.set("X-Robots-Tag", "noindex");
  return new Response(request.method === "HEAD" ? null : body, { status, headers: h });
}

function text(request, body, status, headers = {}) {
  return respond(request, body, status, { "Content-Type": "text/plain; charset=utf-8", ...headers });
}

function json(request, body, status, headers = {}) {
  return respond(request, typeof body === "string" ? body : JSON.stringify(body), status,
    { "Content-Type": "application/json", ...headers });
}

// JWKS từ xa: tạo một lần cho mỗi isolate (theo TEAM_DOMAIN).
let remoteJwks = null;
let remoteJwksDomain = null;

function teamDomain(env) {
  const raw = String(env.TEAM_DOMAIN || "");
  let end = raw.length;
  while (end > 0 && raw[end - 1] === "/") end -= 1; // không dùng /\/+$/: O(n²) với chuỗi "/" dài
  return raw.slice(0, end);
}

function defaultJwks(env) {
  const domain = teamDomain(env);
  if (remoteJwks === null || remoteJwksDomain !== domain) {
    remoteJwks = createRemoteJWKSet(new URL(`${domain}/cdn-cgi/access/certs`));
    remoteJwksDomain = domain;
  }
  return remoteJwks;
}

/**
 * true khi request có JWT Access hợp lệ: chữ ký đúng khoá của team, còn hạn, đúng issuer
 * (TEAM_DOMAIN) và audience (POLICY_AUD). Thiếu cấu hình hay thiếu header → false (D92).
 */
export async function verifyAccess(request, env, jwks = undefined) {
  const domain = teamDomain(env);
  const audience = env.POLICY_AUD;
  if (!domain || !audience) return false;
  const token = request.headers.get("Cf-Access-Jwt-Assertion");
  if (!token) return false;
  try {
    await jwtVerify(token, jwks ?? defaultJwks(env), { issuer: domain, audience });
    return true;
  } catch {
    return false;
  }
}

/**
 * Xử lý một request. `html`: nội dung dashboard.html; `verify(request, env)`: hàm kiểm tra truy cập
 * (mặc định verifyAccess) — test truyền vào để không gọi mạng.
 */
export async function handleRequest(request, env, { html, verify = verifyAccess } = {}) {
  if (!(await verify(request, env))) {
    return text(request, "Forbidden", 403); // trước mọi route, kể cả 404/405
  }
  if (request.method !== "GET" && request.method !== "HEAD") {
    return text(request, "Method Not Allowed", 405, { Allow: "GET, HEAD" });
  }
  const { pathname } = new URL(request.url);

  if (pathname === "/") {
    return respond(request, null, 302, { Location: "/dashboard" });
  }
  if (pathname === "/dashboard") {
    return respond(request, html, 200, {
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy": DASHBOARD_CSP,
      "Cache-Control": NO_CACHE,
    });
  }
  if (pathname === "/videos") {
    const index = await env.BUCKET.get(INDEX_KEY);
    // chưa đồng bộ lần nào → danh sách rỗng, không phải lỗi (D93)
    const body = index === null ? EMPTY_LIBRARY : await index.text();
    return json(request, body, 200, { "Cache-Control": NO_CACHE });
  }
  const match = FILE_ROUTE.exec(pathname);
  if (match) {
    const [, id, name] = match;
    if (!VIDEO_ID.test(id)) {
      return json(request, { detail: `ID video không hợp lệ: ${id}` }, 422);
    }
    if (!FILE_NAMES.has(name)) {
      return text(request, "Not Found", 404); // danh sách cố định: không đọc object nào khác
    }
    const object = await env.BUCKET.get(`videos/${id}/${name}`);
    if (object === null) return text(request, "Not Found", 404);
    const headers = new Headers();
    object.writeHttpMetadata(headers); // Content-Type, Content-Disposition tính sẵn trên Mac (D89)
    if (object.httpEtag) headers.set("ETag", object.httpEtag);
    return respond(request, object.body, 200, headers);
  }
  return text(request, "Not Found", 404);
}

export function createWorker(html) {
  return {
    fetch(request, env) {
      return handleRequest(request, env, { html });
    },
  };
}
