/* ==========================================================================
   display.js — табло. Только рисует состояние, полученное с сервера.
   Для плавности между серверными тиками локально интерполируем остаток,
   но всегда доверяем серверному значению (server_time → смещение часов).
   ========================================================================== */
(function () {
  "use strict";

  const { formatClock, formatNumber } = window.PokerUtil;
  const Audio = window.PokerAudio;

  // Выбранные на странице /audio варианты звуков.
  // Ключ тот же, что в audio-preview.js; если ничего не выбрано —
  // метроном для отсчёта и фанфара для смены уровня.
  (function applySavedAudioChoice() {
    try {
      const raw = localStorage.getItem("poker.audio.variants");
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (saved.countdown) Audio.setCountdownVariant(saved.countdown);
      if (saved.level) Audio.setLevelVariant(saved.level);
    } catch (e) { /* приватный режим / битый JSON — работаем на умолчаниях */ }
  })();

  let latest = null;          // последнее состояние с сервера
  let clockOffset = 0;        // server_time - local_time (сек)
  let lastLevelIndex = -1;
  let lastWarningState = false;
  // Секунда, на которую уже сыграли тик (0 — вне зоны последних секунд)
  let lastCountdownSecond = 0;
  let soundEnabled = false;

  const el = {
    name: document.getElementById("tournamentName"),
    levelBadge: document.getElementById("levelBadge"),
    timer: document.getElementById("timer"),
    statusPill: document.getElementById("statusPill"),
    nextBreak: document.getElementById("nextBreak"),
        blindValue: document.getElementById("blindValue"),
    anteValue: document.getElementById("anteValue"),
    anteRow: document.getElementById("anteRow"),
    soundPicker: document.getElementById("soundPicker"),
    countdownSound: document.getElementById("countdownSound"),
    levelSound: document.getElementById("levelSound"),
    previewCountdown: document.getElementById("previewCountdown"),
    previewLevel: document.getElementById("previewLevel"),
    btnSoundPicker: document.getElementById("btnSoundPicker"),
    statPlayers: document.getElementById("statPlayers"),
    statAverage: document.getElementById("statAverage"),
    statRebuys: document.getElementById("statRebuys"),
    statChipsInGame: document.getElementById("statChipsInGame"),
        nextLevel: document.getElementById("nextLevel"),
    nextLevelValue: document.getElementById("nextLevelValue"),
    bonusHand: document.getElementById("bonusHand"),
    bonusHandCards: document.getElementById("bonusHandCards"),
    structureList: document.getElementById("structureList"),
    btnFullscreen: document.getElementById("btnFullscreen"),
    btnSound: document.getElementById("btnSound"),
    display: document.getElementById("display"),
    toast: document.getElementById("toast"),
  };

  // ---------- Канал синхронизации ----------
  const channel = new window.PokerChannel({
        onState: (state, type) => {
      clockOffset = state.server_time - Date.now() / 1000;

      // Смена уровня → выбранный звук уровня (см. /audio)
      if (latest && state.current.index !== latest.current.index) {
        if (soundEnabled) Audio.levelChangeVariantSound();
      }
      latest = state;
      render(state);

      // Событие «уровень закончился»: отдельный сигнал «время вышло».
      // Автоматический переход уже озвучен выше, поэтому здесь играем
      // только финальный сигнал обратного отсчёта, а не второй «переход».
      if (type === "level_changed" && soundEnabled) {
        Audio.countdownEnd();
      }
    },
    onStatus: (status) => {
      if (status === "disconnected") showToast("Переподключение…");
    },
  });

  // ---------- Рендер ----------
  function render(state) {
    const cur = state.current;
    const level = cur.level;
    const isBreak = cur.is_break;

    el.name.textContent = state.info.name || "Турнир";

        // Бейдж уровня: на перерыве — ОДНО слово «Перерыв».
    // Раньше сюда подставлялось имя уровня из структуры («Перерыв 15 мин»),
    // а строка статуса добавляла ещё «Идёт/Пауза» — получалось два слова.
    if (isBreak) {
      el.levelBadge.textContent = "Перерыв";
      el.levelBadge.classList.add("break");
    } else {
      el.levelBadge.textContent = `Уровень ${cur.number}`;
      el.levelBadge.classList.remove("break");
    }

        // Блайнды и анте. Анте вынесено отдельной мелкой строкой под блайндами
    // и по центру; если анте нет — строка не занимает места вовсе.
    if (isBreak) {
      el.blindValue.textContent = "—";
      el.anteValue.textContent = "—";
      el.anteRow.classList.add("is-empty");
      el.timer.classList.add("break");
    } else {
      el.blindValue.textContent = `${formatNumber(level.sb)} / ${formatNumber(level.bb)}`;
      const hasAnte = level.ante > 0;
      el.anteValue.textContent = hasAnte ? formatNumber(level.ante) : "—";
      el.anteRow.classList.toggle("is-empty", !hasAnte);
      el.timer.classList.remove("break");
    }

    // Статус
    if (state.timer.is_running) {
      el.statusPill.textContent = "Идёт";
      el.statusPill.className = "status-pill on";
    } else {
      el.statusPill.textContent = state.timer.remaining_ms === 0 ? "Завершено" : "Пауза";
      el.statusPill.className = "status-pill off";
    }

        // Следующий перерыв: показываем ВРЕМЯ до него, а не число уровней.
    // Текст статуса дублирует бейдж «Перерыв» — поэтому во время перерыва
    // строка пустая, чтобы на экране не было двух «Перерыв».
    if (isBreak) {
      el.nextBreak.textContent = "";
    } else if (state.next_break) {
      el.nextBreak.textContent = "До перерыва: --";
    } else {
      el.nextBreak.textContent = "Перерывы не запланированы";
    }

    // Статистика: «13/15» — осталось в игре / было изначально
    const s = state.stats;
    el.statPlayers.textContent =
      `${formatNumber(s.players_left)}/${formatNumber(s.players_start)}`;
    el.statAverage.textContent = formatNumber(s.average_stack);
    el.statRebuys.textContent = formatNumber(s.rebuys);
    el.statChipsInGame.textContent = formatNumber(s.chips_in_game);

    renderStructure(state);
    renderNextLevel(state);
    renderBonusHand(state);

    lastLevelIndex = cur.index;
    updateClock();
    updateNextBreak();
  }

  // ---------- Время до перерыва: часы и минуты, обновляется каждую секунду ----------
  // Сервер присылает ms_until на момент расчёта. Локально вычитаем, сколько
  // прошло с server_time, — так значение «тикает» между серверными тиками.
  function updateNextBreak() {
    if (!latest) return;
    const next = latest.next_break;
    if (!next || latest.current.is_break) return;

    const passedMs = (Date.now() / 1000 + clockOffset - latest.server_time) * 1000;
    const leftMs = Math.max(0, next.ms_until - passedMs);
    el.nextBreak.textContent = `До перерыва: ${formatDurationHuman(leftMs)}`;
  }

  // «2 ч 05 мин» / «34 мин». Секунды не нужны: интервал может быть часами.
  function formatDurationHuman(ms) {
    const totalMin = Math.floor(ms / 60000);
    const h = Math.floor(totalMin / 60);
    const m = totalMin % 60;
    if (h <= 0) return `${m} мин`;
    return `${h} ч ${String(m).padStart(2, "0")} мин`;
  }

  // ---------- Бонусная рука дня (внизу по центру) ----------
  const SUIT_SYMBOL = { s: "♠", h: "♥", d: "♦", c: "♣" };

  // Простая карта: ранг сверху, крупная масть снизу. Цвет — по масти.
  function cardHtml(rank, suit) {
    const sym = SUIT_SYMBOL[suit] || "?";
    const color = (suit === "h" || suit === "d") ? "red" : "black";
    const label = `${rank}${sym}`;
    return `<span class="playing-card ${color}" role="img" aria-label="${label}">
        <span class="pc-rank">${rank}</span>
        <span class="pc-suit">${sym}</span>
      </span>`;
  }

  function renderBonusHand(state) {
    const hand = state.bonus_hand;
    if (!hand || !hand.enabled) {
      el.bonusHand.hidden = true;
      return;
    }
    const key = `${hand.rank1}${hand.suit1}${hand.rank2}${hand.suit2}`;
    // Перерисовываем только при смене карт: иначе innerHTML мигает каждый тик
    if (el.bonusHandCards.dataset.key !== key) {
      el.bonusHandCards.innerHTML =
        cardHtml(hand.rank1, hand.suit1) + cardHtml(hand.rank2, hand.suit2);
      el.bonusHandCards.dataset.key = key;
    }
    el.bonusHand.hidden = false;
  }

    // ---------- Следующий уровень под текущими блайндами ----------
  // Показываем ближайший следующий уровень; если он перерыв — сам перерыв.
  function renderNextLevel(state) {
    const levels = state.levels || [];
    const next = levels[state.current.index + 1];

    el.nextLevel.classList.remove("break-row", "is-last");

    if (!next) {
      el.nextLevelValue.textContent = "—";
      el.nextLevel.classList.add("is-last");
      return;
    }

    if (next.type === "break") {
      el.nextLevelValue.textContent = `перерыв ${next.duration_min} мин`;
      el.nextLevel.classList.add("break-row");
      return;
    }

    // Без анте: в структуре и здесь анте больше не дублируется
    el.nextLevelValue.textContent =
      `${formatNumber(next.sb)} / ${formatNumber(next.bb)}`;
  }

    // ---------- Правая колонка: структура уровней и перерывов ----------
    // Окно НЕ фиксировано по числу строк — оно заполняет всю высоту панели.
    // Количество строк считается из реальной высоты и высоты одной строки,
    // поэтому на Full HD помещается столько, сколько визуально влезает.

    // «С контекстом»: на экране всегда есть один пройденный уровень сверху,
    // текущий — вторым. Значит сверху уходит 2 строки, остальное — вперёд.

    // Числа показываем ПОЛНОСТЬЮ (10000, а не 10К): колонка узкая, но
    // шрифт уменьшен, поэтому «25 000 / 50 000» помещается.

    // Сколько строк реально помещается в панель. Считаем от высоты одной
    // строки (включая gap), а не от предположения «8 строк».
    function visibleRowCount() {
      const list = el.structureList;
      const height = list.clientHeight;
      if (!height) return 8; // панель ещё не отрисована — безопасный дефолт
      const row = list.querySelector(".structure-row");
      if (!row) return 8;
      const gap = parseFloat(getComputedStyle(list).rowGap || "0") || 0;
      const rowHeight = row.getBoundingClientRect().height + gap;
      if (rowHeight <= 0) return 8;
      return Math.max(1, Math.floor(height / rowHeight));
    }

    function renderStructure(state) {
      const levels = state.levels || [];
      if (levels.length === 0) {
        el.structureList.innerHTML = `<div class="structure-empty">Структура не задана</div>`;
        return;
      }

      const curIdx = state.current.index;
      const total = levels.length;
      const rowsToShow = visibleRowCount();

      // Окно «с контекстом»: один уровень назад сверху, дальше — вперёд.
      // В конце турнира окно прижимается к концу, чтобы экран не пустел.
      const CONTEXT_ROWS = 1;
      let start = Math.max(0, curIdx - CONTEXT_ROWS);
      let end = Math.min(total, start + rowsToShow);
      if (end - start < rowsToShow) {
        start = Math.max(0, end - rowsToShow);
      }

      // Сквозной номер «обычных» уровней для подписи
      let number = levels.slice(0, start).filter((l) => l.type !== "break").length;

      const rows = [];
      for (let i = start; i < end; i++) {
        const lvl = levels[i];
        const isBreak = lvl.type === "break";
        if (!isBreak) number += 1;

        const cls = [];
        if (i === curIdx) cls.push("current");
        if (i < curIdx) cls.push("past");
        if (isBreak) cls.push("break-row");

        const num = isBreak ? "☕" : number;
        // Только блайнды: анте не показываем. Числа — полностью, без «К».
        const blinds = isBreak
          ? `перерыв · ${lvl.duration_min} мин`
          : `${formatNumber(lvl.sb)} / ${formatNumber(lvl.bb)}`;

        rows.push(`
          <div class="structure-row ${cls.join(" ")}">
            <span class="s-num">${num}</span>
            <span class="s-blinds">${blinds}</span>
            <span class="s-dur">${lvl.duration_min}′</span>
          </div>`);
      }
      el.structureList.innerHTML = rows.join("");

      el.structureList.classList.toggle("is-full", rows.length >= rowsToShow);
    }

  // При изменении размера окна число видимых строк меняется — перерисовываем
  let resizeTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { if (latest) renderStructure(latest); }, 150);
  });

  // ---------- Часы: локальная интерполяция между серверными тиками ----------
  function updateClock() {
    if (!latest) return;
    const t = latest.timer;
    let remainingMs = t.remaining_ms;
    if (t.is_running && t.running_since) {
      // Пересчёт от серверного времени с локальным смещением
      const nowServer = Date.now() / 1000 + clockOffset;
      remainingMs = Math.max(0, t.remaining_ms_at_pause - (nowServer - t.running_since) * 1000);
    }
    const totalSec = Math.ceil(remainingMs / 1000);
    el.timer.textContent = formatClock(totalSec);

        // Предупреждение за последние 5 секунд: тик ровно раз в секунду,
    // в такт отсчёту цифр на таймере. Каждую секунду — один сигнал.
    // Порог 5 (а не 10): на табло видно и цифры, и каждый «удар».
    const warn = t.is_running && remainingMs > 0 && remainingMs <= 5000;
    el.timer.classList.toggle("warning", warn);

    if (warn) {
      // totalSec: 5,4,3,2,1 — по нему выбираем «тон секунды»
      if (totalSec !== lastCountdownSecond && totalSec > 0) {
        lastCountdownSecond = totalSec;
        if (soundEnabled) Audio.countdownTick(totalSec);
      }
    } else {
      // Вне зоны: при следующем входе отсчёт начнётся заново
      lastCountdownSecond = 0;
    }
  }

  setInterval(updateClock, 250);
  // Перерыв считаем реже: точность до секунды не нужна, а текст «1 ч 05 мин»
  // меняется раз в минуту — перерисовывать его 4 раза в секунду незачем
  setInterval(updateNextBreak, 1000);

  // ---------- Выбор звуков прямо с табло ----------
  // Список звуков сохраняется в localStorage («poker.audio.variants»).
  // Его же читает pages /audio и это же применяет табло при загрузке,
  // поэтому выбор «переживает» перезапуск и работает на всех вкладках.
  const SOUND_KEY = "poker.audio.variants";

  function readSoundChoice() {
    try {
      const raw = localStorage.getItem(SOUND_KEY);
      if (raw) {
        const saved = JSON.parse(raw);
        return {
          countdown: saved.countdown || "metronome",
          level: saved.level || "fanfare",
        };
      }
    } catch (e) { /* приватный режим / битый JSON */ }
    return { countdown: "metronome", level: "fanfare" };
  }

  function saveSoundChoice(choice) {
    try {
      localStorage.setItem(SOUND_KEY, JSON.stringify(choice));
    } catch (e) { /* приватный режим — не сохраняем, но звук работает */ }
  }

  const soundChoice = readSoundChoice();

  // Селекты в разметке (могут отсутствовать — тогда просто не настраиваем)
  if (el.countdownSound) el.countdownSound.value = soundChoice.countdown;
  if (el.levelSound) el.levelSound.value = soundChoice.level;

  // Применяем сохранённый выбор к звуковому движку
  Audio.setCountdownVariant(soundChoice.countdown);
  Audio.setLevelVariant(soundChoice.level);

  if (el.countdownSound) {
    el.countdownSound.addEventListener("change", () => {
      soundChoice.countdown = el.countdownSound.value;
      Audio.setCountdownVariant(soundChoice.countdown);
      saveSoundChoice(soundChoice);
      showToast("Звук отсчёта: " + el.countdownSound.value);
    });
  }

  if (el.levelSound) {
    el.levelSound.addEventListener("change", () => {
      soundChoice.level = el.levelSound.value;
      Audio.setLevelVariant(soundChoice.level);
      saveSoundChoice(soundChoice);
      showToast("Звук уровня: " + el.levelSound.value);
    });
  }

  // Кнопки «прослушать»: короткий пример без выхода из табло
  if (el.previewCountdown) {
    el.previewCountdown.addEventListener("click", () => {
      Audio.setCountdownVariant(soundChoice.countdown);
      Audio.countdownTick(5);
      setTimeout(() => Audio.countdownTick(4), 400);
      setTimeout(() => Audio.countdownTick(3), 800);
    });
  }
  if (el.previewLevel) {
    el.previewLevel.addEventListener("click", () => {
      Audio.setLevelVariant(soundChoice.level);
      Audio.levelChangeVariantSound();
    });
  }

  // Показ/скрытие блока выбора: кнопка оверлея и клавиша S
  function toggleSoundPicker() {
    if (!el.soundPicker) return;
    el.soundPicker.hidden = !el.soundPicker.hidden;
  }
  if (el.btnSoundPicker) {
    el.btnSoundPicker.addEventListener("click", toggleSoundPicker);
  }

  // ---------- Toast ----------
  let toastTimer = null;
  function showToast(msg) {
    el.toast.textContent = msg;
    el.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.remove("show"), 2600);
  }

  // ---------- Fullscreen ----------
  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      el.display.requestFullscreen && el.display.requestFullscreen();
    } else {
      document.exitFullscreen && document.exitFullscreen();
    }
  }
  el.btnFullscreen.addEventListener("click", toggleFullscreen);
    document.addEventListener("keydown", (e) => {
    if (e.key === "f" || e.key === "F") toggleFullscreen();
    if (e.key === "m" || e.key === "M") toggleSound();
    if (e.key === "s" || e.key === "S") toggleSoundPicker();
  });

  // ---------- Звук: включается по первому клику (браузерная политика) ----------
  function toggleSound() {
    soundEnabled = !soundEnabled;
    Audio.setEnabled(soundEnabled);
    el.btnSound.textContent = soundEnabled ? "🔊" : "🔇";
    if (soundEnabled) {
      Audio.initAudio();
      Audio.warningBeep();
    }
    showToast(soundEnabled ? "Звук включён" : "Звук выключен");
  }
  el.btnSound.addEventListener("click", toggleSound);
  Audio.unlockOnFirstGesture();

  // ---------- Не гасим экран ----------
  // 1) Wake Lock API (если поддерживается)
  let wakeLock = null;
  async function requestWakeLock() {
    if ("wakeLock" in navigator) {
      try {
        wakeLock = await navigator.wakeLock.request("screen");
        wakeLock.addEventListener("release", () => { /* освобождён системой */ });
      } catch (e) { /* пользователь не разрешил — используем fallback */ }
    }
  }
  requestWakeLock();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) requestWakeLock();
  });

  // 2) Fallback: невидимое видео в цикле предотвращает засыпание в некоторых браузерах
  (function keepAwakeFallback() {
    const canvas = document.createElement("canvas");
    canvas.width = 1; canvas.height = 1;
    const ctx = canvas.getContext("2d");
    let raf = null;
    function draw() {
      ctx.fillStyle = "rgba(0,0,0,0.01)";
      ctx.fillRect(0, 0, 1, 1);
      raf = requestAnimationFrame(draw);
    }
    draw();
  })();

  // ---------- Превью-режим, если сервер недоступен ----------
  setTimeout(() => {
        if (!latest) {
      el.timer.textContent = "20:00";
      el.blindValue.textContent = "100 / 200";
      el.anteValue.textContent = "200";
      el.nextBreak.textContent = "До перерыва: 1 ч 05 мин";
    }
  }, 3000);
})();
