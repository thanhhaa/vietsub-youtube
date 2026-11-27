/*
 * Phát âm bằng `speechSynthesis` của trình duyệt (remove-glossary-add-word-lookup D122, task 7.3b).
 * Không gọi mạng, không cần key hay server. Giọng: đúng `lang` (vd. `en-GB`) → giọng khác cùng ngôn ngữ (`en-*`)
 * → không có thì báo lỗi, không `speak`. `getVoices()` có thể rỗng lúc đầu nên chờ `voiceschanged` tối đa 1 giây.
 *
 * `createSpeaker({synth, Utterance})` nhận `speechSynthesis` và `SpeechSynthesisUtterance` qua tham số để test.
 */
(function (root) {
  "use strict";

  const RATE = 0.9;
  const WAIT_VOICES_MS = 1000;

  /**
   * Giọng tốt nhất cho `lang` ("en-GB"): khớp đúng → cùng ngôn ngữ → null. Chỉ dùng giọng chạy trên máy
   * (`localService`): giọng online như "Google UK English" gửi chữ lên máy chủ, trái spec "Phát âm" (không gọi mạng).
   */
  function pickVoice(voices, lang) {
    const list = (Array.isArray(voices) ? voices : []).filter((v) => v && v.localService !== false);
    const want = String(lang || "").toLowerCase();
    const base = want.split("-")[0];
    const norm = (v) => String((v && v.lang) || "").replace("_", "-").toLowerCase();
    return list.find((v) => norm(v) === want) ||
      list.find((v) => norm(v).split("-")[0] === base) || null;
  }

  function createSpeaker(deps) {
    const synth = deps && deps.synth;
    const Utterance = deps && deps.Utterance;
    const waitMs = (deps && deps.waitMs) ?? WAIT_VOICES_MS;

    function voices() {
      const now = synth.getVoices() || [];
      if (now.length || typeof synth.addEventListener !== "function") return Promise.resolve(now);
      return new Promise((resolve) => {
        let done = false;
        const finish = () => {
          if (done) return;
          done = true;
          synth.removeEventListener && synth.removeEventListener("voiceschanged", finish);
          resolve(synth.getVoices() || []);
        };
        synth.addEventListener("voiceschanged", finish);
        setTimeout(finish, waitMs);
      });
    }

    /** @returns {Promise<{ok: true} | {ok: false, message: string}>} */
    async function speak(text, lang) {
      const t = String(text || "").trim();
      if (!t) return { ok: false, message: "Không có chữ để đọc." };
      if (!synth || !Utterance) return { ok: false, message: "Trình duyệt không hỗ trợ đọc giọng nói." };
      const voice = pickVoice(await voices(), lang);
      if (!voice) return { ok: false, message: "Máy chưa có giọng đọc tiếng Anh (cài thêm giọng trong cài đặt hệ thống)." };
      if (synth.speaking || synth.pending) synth.cancel();
      const u = new Utterance(t);
      u.lang = voice.lang || lang;
      u.voice = voice;
      u.rate = RATE;
      synth.speak(u);
      return { ok: true };
    }

    return { speak };
  }

  const api = { createSpeaker, pickVoice, RATE };
  root.VietsubSpeak = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof self !== "undefined" ? self : globalThis);
