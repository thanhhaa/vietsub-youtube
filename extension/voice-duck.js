/*
 * Giảm tiếng gốc của video trong lúc giọng tiếng Việt đọc rồi trả lại đúng mức cũ (add-voice-sub D159). Dùng chung cho
 * hai bộ điều khiển Voice sub: đọc từng câu từ server (voice-sub.js) và phát từ file (voice-track.js).
 *
 * YouTube và người dùng cũng đổi `video.volume` bất cứ lúc nào, nên module luôn phân biệt giá trị mình đặt với giá trị
 * YouTube đặt, và chỉ trả lại giá trị của YouTube.
 */
(function (root) {
  "use strict";

  /** Giữa hai câu cách nhau không quá chừng này giây thì tiếng gốc vẫn ở mức giảm. */
  const DUCK_GAP = 1.5;
  /**
   * Mức giảm mình đặt luôn cao hơn chừng này (không nghe được), để phân biệt với giá trị YouTube đặt. Vd. mức 0%: người
   * dùng hạ âm lượng YouTube về 0 thì `video.volume` cũng là 0, và YouTube không bật `muted` (đo trên player thật).
   */
  const DUCK_MARK = 0.0001;
  /** Sai số khi so âm lượng với giá trị mình vừa đặt; nhỏ hơn `DUCK_MARK`. */
  const VOLUME_EPSILON = 0.00001;

  /** @param {() => number} getLevel mức tiếng gốc khi giảm, 0–100 % âm lượng YouTube */
  function createDucker(getLevel) {
    let base = 1; // âm lượng YouTube đặt
    let ducked = null; // giá trị mình đã đặt cho `video.volume`, null khi không giảm

    return {
      /** Giảm (`on`) hoặc trả lại âm lượng của `video`. Đổi phần tử video thì phải trả lại ở phần tử cũ trước. */
      set(video, on) {
        if (!video || (!on && ducked === null)) return;
        if (ducked === null || Math.abs(video.volume - ducked) > VOLUME_EPSILON) base = video.volume; // YouTube vừa đổi
        const level = Math.min(100, Math.max(0, getLevel())) / 100;
        const want = on ? Math.min(base, base * level + DUCK_MARK) : base;
        if (video.volume !== want) video.volume = want;
        ducked = on ? want : null;
      },

      isOn: () => ducked !== null,

      /** Giọng đọc theo âm lượng và nút tắt tiếng của YouTube, không theo mức đã giảm. Gọi sau `set`. */
      applyTo(audio, video) {
        const volume = ducked === null ? video.volume : base;
        if (audio.volume !== volume) audio.volume = volume;
        if (audio.muted !== video.muted) audio.muted = video.muted;
      },
    };
  }

  const api = { DUCK_GAP, createDucker };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.VietsubVoiceDuck = api;
})(typeof self !== "undefined" ? self : globalThis);
