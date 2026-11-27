/*
 * Hàm thuần cho bảng "Kiểm tra bản dịch" (add-translation-review, design D35) — không đụng DOM,
 * không gọi mạng; unit test bằng `node --test`.
 *
 * Báo cáo (`GET /subs/{id}/review`, D31): { counts, open, ignored, sentences[], estimate, allowlist, builtin_allow }.
 * Mỗi vấn đề có `key` riêng (D27); `ignored: true` là mục đã bỏ qua. Glossary do server tạo đã bỏ
 * (remove-glossary-add-word-lookup): không còn nhóm glossary, vấn đề `missing_term`/`gloss` hay thao tác ghi glossary.
 */
(function (root) {
  "use strict";

  const TYPE_LABELS = Object.freeze({
    english_word: "Từ tiếng Anh",
    foreign_script: "Chữ ngôn ngữ khác",
    speaker_label: "Mất nhãn người nói",
    length_ratio: "Độ dài bất thường",
  });

  /** Thứ tự chip lọc của tab Câu. */
  const SENTENCE_TYPES = Object.freeze(["english_word", "foreign_script", "speaker_label", "length_ratio"]);

  const quote = (items) => (items || []).map((w) => `“${w}”`).join(", ");

  /** Mô tả một vấn đề bằng tiếng Việt. */
  function describeIssue(issue) {
    switch (issue.type) {
      case "english_word":
        return `Còn từ tiếng Anh: ${quote(issue.words)}`;
      case "foreign_script":
        return `Có chữ không phải tiếng Việt: ${quote(issue.words)}`;
      case "speaker_label":
        return `Mất nhãn người nói ${issue.label || ""}`.trim();
      case "length_ratio":
        return `Bản dịch ngắn bất thường (VI/EN ${Number(issue.ratio || 0).toFixed(2)}) — có thể thiếu ý`;
      default:
        return String(issue.type);
    }
  }

  function escapeRegExp(text) {
    return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  /**
   * Tách `text` thành đoạn thường / đoạn tô sáng theo `words` (mọi lần xuất hiện, không phân biệt
   * hoa thường, theo ranh giới từ Unicode). Trả `[{text, mark}]`, nối lại đúng bằng `text`.
   */
  function highlight(text, words) {
    const src = String(text || "");
    const list = [...new Set((words || []).filter((w) => typeof w === "string" && w.trim()))]
      .sort((a, b) => b.length - a.length)
      .map((w) => escapeRegExp(w.trim()).replace(/\s+/g, "\\s+"));
    if (!src || !list.length) return src ? [{ text: src, mark: false }] : [];
    const re = new RegExp(`(?<![\\p{L}\\p{N}_])(?:${list.join("|")})(?![\\p{L}\\p{N}_])`, "giu");
    const out = [];
    let last = 0;
    for (const m of src.matchAll(re)) {
      if (m.index > last) out.push({ text: src.slice(last, m.index), mark: false });
      out.push({ text: m[0], mark: true });
      last = m.index + m[0].length;
    }
    if (last < src.length) out.push({ text: src.slice(last), mark: false });
    return out;
  }

  /** Các từ cần tô sáng của một câu: cụm tiếng Anh, chữ lạ. */
  function sentenceMarks(row) {
    const words = [];
    for (const issue of row.issues || []) {
      if (issue.type === "english_word" || issue.type === "foreign_script") words.push(...(issue.words || []));
    }
    return words;
  }

  /** Payload dịch lại: id số nguyên, không trùng, tăng dần. */
  function retranslatePayload(selected) {
    const ids = [...new Set([...(selected || [])].map(Number).filter(Number.isInteger))];
    return { ids: ids.sort((a, b) => a - b) };
  }

  /** "~$0.012" (3 chữ số thập phân), "<$0.001" khi rất nhỏ, "$0" khi không tốn phí. */
  function formatCost(usd) {
    const n = Number(usd);
    if (!Number.isFinite(n) || n <= 0) return "$0";
    if (n < 0.001) return "<$0.001";
    return `~$${n.toFixed(3)}`;
  }

  /** Chi phí thực (sau job): "$0.0042". */
  function formatActualCost(usd) {
    const n = Number(usd);
    return Number.isFinite(n) && n > 0 ? `$${n.toFixed(4)}` : "$0";
  }

  function estimateRetranslate(estimate, n) {
    return estimate ? estimate.retranslate_per_sentence_usd * n : 0;
  }

  /** 754.2 → "12:34"; 3723 → "1:02:03". */
  function formatTime(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    const pad = (x) => String(x).padStart(2, "0");
    return h ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
  }

  const openIssues = (row) => (row.issues || []).filter((i) => !i.ignored);
  const ignoredIssues = (row) => (row.issues || []).filter((i) => i.ignored);

  /**
   * Số đếm cho tiêu đề, badge, tab và chip — tất cả theo CÂU (design D27): `sentences` = `open` = số câu còn
   * vấn đề chưa bỏ qua; `ignored` = số câu có vấn đề đã bỏ qua; `byType[type]` = số câu có ít nhất một vấn đề
   * loại đó chưa bỏ qua.
   */
  function countGroups(report) {
    const sentences = (report && report.sentences) || [];
    const byType = {};
    let ignored = 0;
    for (const row of sentences) {
      for (const type of new Set(openIssues(row).map((i) => i.type))) byType[type] = (byType[type] || 0) + 1;
      if (ignoredIssues(row).length) ignored += 1;
    }
    const open = sentences.filter((r) => openIssues(r).length).length;
    return { open, ignored, byType, sentences: open };
  }

  /**
   * Câu hiển thị theo tab: "sentences" → câu có vấn đề chưa bỏ qua (lọc theo `chip` = loại vấn đề);
   * "ignored" → câu có vấn đề đã bỏ qua. Mỗi mục trả `{kind: "sentence", row, issues}` với `issues` đã lọc.
   */
  function visibleItems(report, tab, chip) {
    const sentences = (report && report.sentences) || [];
    if (tab === "ignored") {
      return sentences.map((row) => ({ kind: "sentence", row, issues: ignoredIssues(row) })).filter((x) => x.issues.length);
    }
    return sentences
      .map((row) => ({ kind: "sentence", row, issues: openIssues(row).filter((i) => !chip || i.type === chip) }))
      .filter((x) => x.issues.length);
  }

  /**
   * Nút "Chọn tất cả" (D129): id các câu đang hiện ở tab "sentences" theo `chip`, và `remaining` = số câu đang hiện
   * chưa chọn. Tab khác → không có gì để chọn (chỉ tab "sentences" có ô chọn).
   */
  function selectAllInfo(report, tab, chip, selected) {
    if (tab !== "sentences") return { ids: [], remaining: 0 };
    const ids = visibleItems(report, tab, chip).map((x) => x.row.id);
    const sel = selected instanceof Set ? selected : new Set(selected || []);
    return { ids, remaining: ids.filter((id) => !sel.has(id)).length };
  }

  // ---------------------------------------------------------------- so khớp dạng từ (D44)

  /**
   * Bản JS của `validate._forms` (server): dạng gốc có thể của một từ/cụm — chữ thường, khoảng
   * trắng gộp, bỏ sở hữu `'s`, bỏ `es` (dài > 3) và `s` (dài > 2). Hai phía dùng chung bảng ca
   * `server/tests/fixtures/word_forms_cases.json`.
   */
  function wordForms(word) {
    let w = String(word == null ? "" : word).replace(/\s+/g, " ").trim().toLowerCase().replace(/’/g, "'");
    if (w.endsWith("'s")) w = w.slice(0, -2);
    const forms = new Set([w]);
    const len = [...w].length;
    if (w.endsWith("es") && len > 3) forms.add(w.slice(0, -2));
    if (w.endsWith("s") && len > 2) forms.add(w.slice(0, -1));
    return forms;
  }

  /** Hai từ là cùng một từ theo quy tắc số nhiều/sở hữu của D21 quy tắc 7. */
  function sameWord(a, b) {
    const fa = wordForms(a);
    for (const f of wordForms(b)) if (fa.has(f)) return true;
    return false;
  }

  /** Các từ trong `list` trùng `word` theo `sameWord` (giữ thứ tự, không trùng lặp). */
  function conflictFor(word, list) {
    if (!String(word || "").trim()) return [];
    return [...new Set((list || []).filter((x) => typeof x === "string" && x.trim() && sameWord(word, x)))];
  }

  /** Nhãn trên badge của trigger: "" khi không có vấn đề, "99+" khi quá nhiều. */
  function badgeText(open) {
    const n = Number(open) || 0;
    if (n <= 0) return "";
    return n > 99 ? "99+" : String(n);
  }

  const api = {
    TYPE_LABELS,
    SENTENCE_TYPES,
    describeIssue,
    highlight,
    sentenceMarks,
    retranslatePayload,
    formatCost,
    formatActualCost,
    estimateRetranslate,
    formatTime,
    countGroups,
    visibleItems,
    selectAllInfo,
    badgeText,
    wordForms,
    sameWord,
    conflictFor,
  };

  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubReview = api;
})(typeof self !== "undefined" ? self : this);
