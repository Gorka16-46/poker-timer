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
    statPrize: document.getElementById("statPrize"),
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

    // Бейдж уровня
    if (isBreak) {
      el.levelBadge.textContent = level.display_name || "Перерыв";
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

    // Следующий перерыв
    if (state.next_break) {
      el.nextBreak.textContent = `Перерыв ${state.next_break.name} — через ${state.next_break.levels_away} ур.`;
    } else {
      el.nextBreak.textContent = "Перерывы не запланированы";
    }

    // Статистика
    const s = state.stats;
    el.statPlayers.textContent = formatNumber(s.active_players);
    el.statAverage.textContent = formatNumber(s.average_stack);
    el.statRebuys.textContent = formatNumber(s.rebuys);
    el.statPrize.textContent = formatNumber(Math.round(s.prize_pool));

    lastLevelIndex = cur.index;
    updateClock();
  }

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
    }
  }, 3000);
})();
