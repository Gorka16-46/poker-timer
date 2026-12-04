/* ==========================================================================
   display.js — табло. Только рисует состояние, полученное с сервера.
   Для плавности между серверными тиками локально интерполируем остаток,
   но всегда доверяем серверному значению (server_time → смещение часов).
   ========================================================================== */
(function () {
  "use strict";

  const { formatClock, formatNumber } = window.PokerUtil;
  const Audio = window.PokerAudio;

  let latest = null;          // последнее состояние с сервера
  let clockOffset = 0;        // server_time - local_time (сек)
  let lastLevelIndex = -1;
  let lastWarningState = false;
  let soundEnabled = false;

  const el = {
    name: document.getElementById("tournamentName"),
    levelBadge: document.getElementById("levelBadge"),
    timer: document.getElementById("timer"),
    statusPill: document.getElementById("statusPill"),
    nextBreak: document.getElementById("nextBreak"),
    blindValue: document.getElementById("blindValue"),
    anteValue: document.getElementById("anteValue"),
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

      // Смена уровня → звук
      if (latest && state.current.index !== latest.current.index) {
        if (soundEnabled) Audio.levelChangeSound();
      }
      latest = state;
      render(state);

      // Обработка флага «уровень закончился» (пришёл с событием tick)
      if (type === "level_changed" && soundEnabled) {
        Audio.levelEndSound();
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

    // Блайнды
    if (isBreak) {
      el.blindValue.textContent = "—";
      el.anteValue.textContent = "—";
      el.timer.classList.add("break");
    } else {
      el.blindValue.textContent = `${formatNumber(level.sb)} / ${formatNumber(level.bb)}`;
      el.anteValue.textContent = level.ante > 0 ? formatNumber(level.ante) : "—";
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

    const ante = next.ante ? ` · ${formatCompact(next.ante)}` : "";
    el.nextLevelValue.textContent =
      `${formatCompact(next.sb)} / ${formatCompact(next.bb)}${ante}`;
  }

    // ---------- Правая колонка: структура уровней и перерывов ----------
  // Окно НЕ фиксировано по числу строк — оно заполняет всю высоту панели.
  // Количество строк считается из реальной высоты и высоты одной строки,
  // поэтому на Full HD помещается столько, сколько визуально влезает.

  // «С контекстом»: на экране всегда есть один пройденный уровень сверху,
  // текущий — вторым. Значит сверху уходит 2 строки, остальное — вперёд.

  // Компактный формат для узкой колонки: 999 999 → 999К, 15 000 → 15К.
  // Полные числа с разделителями вроде «999 999 / 999 999 · 999 999»
  // физически не влезают в колонку Full HD при читаемом размере шрифта.
  function formatCompact(n) {
    if (n === null || n === undefined) return "—";
    const num = Number(n);
    if (num < 1000) return String(num);
    if (num % 1000 === 0) return `${Math.round(num / 1000)}К`;
    const val = (num / 1000).toFixed(1);
    // 999 950 → 999,9К; отбрасываем незначащий ноль: 15,0К → 15К
    return `${val.replace(/\.0$/, "").replace(".", ",")}К`;
  }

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
      const blinds = isBreak
        ? `перерыв · ${lvl.duration_min} мин`
        : `${formatCompact(lvl.sb)} / ${formatCompact(lvl.bb)}${lvl.ante ? " · " + formatCompact(lvl.ante) : ""}`;

      rows.push(`
        <div class="structure-row ${cls.join(" ")}">
          <span class="s-num">${num}</span>
          <span class="s-blinds">${blinds}</span>
          <span class="s-dur">${lvl.duration_min}′</span>
        </div>`);
    }
    el.structureList.innerHTML = rows.join("");

    // Шрифт настроен на «столько-то строк по высоте»: если строк не хватает
    // на всю панель (турнир почти закончился), растягивать нечего.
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

    // Предупреждение за последние 10 секунд
    const warn = t.is_running && remainingMs > 0 && remainingMs <= 10000;
    el.timer.classList.toggle("warning", warn);

    // Звук ровно на входе в 10-секундную зону (один раз)
    if (warn && !lastWarningState) {
      if (soundEnabled) Audio.warningBeep();
      lastWarningState = true;
    } else if (!warn) {
      lastWarningState = false;
    }
  }

  setInterval(updateClock, 250);
  // Перерыв считаем реже: точность до секунды не нужна, а текст «1 ч 05 мин»
  // меняется раз в минуту — перерисовывать его 4 раза в секунду незачем
  setInterval(updateNextBreak, 1000);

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
