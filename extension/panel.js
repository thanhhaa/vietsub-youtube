/*
 * Bảng "Kiểm tra bản dịch" (add-translation-review, design D35): side panel cố định bên phải trang
 * xem video, trong Shadow DOM (cô lập CSS hai chiều với YouTube), gắn vào `document.body`
 * (không hiện ở toàn màn hình — non-goal).
 *
 *   const panel = self.VietsubPanel.create({ send, getVideo, onChanged });
 *   panel.setVideo(videoId | null); panel.open(); panel.close(); panel.isOpen();
 *
 * - `send(msg)` → Promise<{ok, result|error}> (message tới background/api.js).
 * - `getVideo()` → phần tử <video> để tua khi bấm mốc thời gian.
 * - `onChanged()` → Promise; gọi sau thao tác làm đổi bản dịch/glossary (content tải lại phụ đề).
 *
 * Mọi thao tác tốn phí hoặc sửa dữ liệu đi qua thanh xác nhận trong panel và CHỈ gửi request khi
 * bấm Accept (không dùng confirm()/alert()). Dữ liệu từ server chỉ được gán qua textContent.
 *
 * Xung đột cho phép/luôn dịch (improve-extension-ux, D44): thanh xác nhận của "Luôn cho phép",
 * "Luôn dịch", "Loại trừ", "Loại trừ thuật ngữ" nêu xung đột theo `report.excluded`/`allowlist`/
 * `builtin_allow` (so ở client, không gọi mạng); xung đột có sẵn trong file hiện thành dải cảnh báo
 * dưới header (không tính vào số đếm), mỗi dòng có "Giữ luôn dịch" / "Giữ cho phép".
 */
(function (root) {
  "use strict";

  const R = root.VietsubReview;
  const POLL_MS = 2000;
  const SERVER_HINT = "Khởi động server: mở Terminal, vào thư mục server/ của bản vietsub đang dùng (repo hoặc worktree) rồi chạy\nuv run vietsub serve";

  const CSS = `
:host { all: initial; }
* { box-sizing: border-box; }
.trigger { position: fixed; right: 0; top: 35%; height: 30%; width: 24px; z-index: 2300;
  display: flex; align-items: center; justify-content: flex-end; pointer-events: auto; }
.trigger[hidden], .panel[hidden], [hidden] { display: none !important; }
.fab { position: relative; width: 44px; height: 44px; margin-right: 4px; border-radius: 50%; border: 0;
  background: rgba(28,28,30,.92); color: #fff; font: 600 13px/1 system-ui, sans-serif; cursor: pointer;
  box-shadow: 0 2px 10px rgba(0,0,0,.4); opacity: 0; transform: translateX(28px);
  transition: opacity .15s, transform .15s; }
.trigger:hover .fab, .fab:focus-visible { opacity: 1; transform: none; }
.edge { position: absolute; right: 0; top: 0; bottom: 0; width: 4px; border-radius: 4px 0 0 4px;
  background: rgba(255,200,0,.55); }
.edge.clean { background: rgba(120,200,140,.35); }
.badge { position: absolute; top: -4px; right: -4px; min-width: 18px; height: 18px; padding: 0 4px;
  border-radius: 9px; background: #e53935; color: #fff; font: 600 11px/18px system-ui, sans-serif; }
.panel { position: fixed; right: 0; top: 50%; transform: translateY(-50%); z-index: 2301;
  width: min(380px, calc(100vw - 24px)); height: min(72vh, 650px); display: flex; flex-direction: column;
  border-radius: 16px 0 0 16px; background: rgba(24,24,27,.94); color: #eee; backdrop-filter: blur(8px);
  box-shadow: -4px 0 24px rgba(0,0,0,.45); font: 13px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
header { padding: 10px 12px 6px; border-bottom: 1px solid #333; }
.title { display: flex; align-items: center; gap: 8px; }
.title h2 { margin: 0; font-size: 15px; font-weight: 600; flex: 1; }
.total { color: #bbb; font-size: 12px; }
button { font: inherit; color: inherit; }
.x { border: 0; background: none; font-size: 20px; line-height: 1; cursor: pointer; color: #ccc; padding: 0 4px; }
.tabs { display: flex; gap: 4px; margin-top: 8px; }
.tab { flex: 1; border: 1px solid #444; background: none; border-radius: 6px; padding: 4px 0; cursor: pointer; color: #ccc; }
.tab.on { background: #3a3a40; color: #fff; border-color: #666; }
.chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.chip { border: 1px solid #444; background: none; border-radius: 12px; padding: 1px 8px; font-size: 12px; cursor: pointer; color: #ccc; }
.chip.on { background: #f5c518; border-color: #f5c518; color: #111; }
.list { flex: 1; overflow-y: auto; padding: 6px 10px; }
.msg { padding: 24px 8px; text-align: center; color: #bbb; white-space: pre-line; }
.item { border-bottom: 1px solid #333; padding: 8px 0; }
.row1 { display: flex; align-items: center; gap: 6px; }
.time { border: 0; background: #2f2f35; border-radius: 4px; padding: 1px 6px; cursor: pointer; color: #8ab4f8;
  font-variant-numeric: tabular-nums; }
.kind { font-size: 11px; padding: 0 6px; border-radius: 8px; background: #444; color: #ddd; }
.term { font-weight: 600; }
.src { font-size: 11px; color: #999; }
.en { color: #aaa; margin-top: 3px; }
.vi { margin-top: 2px; }
mark { background: rgba(245,197,24,.35); color: #fff; border-radius: 2px; padding: 0 1px; }
.issue { margin-top: 4px; padding: 4px 6px; border-left: 2px solid #f5c518; background: rgba(255,255,255,.03); }
.issue .why { color: #ddd; }
.btns { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
.btn { border: 1px solid #555; background: #2a2a2f; border-radius: 5px; padding: 2px 8px; font-size: 12px; cursor: pointer; }
.btn:hover { background: #34343a; }
.btn.paid { border-color: #a37d00; }
.btn:disabled { opacity: .45; cursor: default; }
textarea { width: 100%; min-height: 48px; margin-top: 4px; resize: vertical; font: inherit; color: #eee;
  background: #1b1b1f; border: 1px solid #555; border-radius: 5px; padding: 4px 6px; }
.warn { color: #f7b267; font-size: 12px; margin-top: 2px; }
.bar { border-top: 1px solid #333; padding: 8px 12px; display: flex; align-items: center; gap: 8px; }
.bar .grow { flex: 1; }
.confirm { border-top: 1px solid #a37d00; background: rgba(245,197,24,.08); padding: 8px 12px; }
.confirm .what { font-weight: 600; }
.confirm .scope { color: #ccc; font-size: 12px; margin-top: 2px; white-space: pre-line; }
.confirm .cost { color: #f5c518; font-size: 12px; margin-top: 2px; }
.accept { background: #f5c518; color: #111; border: 0; border-radius: 5px; padding: 4px 12px; font-weight: 600; cursor: pointer; }
.status { padding: 6px 12px; font-size: 12px; color: #ccc; border-top: 1px solid #333; white-space: pre-line; }
.conflicts { padding: 6px 12px; border-bottom: 1px solid #5c4600; background: rgba(247,178,103,.08); }
.conflict { padding: 4px 0; }
.conflict + .conflict { border-top: 1px dashed #4a3a10; }
.conflict .why { color: #f7b267; font-size: 12px; }
.btn-main { border: 0; border-radius: 5px; padding: 3px 10px; font-size: 12px; font-weight: 600; cursor: pointer;
  background: #f5c518; color: #111; }
.btn-main:disabled { opacity: .45; cursor: default; }
.status.err { color: #f28b82; }
.status.ok { color: #81c995; }
input[type=checkbox] { margin: 0; }
`;

  function create({ send, getVideo, onChanged }) {
    const host = document.createElement("div");
    host.id = "vietsub-review-host";
    const shadow = host.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = CSS;
    shadow.appendChild(style);

    const st = {
      videoId: null,
      session: 0,
      open: false,
      report: null,
      error: null, // {kind, message, serverUrl, status}
      loading: false,
      tab: "sentences",
      chip: null,
      selected: new Set(), // id câu chọn để dịch lại
      drafts: new Map(), // "term:<en>" | "add:<phrase>" → nội dung ô nghĩa
      adding: new Set(), // cụm đang mở ô "Thêm vào glossary"
      hints: new Map(), // cụm/term → {reasons, words} của gợi ý mô hình
      pending: null, // thanh xác nhận {what, scope, cost, run}
      busy: false,
      status: null, // {text, cls}
      reopen: false, // bảng đang mở lúc chuyển video → mở lại cho video mới (nếu đã dịch)
    };

    // ------------------------------------------------------------ DOM khung

    const h = (tag, cls, text) => {
      const n = document.createElement(tag);
      if (cls) n.className = cls;
      if (text !== undefined) n.textContent = text;
      return n;
    };
    const button = (cls, text, onClick, title) => {
      const b = h("button", cls, text);
      b.type = "button";
      if (title) b.title = title;
      b.addEventListener("click", (e) => {
        e.stopPropagation();
        onClick(e);
      });
      return b;
    };

    const trigger = h("div", "trigger");
    trigger.hidden = true;
    const edge = h("div", "edge");
    const fab = button("fab", "VI", () => open());
    fab.setAttribute("aria-label", "Mở bảng Kiểm tra bản dịch");
    const badge = h("span", "badge");
    fab.appendChild(badge);
    trigger.append(edge, fab);

    const panel = h("section", "panel");
    panel.hidden = true;
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", "Kiểm tra bản dịch");
    const header = h("header");
    const titleRow = h("div", "title");
    const total = h("span", "total");
    titleRow.append(h("h2", null, "Kiểm tra bản dịch"), total, button("x", "×", () => close(), "Đóng (Esc)"));
    const tabs = h("div", "tabs");
    const chips = h("div", "chips");
    header.append(titleRow, tabs, chips);
    const conflictBar = h("div", "conflicts");
    conflictBar.setAttribute("role", "alert");
    const list = h("div", "list");
    const actionBar = h("div", "bar");
    const confirmBar = h("div", "confirm");
    const statusLine = h("div", "status");
    panel.append(header, conflictBar, list, actionBar, confirmBar, statusLine);
    shadow.append(trigger, panel);

    function attach() {
      if (!host.isConnected && document.body) document.body.appendChild(host);
    }

    // ------------------------------------------------------------ dữ liệu

    async function load() {
      const session = st.session;
      const videoId = st.videoId;
      if (!videoId) return;
      st.loading = true;
      render();
      const res = await send({ type: "getReview", videoId });
      if (session !== st.session) return;
      st.loading = false;
      if (res.ok) {
        st.report = res.result;
        st.error = null;
        const ids = new Set((st.report.sentences || []).map((r) => r.id));
        for (const id of [...st.selected]) if (!ids.has(id)) st.selected.delete(id);
      } else {
        st.report = null;
        st.error = res.error;
      }
      render();
    }

    /**
     * Đổi video. `remember=true` (đang chuyển trang): nếu bảng đang mở thì mở lại cho video kế tiếp
     * khi video đó có phụ đề; video kế tiếp chưa dịch (`setVideo(null)`) thì bảng đóng hẳn.
     */
    function setVideo(videoId, remember = false) {
      if (!videoId) st.reopen = remember && (st.open || st.reopen);
      if (videoId === st.videoId) {
        if (videoId) attach();
        return;
      }
      st.session += 1;
      st.videoId = videoId || null;
      st.report = null;
      st.error = null;
      st.selected.clear();
      st.drafts.clear();
      st.adding.clear();
      st.hints.clear();
      st.pending = null;
      st.busy = false;
      st.status = null;
      st.tab = "sentences";
      st.chip = null;
      if (!st.videoId) {
        st.open = false;
        render();
        return;
      }
      attach();
      if (st.reopen) {
        st.open = true;
        st.reopen = false;
      }
      load();
    }

    function open() {
      if (!st.videoId) return false;
      attach();
      st.open = true;
      render();
      load();
      return true;
    }

    function close() {
      st.open = false;
      st.reopen = false;
      st.pending = null;
      render();
    }

    // ------------------------------------------------------------ thao tác

    function ask(what, scope, cost, run) {
      st.pending = { what, scope, cost, run };
      render();
    }

    function setStatus(text, cls) {
      st.status = text ? { text, cls: cls || "" } : null;
      render();
    }

    function errorText(error) {
      if (!error) return "lỗi không rõ";
      if (error.kind === "unreachable") return `Không kết nối được server vietsub.\n${SERVER_HINT}`;
      if (error.status === 409) return "Video đang có job chưa xong — đợi job xong rồi thử lại.";
      return error.message || "lỗi không rõ";
    }

    /** Gửi request ghi (sau Accept); trả kết quả hoặc null khi lỗi (đã hiện lỗi). */
    async function write(msg, doing) {
      const session = st.session;
      st.busy = true;
      setStatus(doing);
      const res = await send(msg);
      if (session !== st.session) return null;
      st.busy = false;
      if (!res.ok) {
        setStatus(`Lỗi: ${errorText(res.error)}`, "err");
        return null;
      }
      return res.result;
    }

    /** Poll job tới khi xong; trả job `done` hoặc null. */
    async function waitJob(jobId, label) {
      const session = st.session;
      st.busy = true;
      for (;;) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        if (session !== st.session) return null;
        const res = await send({ type: "getJob", jobId });
        if (session !== st.session) return null;
        if (!res.ok) {
          st.busy = false;
          setStatus(`Lỗi: ${errorText(res.error)}`, "err");
          return null;
        }
        const job = res.result;
        if (job.status === "done") {
          st.busy = false;
          return job;
        }
        if (job.status === "error") {
          st.busy = false;
          setStatus(`${label} thất bại: ${job.message || "lỗi không rõ"}\nChi phí đã tốn: ${R.formatActualCost(job.cost_usd)}`, "err");
          return null;
        }
        setStatus(`${label}… ${Math.round((job.progress || 0) * 100)}% · ${R.formatActualCost(job.cost_usd)}`);
      }
    }

    async function changed() {
      try {
        await onChanged();
      } catch (_) {
        /* content tự báo lỗi tải phụ đề */
      }
      await load();
    }

    function doRetranslate(ids) {
      const { ids: payload } = R.retranslatePayload(ids);
      if (!payload.length) return;
      const est = R.estimateRetranslate(st.report && st.report.estimate, payload.length);
      const preview = payload.slice(0, 12).join(", ") + (payload.length > 12 ? ", …" : "");
      ask(`Dịch lại ${payload.length} câu`, `Câu: ${preview}\nCâu khác giữ nguyên. Chi phí ước tính, chi phí thực hiện khi xong.`, est, async () => {
        const created = await write({ type: "retranslate", videoId: st.videoId, ids: payload }, `Đang gửi yêu cầu dịch lại ${payload.length} câu…`);
        if (!created) return;
        const job = await waitJob(created.job_id, `Dịch lại ${payload.length} câu`);
        if (!job) return changed();
        st.selected.clear();
        setStatus(`Đã dịch lại ${payload.length} câu — chi phí thực ${R.formatActualCost(job.cost_usd)}`, "ok");
        await changed();
      });
    }

    function doSuggest(phrases) {
      const est = R.estimateSuggest(st.report && st.report.estimate, phrases.length);
      ask(`Gợi ý nghĩa cho ${phrases.map((p) => `“${p}”`).join(", ")}`, "Mô hình đề xuất nghĩa; bạn sửa được trước khi lưu. Chưa ghi gì vào glossary.", est, async () => {
        const created = await write({ type: "suggest", videoId: st.videoId, phrases }, "Đang gửi yêu cầu gợi ý nghĩa…");
        if (!created) return;
        const job = await waitJob(created.job_id, "Gợi ý nghĩa");
        if (!job) return;
        for (const item of (job.result && job.result.items) || []) {
          const key = st.adding.has(item.en) ? `add:${item.en}` : `term:${item.en}`;
          st.drafts.set(key, item.vi);
          st.hints.set(item.en, { reasons: item.reasons || [], words: item.words || [] });
        }
        setStatus(`Đã có gợi ý — sửa nếu cần rồi bấm Lưu. Chi phí thực ${R.formatActualCost(job.cost_usd)}`, "ok");
      });
    }

    function doSaveGlossary(entries, exclude, what, note) {
      const payload = R.glossaryPayload(entries, exclude);
      if (!payload.terms.length && !payload.exclude.length) return setStatus("Nghĩa đang trống.", "err");
      const lines = [
        ...payload.terms.map((t) => `${t.en} — ${t.vi}`),
        ...payload.exclude.map((w) => `${w}: ~ (luôn dịch sang tiếng Việt)`),
      ];
      if (note) lines.push(note);
      // D44: từ luôn dịch đang được cho phép → Accept gỡ khỏi danh sách cho phép (`unallow`)
      const clash = R.excludeConflicts(payload.exclude, st.report);
      lines.push(...clash.lines);
      const msg = { type: "saveGlossary", videoId: st.videoId, ...payload };
      if (clash.unallow.length) msg.unallow = clash.unallow;
      const files = clash.unallow.length ? "glossary_overrides.yaml và english_allowlist.yaml (có bản .bak)" : "glossary_overrides.yaml (có bản .bak)";
      ask(what, `${lines.join("\n")}\nGhi vào ${files} rồi áp lại glossary — không tốn phí.`, null, async () => {
        const report = await write(msg, "Đang ghi glossary…");
        if (!report) return;
        for (const t of payload.terms) {
          st.adding.delete(t.en);
          st.drafts.delete(`add:${t.en}`);
          st.drafts.delete(`term:${t.en}`);
          st.hints.delete(t.en);
        }
        st.report = report;
        setStatus("Đã ghi glossary.", "ok");
        await changed();
      });
    }

    /** "Loại trừ thuật ngữ" từ vấn đề `missing_term` (D37): ghi `term: ~`, hết báo thiếu ở mọi câu. */
    function doExcludeTerm(term) {
      const n = R.termIssueCount(st.report, term);
      doSaveGlossary([], [term], `Loại “${term}” khỏi glossary — ${n} câu đang báo thiếu thuật ngữ này`,
        "Nếu file ghi đè đã có nghĩa của thuật ngữ này, nghĩa đó bị thay bằng ~.");
    }

    function doIgnore(issue, ignored) {
      ask(ignored ? "Bỏ qua vấn đề này" : "Khôi phục vấn đề này", `${R.describeIssue(issue)}\nChỉ áp dụng cho video này — không tốn phí.`, null, async () => {
        const report = await write({ type: "setIgnored", videoId: st.videoId, key: issue.key, ignored }, ignored ? "Đang bỏ qua…" : "Đang khôi phục…");
        if (!report) return;
        st.report = report;
        setStatus(ignored ? "Đã bỏ qua." : "Đã khôi phục.", "ok");
      });
    }

    function doAllow(word, what) {
      // D44: từ đang `từ: ~` → nêu xung đột, Accept gỡ luôn mục đó (resolve) rồi áp lại glossary
      const clash = R.allowConflict(word, st.report);
      const scope = ["Không báo từ này cho MỌI video (ghi vào english_allowlist.yaml) — không tốn phí.", ...clash.lines];
      const msg = clash.resolve ? { type: "allowWord", word, resolve: true, videoId: st.videoId } : { type: "allowWord", word };
      ask(what || `Luôn cho phép “${word}”`, scope.join("\n"), null, async () => {
        const res = await write(msg, "Đang ghi danh sách cho phép…");
        if (!res) return;
        const removed = res.unexcluded || [];
        const done = res.added ? `Đã cho phép “${word}”.` : `“${word}” đã có trong danh sách.`;
        setStatus(removed.length ? `${done} Đã gỡ ${removed.map((x) => `“${x}: ~”`).join(", ")} khỏi file ghi đè.` : done, "ok");
        if (removed.length) await changed(); // glossary đã được áp lại → tải lại phụ đề
        else await load();
      });
    }

    /** Dải cảnh báo xung đột có sẵn trong file (D44): không đổi số đếm, hiện ở mọi tab. */
    function renderConflicts() {
      conflictBar.replaceChildren();
      const conflicts = (st.report && st.report.conflicts) || [];
      conflictBar.hidden = conflicts.length === 0;
      for (const c of conflicts) {
        const row = h("div", "conflict");
        const same = c.allow === c.excluded;
        row.appendChild(h("div", "why", same
          ? `“${c.allow}” vừa được cho phép vừa được đánh dấu luôn dịch (\`${c.excluded}: ~\`) — hiện danh sách cho phép đang thắng.`
          : `“${c.allow}” (được cho phép) trùng “${c.excluded}: ~” (luôn dịch) — hiện danh sách cho phép đang thắng.`));
        row.appendChild(btnRow(
          button("btn-main", "Giữ luôn dịch", () => doSaveGlossary([], [c.excluded], `Giữ luôn dịch “${c.excluded}”`),
            "Gỡ khỏi danh sách cho phép, giữ mục `từ: ~`"),
          button("btn", "Giữ cho phép", () => doAllow(c.allow, `Giữ cho phép “${c.allow}”`),
            "Gỡ mục `từ: ~` khỏi file ghi đè, giữ trong danh sách cho phép"),
        ));
        conflictBar.appendChild(row);
      }
    }

    function seek(start) {
      const video = getVideo();
      if (video) {
        video.currentTime = Math.max(0, Number(start) || 0);
      }
    }

    // ------------------------------------------------------------ render

    function renderTabs(counts) {
      tabs.replaceChildren(
        ...[
          ["sentences", `Câu (${counts.sentences})`],
          ["glossary", `Glossary (${counts.glossary})`],
          ["ignored", `Đã bỏ qua (${counts.ignored})`],
        ].map(([id, label]) => {
          const b = button(`tab${st.tab === id ? " on" : ""}`, label, () => {
            st.tab = id;
            st.chip = null;
            render();
          });
          return b;
        }),
      );
      chips.replaceChildren();
      chips.hidden = st.tab !== "sentences";
      if (st.tab !== "sentences") return;
      chips.appendChild(button(`chip${st.chip ? "" : " on"}`, "Tất cả", () => ((st.chip = null), render())));
      for (const type of R.SENTENCE_TYPES) {
        const n = counts.byType[type] || 0;
        if (!n) continue;
        chips.appendChild(button(`chip${st.chip === type ? " on" : ""}`, `${R.TYPE_LABELS[type]} ${n}`, () => ((st.chip = type), render())));
      }
    }

    function textWithMarks(text, words) {
      const node = h("div", "vi");
      for (const part of R.highlight(text, words)) node.appendChild(part.mark ? h("mark", null, part.text) : document.createTextNode(part.text));
      return node;
    }

    function addEditor(phrase) {
      const key = `add:${phrase}`;
      const box = h("div");
      const area = h("textarea");
      area.placeholder = `Nghĩa tiếng Việt của “${phrase}” (diễn giải, không ghép chữ)`;
      area.value = st.drafts.get(key) || "";
      area.addEventListener("input", () => st.drafts.set(key, area.value));
      box.appendChild(area);
      const hint = st.hints.get(phrase);
      if (hint && hint.reasons.length) {
        box.appendChild(h("div", "warn", `Gợi ý có vấn đề: ${hint.reasons.map((r) => R.describeIssue({ type: "gloss", reason: r, words: hint.words })).join("; ")}`));
      }
      const est = R.estimateSuggest(st.report && st.report.estimate, 1);
      box.appendChild(
        btnRow(
          button("btn paid", `Gợi ý nghĩa (tốn phí ${R.formatCost(est)})`, () => doSuggest([phrase])),
          button("btn", "Lưu vào glossary", () => doSaveGlossary([{ en: phrase, vi: st.drafts.get(key) || "" }], [], `Thêm “${phrase}” vào glossary`)),
          button("btn", "Huỷ", () => (st.adding.delete(phrase), render())),
        ),
      );
      return box;
    }

    function btnRow(...buttons) {
      const row = h("div", "btns");
      for (const b of buttons) {
        if (st.busy) b.disabled = true;
        row.appendChild(b);
      }
      return row;
    }

    function issueBlock(issue, kind, row) {
      const box = h("div", "issue");
      box.appendChild(h("div", "why", R.describeIssue(issue)));
      const buttons = [];
      if (issue.ignored) {
        buttons.push(button("btn", "Khôi phục", () => doIgnore(issue, false)));
      } else {
        if (issue.type === "english_word") {
          const phrase = (issue.words || [])[0];
          if (phrase) {
            buttons.push(button("btn", "Thêm vào glossary", () => (st.adding.add(phrase), render()), "Giữ tiếng Anh, thêm nghĩa vào khung thuật ngữ"));
            buttons.push(button("btn", "Luôn dịch", () => doSaveGlossary([], [phrase], `Luôn dịch “${phrase}” sang tiếng Việt`), "Ghi `từ: ~` vào file ghi đè — sau đó dịch lại câu"));
            buttons.push(button("btn", "Luôn cho phép", () => doAllow(phrase)));
          }
        }
        if (issue.type === "missing_term") {
          const term = (issue.terms || [])[0];
          if (term) buttons.push(button("btn", "Loại trừ thuật ngữ", () => doExcludeTerm(term), "Không còn là thuật ngữ của glossary — hết báo thiếu ở mọi câu"));
        }
        buttons.push(button("btn", "Bỏ qua", () => doIgnore(issue, true)));
      }
      box.appendChild(btnRow(...buttons));
      if (kind === "sentence" && issue.type === "english_word" && !issue.ignored) {
        const phrase = (issue.words || [])[0];
        if (phrase && st.adding.has(phrase)) box.appendChild(addEditor(phrase));
      }
      return box;
    }

    function sentenceItem({ row, issues }) {
      const item = h("div", "item");
      const r1 = h("div", "row1");
      if (st.tab === "sentences") {
        const cb = h("input");
        cb.type = "checkbox";
        cb.checked = st.selected.has(row.id);
        cb.title = "Chọn để dịch lại";
        cb.addEventListener("change", () => {
          if (cb.checked) st.selected.add(row.id);
          else st.selected.delete(row.id);
          renderBars();
        });
        r1.appendChild(cb);
      }
      r1.appendChild(button("time", R.formatTime(row.start), () => seek(row.start), "Tua tới câu này"));
      for (const type of new Set(issues.map((i) => i.type))) r1.appendChild(h("span", "kind", R.TYPE_LABELS[type] || type));
      item.appendChild(r1);
      item.appendChild(h("div", "en", row.en));
      item.appendChild(textWithMarks(row.vi, R.sentenceMarks({ issues })));
      for (const issue of issues) item.appendChild(issueBlock(issue, "sentence", row));
      if (st.tab === "sentences") {
        const est = R.estimateRetranslate(st.report && st.report.estimate, 1);
        item.appendChild(btnRow(button("btn paid", `Dịch lại câu này (${R.formatCost(est)})`, () => doRetranslate([row.id]))));
      }
      return item;
    }

    function glossaryItem({ row, issues }) {
      const item = h("div", "item");
      const r1 = h("div", "row1");
      r1.append(h("span", "term", row.term), h("span", "src", row.source === "override" ? "ghi đè" : "mô hình tạo"));
      item.appendChild(r1);
      for (const issue of issues) item.appendChild(issueBlock(issue, "glossary", row));
      if (st.tab === "ignored") return item;
      const key = `term:${row.term}`;
      const area = h("textarea");
      area.value = st.drafts.has(key) ? st.drafts.get(key) : row.vi;
      area.addEventListener("input", () => st.drafts.set(key, area.value));
      item.appendChild(area);
      const hint = st.hints.get(row.term);
      if (hint && hint.reasons.length) {
        item.appendChild(h("div", "warn", `Gợi ý vẫn có vấn đề: ${hint.reasons.map((r) => R.describeIssue({ type: "gloss", reason: r, words: hint.words })).join("; ")}`));
      }
      const est = R.estimateSuggest(st.report && st.report.estimate, 1);
      item.appendChild(
        btnRow(
          button("btn paid", `Gợi ý nghĩa (tốn phí ${R.formatCost(est)})`, () => doSuggest([row.term])),
          button("btn", "Lưu nghĩa", () => doSaveGlossary([{ en: row.term, vi: area.value }], [], `Lưu nghĩa mới của “${row.term}”`)),
          button("btn", "Loại trừ", () => doSaveGlossary([], [row.term], `Loại “${row.term}” khỏi glossary`), "Không còn là thuật ngữ — luôn dịch sang tiếng Việt"),
        ),
      );
      return item;
    }

    function renderList() {
      const scroll = list.scrollTop;
      list.replaceChildren();
      if (st.error) {
        const e = st.error;
        let text = `Lỗi: ${errorText(e)}`;
        if (e.kind === "unreachable") text = errorText(e);
        else if (e.kind === "http" && e.status === 404) text = "Server chưa có báo cáo cho video này (server cũ chưa hỗ trợ kiểm tra, hoặc video chưa dịch).";
        list.appendChild(h("div", "msg", text));
        return;
      }
      if (!st.report) {
        list.appendChild(h("div", "msg", st.loading ? "Đang tải…" : ""));
        return;
      }
      const items = R.visibleItems(st.report, st.tab, st.chip);
      if (!items.length) {
        const empty = {
          sentences: "Không có vấn đề nào trong câu phụ đề. 🎉",
          glossary: "Glossary không có vấn đề nào.",
          ignored: "Chưa bỏ qua mục nào.",
        };
        list.appendChild(h("div", "msg", R.countGroups(st.report).open === 0 && st.tab !== "ignored" ? "Không có vấn đề nào chưa bỏ qua. 🎉" : empty[st.tab]));
        return;
      }
      for (const it of items) list.appendChild(it.kind === "sentence" ? sentenceItem(it) : glossaryItem(it));
      list.scrollTop = scroll;
    }

    function renderBars() {
      actionBar.replaceChildren();
      const n = st.selected.size;
      actionBar.hidden = !(st.tab === "sentences" && n > 0 && st.report);
      if (!actionBar.hidden) {
        const est = R.estimateRetranslate(st.report.estimate, n);
        const go = button("btn paid", `Dịch lại ${n} câu (${R.formatCost(est)})`, () => doRetranslate([...st.selected]));
        go.disabled = st.busy;
        actionBar.append(h("span", "grow", `Đã chọn ${n} câu`), button("btn", "Bỏ chọn", () => (st.selected.clear(), render())), go);
      }
      confirmBar.replaceChildren();
      confirmBar.hidden = !st.pending;
      if (st.pending) {
        const p = st.pending;
        confirmBar.appendChild(h("div", "what", p.what));
        if (p.scope) confirmBar.appendChild(h("div", "scope", p.scope));
        confirmBar.appendChild(h("div", "cost", p.cost === null ? "Không tốn phí" : `Chi phí ước tính: ${R.formatCost(p.cost)}`));
        const row = h("div", "btns");
        const accept = button("accept", "Accept", () => {
          st.pending = null;
          render();
          p.run();
        });
        accept.disabled = st.busy;
        row.append(accept, button("btn", "Huỷ", () => ((st.pending = null), render())));
        confirmBar.appendChild(row);
      }
      statusLine.hidden = !st.status;
      if (st.status) {
        statusLine.textContent = st.status.text;
        statusLine.className = `status ${st.status.cls}`;
      }
    }

    function render() {
      const counts = st.report ? R.countGroups(st.report) : { open: 0, ignored: 0, byType: {}, sentences: 0, glossary: 0 };
      trigger.hidden = !st.videoId || st.open;
      badge.textContent = R.badgeText(counts.open);
      badge.hidden = !badge.textContent;
      edge.classList.toggle("clean", !!st.report && counts.open === 0);
      fab.title = st.report ? (counts.open ? `Kiểm tra bản dịch: ${counts.open} mục cần xem` : "Kiểm tra bản dịch: không có vấn đề") : "Kiểm tra bản dịch";
      panel.hidden = !st.open;
      if (!st.open) return;
      total.textContent = st.report ? `${counts.open} mục` : "";
      total.title = "Số câu và thuật ngữ còn vấn đề chưa bỏ qua";
      renderTabs(counts);
      renderConflicts();
      renderList();
      renderBars();
    }

    // ------------------------------------------------------------ phím tắt

    document.addEventListener(
      "keydown",
      (e) => {
        if (e.key === "Escape" && st.open) {
          if (st.pending) st.pending = null;
          else st.open = false;
          render();
          e.stopPropagation();
        }
      },
      true,
    );
    // Gõ trong ô nghĩa không được kích hoạt phím tắt của YouTube (k, j, f…).
    for (const type of ["keydown", "keypress", "keyup"]) {
      panel.addEventListener(type, (e) => {
        if (e.key !== "Escape") e.stopPropagation();
      });
    }

    render();
    return {
      setVideo,
      open,
      close,
      isOpen: () => st.open,
      refresh: load,
      destroy() {
        st.session += 1;
        host.remove();
      },
    };
  }

  root.VietsubPanel = { create };
})(typeof self !== "undefined" ? self : this);
