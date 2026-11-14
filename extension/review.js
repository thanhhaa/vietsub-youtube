/*
 * Hàm thuần cho bảng "Kiểm tra bản dịch" (add-translation-review, design D35) — không đụng DOM,
 * không gọi mạng; unit test bằng `node --test`.
 *
 * Báo cáo (`GET /subs/{id}/review`, D31): { counts, open, ignored, sentences[], glossary[], estimate }.
 * Mỗi vấn đề có `key` riêng (D27); `ignored: true` là mục đã bỏ qua.
 */
(function (root) {
  "use strict";

  const TYPE_LABELS = Object.freeze({
    english_word: "Từ tiếng Anh",
    foreign_script: "Chữ ngôn ngữ khác",
    speaker_label: "Mất nhãn người nói",
    missing_term: "Thiếu thuật ngữ",
    length_ratio: "Độ dài bất thường",
    gloss: "Nghĩa glossary",
  });

  /** Thứ tự chip lọc của tab Câu. */
  const SENTENCE_TYPES = Object.freeze(["english_word", "foreign_script", "speaker_label", "missing_term", "length_ratio"]);

  const GLOSS_REASONS = Object.freeze({
    starts_english: "nghĩa mở đầu bằng tiếng Anh",
    english_word: "nghĩa chứa từ tiếng Anh",
    self_term: "nghĩa chứa chính thuật ngữ",
  });

  const quote = (items) => (items || []).map((w) => `“${w}”`).join(", ");

  /** Mô tả một vấn đề bằng tiếng Việt. */
  function describeIssue(issue) {
    switch (issue.type) {
      case "english_word":
        return `Giữ tiếng Anh ngoài glossary: ${quote(issue.words)}`;
      case "foreign_script":
        return `Có chữ không phải tiếng Việt: ${quote(issue.words)}`;
      case "speaker_label":
        return `Mất nhãn người nói ${issue.label || ""}`.trim();
      case "missing_term":
        return `Thiếu thuật ngữ ${quote(issue.terms)}`;
      case "length_ratio":
        return `Bản dịch ngắn bất thường (VI/EN ${Number(issue.ratio || 0).toFixed(2)}) — có thể thiếu ý`;
      case "gloss": {
        const why = GLOSS_REASONS[issue.reason] || "nghĩa vi phạm quy ước";
        return issue.words && issue.words.length ? `${why}: ${quote(issue.words)}` : why;
      }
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

  /** Các từ cần tô sáng của một câu: cụm tiếng Anh, chữ lạ, thuật ngữ bị thiếu (không có trong VI thì thôi). */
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

  /** Payload ghi glossary: `entries` = [{en, vi}] (thêm/sửa nghĩa), `exclude` = [từ]. */
  function glossaryPayload(entries, exclude) {
    const terms = (entries || [])
      .map((e) => ({ en: String(e.en || "").trim(), vi: String(e.vi || "").replace(/\s+/g, " ").trim() }))
      .filter((e) => e.en);
    return { terms, exclude: [...new Set((exclude || []).map((w) => String(w).trim()).filter(Boolean))] };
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

  function estimateSuggest(estimate, n) {
    return estimate ? estimate.suggest_base_usd + estimate.suggest_per_phrase_usd * n : 0;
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
   * Số đếm cho tiêu đề, badge, tab và chip — tất cả theo MỤC (câu hoặc thuật ngữ, design D27):
   * `sentences`/`glossary` = số mục còn vấn đề chưa bỏ qua, `open` = tổng hai số đó; `ignored` = số
   * mục có vấn đề đã bỏ qua; `byType[type]` = số mục có ít nhất một vấn đề loại đó chưa bỏ qua.
   */
  function countGroups(report) {
    const sentences = (report && report.sentences) || [];
    const glossary = (report && report.glossary) || [];
    const byType = {};
    let ignored = 0;
    for (const row of [...sentences, ...glossary]) {
      for (const type of new Set(openIssues(row).map((i) => i.type))) byType[type] = (byType[type] || 0) + 1;
      if (ignoredIssues(row).length) ignored += 1;
    }
    const nSentences = sentences.filter((r) => openIssues(r).length).length;
    const nGlossary = glossary.filter((r) => openIssues(r).length).length;
    return { open: nSentences + nGlossary, ignored, byType, sentences: nSentences, glossary: nGlossary };
  }

  /**
   * Mục hiển thị theo tab: "sentences" | "glossary" → mục có vấn đề chưa bỏ qua (lọc theo `chip`
   * = loại vấn đề, chỉ tab câu); "ignored" → mọi mục có vấn đề đã bỏ qua, kèm `kind`.
   * Mỗi mục trả `{kind, row, issues}` với `issues` đã lọc.
   */
  function visibleItems(report, tab, chip) {
    const sentences = (report && report.sentences) || [];
    const glossary = (report && report.glossary) || [];
    if (tab === "ignored") {
      return [
        ...sentences.map((row) => ({ kind: "sentence", row, issues: ignoredIssues(row) })),
        ...glossary.map((row) => ({ kind: "glossary", row, issues: ignoredIssues(row) })),
      ].filter((x) => x.issues.length);
    }
    if (tab === "glossary") {
      return glossary.map((row) => ({ kind: "glossary", row, issues: openIssues(row) })).filter((x) => x.issues.length);
    }
    return sentences
      .map((row) => ({ kind: "sentence", row, issues: openIssues(row).filter((i) => !chip || i.type === chip) }))
      .filter((x) => x.issues.length);
  }

  /** Nhãn trên badge của trigger: "" khi không có vấn đề, "99+" khi quá nhiều. */
  /**
   * Số câu có vấn đề `missing_term` CHƯA bỏ qua với thuật ngữ `term` (không phân biệt hoa thường) —
   * phạm vi của thao tác "Loại trừ thuật ngữ" (D37).
   */
  function termIssueCount(report, term) {
    const want = String(term || "").trim().toLowerCase();
    if (!want) return 0;
    const sentences = (report && report.sentences) || [];
    return sentences.filter((row) =>
      openIssues(row).some((i) => i.type === "missing_term" && (i.terms || []).some((t) => String(t).trim().toLowerCase() === want)),
    ).length;
  }

  // ---------------------------------------------------------------- xung đột cho phép/luôn dịch (D44)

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

  /**
   * "Luôn cho phép" `word` (D44): mục `từ: ~` trùng trong `report.excluded` → dòng nêu xung đột và
   * `resolve: true` (Accept gỡ luôn mục đó khỏi file ghi đè). Không trùng → `{lines: [], resolve: false}`.
   */
  function allowConflict(word, report) {
    const hits = conflictFor(word, report && report.excluded);
    if (!hits.length) return { lines: [], resolve: false };
    const lines = hits.map((x) =>
      R_sameText(x, word)
        ? `“${word}” đang được đánh dấu luôn dịch (\`${x}: ~\`). Accept sẽ gỡ mục đó khỏi file ghi đè (áp dụng cho mọi video).`
        : `“${word}” xung đột với “${x}” đang được đánh dấu luôn dịch (\`${x}: ~\`). Accept sẽ gỡ mục đó khỏi file ghi đè (áp dụng cho mọi video).`,
    );
    return { lines, resolve: true };
  }

  /**
   * "Luôn dịch" / "Loại trừ" / "Loại trừ thuật ngữ" các từ `words` (D44): từ trùng trong
   * `report.allowlist` (file người dùng) → dòng nêu xung đột và vào `unallow`; trùng
   * `report.builtin_allow` (có sẵn, không gỡ được) → dòng nêu từ vẫn không bị báo.
   */
  function excludeConflicts(words, report) {
    const lines = [];
    const unallow = [];
    for (const word of words || []) {
      for (const x of conflictFor(word, report && report.allowlist)) {
        if (!unallow.includes(x)) unallow.push(x);
        lines.push(
          R_sameText(x, word)
            ? `“${word}” đang được cho phép (english_allowlist.yaml). Accept sẽ gỡ nó khỏi danh sách cho phép.`
            : `“${word}” xung đột với “${x}” đang được cho phép (english_allowlist.yaml). Accept sẽ gỡ “${x}” khỏi danh sách cho phép.`,
        );
      }
      const builtin = conflictFor(word, report && report.builtin_allow);
      if (builtin.length) {
        lines.push(`“${builtin[0]}” thuộc danh sách có sẵn — vẫn không bị báo trong câu VI dù đã luôn dịch.`);
      }
    }
    return { lines, unallow };
  }

  const R_sameText = (a, b) => String(a).replace(/\s+/g, " ").trim().toLowerCase() === String(b).replace(/\s+/g, " ").trim().toLowerCase();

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
    glossaryPayload,
    formatCost,
    formatActualCost,
    estimateRetranslate,
    estimateSuggest,
    formatTime,
    countGroups,
    visibleItems,
    termIssueCount,
    badgeText,
    wordForms,
    sameWord,
    conflictFor,
    allowConflict,
    excludeConflicts,
  };

  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubReview = api;
})(typeof self !== "undefined" ? self : this);
