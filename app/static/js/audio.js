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

  /**
   * Шумовой щелчок через low-pass — «деревянный» удар метронома.
   *
   * Зачем не синусоида: чистый тон звучит как электронный писк. Настоящий
   * метроном даёт короткий шумовой импульс корпуса — спектр широкий, но
   * срезанный сверху, поэтому звук глухой и мягкий.
   *
   * @param cutoffHz  частота среза фильтра (меньше — глуше)
   * @param duration  длина щелчка, сек (0.03–0.1)
   * @param gainValue громкость
   * @param delay     задержка, сек
   */
  function click(cutoffHz, duration, gainValue, delay = 0) {
    const c = ensureRunning();
    if (!c || !enabled) return;
    const t0 = c.currentTime + delay;

    // Буфер белого шума ~ длине щелчка
    const frames = Math.max(1, Math.floor(c.sampleRate * duration));
    const buffer = c.createBuffer(1, frames, c.sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < frames; i++) {
      // Огибающая: резкая атака, плавный спад — так щелчок не «звенит»
      const env = 1 - i / frames;
      data[i] = (Math.random() * 2 - 1) * env * env;
    }

    const src = c.createBufferSource();
    src.buffer = buffer;

    const filter = c.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(cutoffHz, t0);
    filter.Q.setValueAtTime(0.7, t0);

    const gain = c.createGain();
    gain.gain.setValueAtTime(gainValue, t0);

    src.connect(filter).connect(gain).connect(c.destination);
    src.start(t0);
    src.stop(t0 + duration + 0.02);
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

  // ---------- Звуки последних секунд (варианты на выбор) ----------
  // Все варианты играются РАЗ В СЕКУНДУ, когда на таймере остаётся 5…1 сек,
  // и завершаются сигналом «время вышло». Набор нарастает по высоте — это
  // и есть «в такт отсчёту».

  /**
   * Вариант A — «Метроном» (по умолчанию).
   *
   * Звук НАСТОЯЩЕГО механического метронома: однообразный щелчок, без
   * повышения к концу — как у Маэля, где за каждым тактом одинаковый
   * «тик-ток». Высота и громкость не меняются от секунды к секунде.
   *
   * «Глухой» характер даёт не синусоида, а короткий шумовой щелчок
   * (корпус метронома) плюс низкий деревянный призвук. Высокие частоты
   * срезаны фильтром: нет резкого «цифрового» писка.
   */
  const VARIANT_METRONOME = {
    tick() {
      // Корпус: короткий щелчок из шумового буфера через low-pass.
      // 4.8 кГц — вдвое выше прежних 2.4 кГц: щелчок стал светлее и
      // звонче, но low-pass всё равно оставляет звук «деревянным»,
      // а не цифровым писком.
      click(4800, 0.035, 0.16, 0);
      // Деревянный призвук: низкий тон с очень быстрым затуханием —
      // тоже поднят вдвое (180 → 360 Гц), чтобы тембр остался цельным
      tone(360, 0.045, "sine", 0.10, 0);
    },
    end() {
      // «Время вышло» — не громкий писк, а такой же глухой, но чуть
      // более плотный удар: метроном остановился.
      click(3200, 0.08, 0.20, 0);
      tone(280, 0.16, "sine", 0.16, 0);
    },
  };

  /**
   * Вариант B — «Гонг».
   * Низкий мягкий удар с затуханием. Солидно и не режет слух,
   * хорошо слышно в шумном зале.
   */
  const VARIANT_GONG = {
    tick(i) {
      const step = 5 - i;
      tone(330 + step * 25, 0.55, "sine", 0.20);
      // Призвук-обертон, как у настоящего гонга
      tone(660 + step * 50, 0.30, "sine", 0.06);
    },
    end() {
      tone(220, 1.2, "sine", 0.24);
      tone(440, 1.0, "sine", 0.10);
    },
  };

  /**
   * Вариант C — «Сирена» (мягкий «пи-пи»).
   * Двойной короткий бип каждую секунду. Самый заметный из трёх,
   * но может напрягать на длинной дистанции.
   */
  const VARIANT_SIREN = {
    tick(i) {
      const step = 5 - i;
      const base = 1000 + step * 55;
      tone(base, 0.06, "square", 0.12);
      tone(base, 0.06, "square", 0.12, 0.10);
    },
    end() {
      tone(1600, 0.18, "square", 0.20);
      tone(1600, 0.18, "square", 0.20, 0.22);
    },
  };

  /**
   * Вариант D — «Колокольчик».
   * Чистый высокий тон с обертоном. Самый деликатный: почти не
   * отвлекает разговоры за столом.
   */
  const VARIANT_BELL = {
    tick(i) {
      const step = 5 - i;
      const f = 1046 + step * 60; // C6 → A6
      tone(f, 0.25, "triangle", 0.16);
      tone(f * 2, 0.10, "sine", 0.05);
    },
    end() {
      tone(1568, 0.9, "triangle", 0.22);
      tone(3136, 0.5, "sine", 0.06);
    },
  };

  const COUNTDOWN_VARIANTS = {
    metronome: VARIANT_METRONOME,
    gong: VARIANT_GONG,
    siren: VARIANT_SIREN,
    bell: VARIANT_BELL,
  };

  // Текущий вариант последних секунд (переключается в audio.html)
  let variantKey = "metronome";

  /** Проиграть тик обратного отсчёта: secondsLeft 5..1. */
  function countdownTick(secondsLeft) {
    const v = COUNTDOWN_VARIANTS[variantKey] || VARIANT_METRONOME;
    v.tick(secondsLeft);
  }

  /** Проиграть сигнал «время вышло». */
  function countdownEnd() {
    const v = COUNTDOWN_VARIANTS[variantKey] || VARIANT_METRONOME;
    v.end();
  }

  function setCountdownVariant(key) {
    if (COUNTDOWN_VARIANTS[key]) variantKey = key;
    return variantKey;
  }

  function getCountdownVariant() {
    return variantKey;
  }

  // ---------- Смена уровня (варианты на выбор) ----------

  /**
   * Смена уровня — вариант «Фанфара» (по умолчанию).
   * Три восходящих аккорда: торжественно, «новый уровень».
   */
  const LEVEL_FANFARE = () => {
    tone(660, 0.22, "triangle", 0.22, 0.0);
    tone(880, 0.22, "triangle", 0.22, 0.20);
    tone(1320, 0.50, "triangle", 0.20, 0.40);
  };

  /**
   * Смена уровня — вариант «Мажорный аккорд».
   * До-мажор одним ударом (C-E-G), короткое затухание.
   */
  const LEVEL_CHORD = () => {
    tone(523, 0.55, "sine", 0.18, 0.0);
    tone(659, 0.55, "sine", 0.16, 0.0);
    tone(784, 0.55, "sine", 0.14, 0.0);
  };

  /**
   * Смена уровня — вариант «Свисток».
   * Короткий скользящий вверх тон — как свисток дилера.
   */
  const LEVEL_WHISTLE = () => {
    const c = ensureRunning();
    if (!c || !enabled) return;
    const osc = c.createOscillator();
    const gain = c.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(600, c.currentTime);
    osc.frequency.exponentialRampToValueAtTime(1800, c.currentTime + 0.25);
    gain.gain.setValueAtTime(0.0, c.currentTime);
    gain.gain.linearRampToValueAtTime(0.18, c.currentTime + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + 0.35);
    osc.connect(gain).connect(c.destination);
    osc.start(c.currentTime);
    osc.stop(c.currentTime + 0.4);
  };

  /**
   * Смена уровня — вариант «Три удара».
   * Три равномерных низких удара — сдержанно и чётко.
   */
  const LEVEL_KNOCKS = () => {
    tone(400, 0.10, "square", 0.20, 0.00);
    tone(400, 0.10, "square", 0.20, 0.18);
    tone(400, 0.10, "square", 0.20, 0.36);
  };

  const LEVEL_VARIANTS = {
    fanfare: LEVEL_FANFARE,
    chord: LEVEL_CHORD,
    whistle: LEVEL_WHISTLE,
    knocks: LEVEL_KNOCKS,
  };

  let levelVariantKey = "fanfare";

  function setLevelVariant(key) {
    if (LEVEL_VARIANTS[key]) levelVariantKey = key;
    return levelVariantKey;
  }

  function getLevelVariant() {
    return levelVariantKey;
  }

  function levelChangeVariantSound() {
    const fn = LEVEL_VARIANTS[levelVariantKey] || LEVEL_FANFARE;
    fn();
  }

  // Звук смены уровня при ручном переключении (старый короткий сигнал)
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
    // Новое: обратный отсчёт и смена уровня с вариантами на выбор
    countdownTick,
    countdownEnd,
    levelChangeVariantSound,
    setCountdownVariant,
    getCountdownVariant,
    setLevelVariant,
    getLevelVariant,
    setEnabled,
    isEnabled,
    unlockOnFirstGesture,
    // Для страницы прослушивания: raw-примитивы
    _tone: tone,
    _click: click,
  };
})(window);
