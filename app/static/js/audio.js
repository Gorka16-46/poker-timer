/* ==========================================================================
   audio.js — звуки через Web Audio API (без внешних файлов).
   Браузеры не дают играть звук до первого пользовательского жеста,
   поэтому initAudio() вызывается по клику/касанию.
   ========================================================================== */
(function (global) {
  "use strict";

  let ctx = null;
  let enabled = true;

  function initAudio() {
    if (ctx) return ctx;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
    return ctx;
  }

  function ensureRunning() {
    if (!ctx) initAudio();
    if (ctx && ctx.state === "suspended") ctx.resume();
    return ctx;
  }

  /**
   * Короткий тон. «Последние 10 секунд» — высокий бип; конец уровня — фанфара.
   */
  function tone(freq, duration, type = "sine", gainValue = 0.2, delay = 0) {
    const c = ensureRunning();
    if (!c || !enabled) return;
    const osc = c.createOscillator();
    const gain = c.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, c.currentTime + delay);
    gain.gain.setValueAtTime(0, c.currentTime + delay);
    gain.gain.linearRampToValueAtTime(gainValue, c.currentTime + delay + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + delay + duration);
    osc.connect(gain).connect(c.destination);
    osc.start(c.currentTime + delay);
    osc.stop(c.currentTime + delay + duration + 0.02);
  }

  // Короткий бип-предупреждение (за 10 секунд)
  function warningBeep() {
    tone(880, 0.12, "square", 0.14);
  }

  // Долгий сигнал при завершении уровня (тройной восходящий аккорд)
  function levelEndSound() {
    tone(660, 0.25, "triangle", 0.22, 0.0);
    tone(880, 0.25, "triangle", 0.22, 0.22);
    tone(1320, 0.45, "triangle", 0.20, 0.44);
  }

  // Звук смены уровня при ручном переключении
  function levelChangeSound() {
    tone(520, 0.12, "sine", 0.18, 0.0);
    tone(780, 0.18, "sine", 0.18, 0.12);
  }

  function setEnabled(v) { enabled = !!v; }
  function isEnabled() { return enabled; }

  // Разблокировка аудио по первому жесту пользователя
  function unlockOnFirstGesture() {
    const handler = () => {
      ensureRunning();
      document.removeEventListener("pointerdown", handler);
      document.removeEventListener("keydown", handler);
    };
    document.addEventListener("pointerdown", handler, { once: true });
    document.addEventListener("keydown", handler, { once: true });
  }

  global.PokerAudio = {
    initAudio,
    warningBeep,
    levelEndSound,
    levelChangeSound,
    setEnabled,
    isEnabled,
    unlockOnFirstGesture,
  };
})(window);
