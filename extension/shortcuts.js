/*
 * Phím tắt tua theo câu trên trang xem video (add-sentence-shortcuts D130, D136): A câu trước, S nghe lại câu hiện
 * tại, D câu sau. Module không giữ trạng thái phụ đề: content.js truyền vào cách lấy video, cue và điều kiện bắt
 * phím; câu đích tính bằng hàm thuần của cues.js (D133). Sau khi tua video luôn phát.
 *
 *   const sc = self.VietsubShortcuts.create({ getVideo, getCues, isActive, isBlocked });
 *   window.addEventListener("keydown", sc.onKeyDown, true);
 */
(function (root) {
  "use strict";

  /** Theo vị trí phím (`e.code`), không theo `e.key`: Caps Lock và bộ gõ không đổi được `code` (D136). */
  const KEYS = Object.freeze({ KeyA: "A", KeyS: "S", KeyD: "D" });
  const TYPING_TAGS = new Set(["INPUT", "TEXTAREA", "SELECT"]);

  /**
   * Sự kiện phát ra khi đang gõ chữ: trong `e.composedPath()` có `input`/`textarea`/`select`, phần tử
   * `isContentEditable`, hoặc một trong `containers` (bảng Kiểm tra, hộp tra từ). Phần tử `null` bị bỏ qua.
   */
  function isTypingTarget(e, containers = []) {
    const path = e && typeof e.composedPath === "function" ? e.composedPath() : [e && e.target];
    const extra = containers.filter(Boolean);
    for (const n of path) {
      if (!n || n.nodeType !== 1) continue;
      if (TYPING_TAGS.has(String(n.tagName).toUpperCase()) || n.isContentEditable) return true;
      if (extra.includes(n)) return true;
    }
    return false;
  }

  /**
   * @param {object} deps
   * @param {() => HTMLVideoElement | null} deps.getVideo
   * @param {() => object[]} deps.getCues   cue đang hiển thị (`state.cues`), sắp theo thời gian
   * @param {() => boolean} deps.isActive   Vietsub đang bật và không chiếu quảng cáo
   * @param {(e: KeyboardEvent) => boolean} deps.isBlocked  hộp tra từ mở / đang gõ chữ
   * @param {() => number|null} [deps.getSpeakingStart]  đầu câu Voice sub đang đọc, `null` khi không đọc (add-voice-sub)
   * @param {object} [deps.cues]  API của cues.js (mặc định `self.VietsubCues`)
   * @returns {{onKeyDown: (e: KeyboardEvent) => boolean}} `onKeyDown` trả `true` khi đã chặn sự kiện
   */
  function create({ getVideo, getCues, isActive, isBlocked, getSpeakingStart, cues }) {
    const C = cues || root.VietsubCues;
    let lastCues = null;
    let lastStarts = [];

    /** Nhóm câu tính lại khi mảng cue đổi (so tham chiếu), không tính mỗi lần nhấn (D133). */
    function startsFor(list) {
      if (list !== lastCues) {
        lastCues = list;
        lastStarts = C.sentenceStarts(list);
      }
      return lastStarts;
    }

    function swallow(e) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }

    function onKeyDown(e) {
      const key = KEYS[e.code];
      if (!key || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return false;
      if (e.isComposing || e.keyCode === 229) return false; // bộ gõ đang ghép chữ (Telex dùng "s" làm dấu sắc)
      if (isBlocked(e) || !isActive()) return false;
      if (e.repeat) {
        swallow(e); // giữ phím: không tua hàng chục lần mỗi giây
        return true;
      }
      const video = getVideo();
      if (!video) return false;
      const list = getCues();
      // giọng đọc có thể trễ hơn video: S nghe lại câu đang nghe, không phải câu video vừa sang
      const speaking = key === "S" && getSpeakingStart ? getSpeakingStart() : null;
      const target = speaking !== null ? speaking : C.sentenceTarget(list, startsFor(list), video.currentTime, key);
      if (target === null) return false;
      video.currentTime = target;
      const played = video.play();
      if (played && typeof played.catch === "function") played.catch(() => {});
      swallow(e);
      return true;
    }

    return { onKeyDown };
  }

  const api = { create, isTypingTarget, KEYS };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubShortcuts = api;
})(typeof self !== "undefined" ? self : this);
