/* ==========================================================================
   admin.js — панель управления. Управляет уровнями, игроками, настройками
   и таймером через REST API; состояние приходит по WebSocket.
   ========================================================================== */
(function () {
  "use strict";

  const { formatClock, formatNumber, api } = window.PokerUtil;

  let state = null;
  const el = {
    connDot: document.getElementById("connDot"),
    miniLevel: document.getElementById("miniLevel"),
    miniTimer: document.getElementById("miniTimer"),
    miniBlinds: document.getElementById("miniBlinds"),
    playersCount: document.getElementById("playersCount"),
    playersPlus: document.getElementById("playersPlus"),
    playersMinus: document.getElementById("playersMinus"),
    rebuysCount: document.getElementById("rebuysCount"),
    rebuysPlus: document.getElementById("rebuysPlus"),
    rebuysMinus: document.getElementById("rebuysMinus"),
    rebuysHint: document.getElementById("rebuysHint"),
    settingsForm: document.getElementById("settingsForm"),
    savePresetForm: document.getElementById("savePresetForm"),
    userPresets: document.getElementById("userPresets"),
    generatorForm: document.getElementById("generatorForm"),
    generatorSummary: document.getElementById("generatorSummary"),
    levelsBody: document.getElementById("levelsBody"),
    addLevelBtn: document.getElementById("addLevelBtn"),
    addBreakBtn: document.getElementById("addBreakBtn"),
    saveLevelsBtn: document.getElementById("saveLevelsBtn"),
    resetKeepBtn: document.getElementById("resetKeepBtn"),
    resetAllBtn: document.getElementById("resetAllBtn"),
    toast: document.getElementById("toast"),
    sActive: document.getElementById("sActive"),
    sAverage: document.getElementById("sAverage"),
    sRebuys: document.getElementById("sRebuys"),
    sChipsInGame: document.getElementById("sChipsInGame"),
    sPrize: document.getElementById("sPrize"),
  };

  // Локальная копия уровней (редактируется, потом сохраняется)
  let draftLevels = null;
  let draftDirty = false;

  // ---------- Канал ----------
  const channel = new window.PokerChannel({
    onState: (s) => {
      state = s;
      render();
    },
    onStatus: (status) => {
      el.connDot.className = "conn-dot";
      if (status === "connected") el.connDot.classList.add("connected");
      else if (status === "disconnected") el.connDot.classList.add("disconnected");
    },
  });

  // ---------- Общий рефреш UI ----------
  function render() {
    if (!state) return;
    const t = state.timer;
    const cur = state.current;
    const level = cur.level;

    el.miniLevel.textContent = cur.is_break
      ? (level.display_name || "Перерыв")
      : `Уровень ${cur.number}`;
    el.miniTimer.textContent = formatClock(Math.ceil(t.remaining_ms / 1000));
    el.miniBlinds.textContent = cur.is_break
      ? "—"
      : `${formatNumber(level.sb)} / ${formatNumber(level.bb)} / ${level.ante ? formatNumber(level.ante) : "—"}`;

    const s = state.stats;
    el.sActive.textContent = formatNumber(s.active_players);
    el.sAverage.textContent = formatNumber(s.average_stack);
    el.sRebuys.textContent = formatNumber(s.rebuys);
    el.sChipsInGame.textContent = formatNumber(s.chips_in_game);
    el.sPrize.textContent = formatNumber(Math.round(s.prize_pool));

    renderPlayers();
    renderSettings();
    // Перерисовываем таблицу уровней только если она не редактируется
    if (!draftDirty) renderLevels();
  }

  // ---------- Участники: количество игроков и счётчик ребаев ----------
  function renderCounters() {
    if (!state) return;
    // Не перетираем поле, пока пользователь его редактирует
    if (document.activeElement !== el.playersCount) {
      el.playersCount.value = state.stats.active_players;
    }
    if (document.activeElement !== el.rebuysCount) {
      el.rebuysCount.value = state.stats.rebuys;
    }
    const rebuySize = (state.chips && state.chips.rebuy) ?? state.settings.start_stack;
    el.rebuysHint.textContent = `Размер ребая: ${formatNumber(rebuySize)} фишек`;
  }

  async function setPlayersCount(count) {
    try {
      const res = await api("/api/players-count", "POST", { count: Math.max(0, Number(count) || 0) });
      if (res.snapshot) { state = res.snapshot; render(); }
    } catch (e) { showToast("Ошибка: " + e.message); }
  }

  async function changeRebuys(delta) {
    try {
      const res = await api("/api/rebuys", "POST", { delta });
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast(delta > 0 ? "Ребай +1" : "Ребай −1");
    } catch (e) { showToast("Ошибка: " + e.message); }
  }

  el.playersPlus.addEventListener("click", () =>
    setPlayersCount((Number(el.playersCount.value) || 0) + 1));
  el.playersMinus.addEventListener("click", () =>
    setPlayersCount((Number(el.playersCount.value) || 0) - 1));
  el.playersCount.addEventListener("change", () =>
    setPlayersCount(el.playersCount.value));
  el.rebuysPlus.addEventListener("click", () => changeRebuys(1));
  el.rebuysMinus.addEventListener("click", () => changeRebuys(-1));
  el.rebuysCount.addEventListener("change", async () => {
    try {
      const res = await api("/api/rebuys", "POST", { value: Math.max(0, Number(el.rebuysCount.value) || 0) });
      if (res.snapshot) { state = res.snapshot; render(); }
    } catch (e) { showToast("Ошибка: " + e.message); }
  });

  // ---------- Игроки ----------
  function renderPlayers() {
    renderCounters();
  }

  // ---------- Настройки ----------
  function renderSettings() {
    if (!state) return;
    const s = state.settings;
    const form = el.settingsForm;
    if (form.dataset.focused === "true") return; // не перетираем ввод
    form.name.value = state.info.name || "";
    form.start_stack.value = s.start_stack;
    form.buyin.value = s.buyin;
    // Пустое поле = «как стартовый стек» (null в настройках)
    form.rebuy_chips.value = s.rebuy_chips === null || s.rebuy_chips === undefined ? "" : s.rebuy_chips;
    form.addon_chips.value = s.addon_chips === null || s.addon_chips === undefined ? "" : s.addon_chips;
    const chips = state.chips || {};
    const rebuyHint = chips.rebuy !== undefined ? chips.rebuy : s.start_stack;
    const addonHint = chips.addon !== undefined ? chips.addon : s.start_stack;
    form.rebuy_chips.placeholder = `как стартовый стек (${rebuyHint})`;
    form.addon_chips.placeholder = `как стартовый стек (${addonHint})`;
  }
  el.settingsForm.addEventListener("focusin", () => { el.settingsForm.dataset.focused = "true"; });
  el.settingsForm.addEventListener("focusout", () => {
    setTimeout(() => {
      if (!el.settingsForm.matches(":focus-within")) el.settingsForm.dataset.focused = "false";
    }, 100);
  });
  el.settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    const parseNullable = (v) => (v === "" || v === null ? null : Number(v));
    try {
      const res = await api("/api/settings", "POST", {
        name: f.name.value,
        start_stack: Number(f.start_stack.value),
        buyin: Number(f.buyin.value),
        rebuy_chips: parseNullable(f.rebuy_chips.value),
        addon_chips: parseNullable(f.addon_chips.value),
      });
      el.settingsForm.dataset.focused = "false";
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast("Настройки сохранены");
    } catch (err) { showToast("Ошибка: " + err.message); }
  });

  // ---------- Таблица уровней ----------
  function ensureDraft() {
    if (!draftLevels) draftLevels = JSON.parse(JSON.stringify(state.levels || []));
    return draftLevels;
  }

  function renderLevels() {
    if (!state) return;
    if (!draftLevels) draftLevels = JSON.parse(JSON.stringify(state.levels || []));
    const curIdx = state.current.index;
    el.levelsBody.innerHTML = draftLevels.map((lvl, i) => {
      const isBreak = lvl.type === "break";
      const cls = (i === curIdx ? "current " : "") + (isBreak ? "break-row" : "");
      return `
        <tr class="${cls}" data-i="${i}">
          <td class="row-num">${i + 1}</td>
          <td><input class="input" data-f="duration_min" type="number" min="1" value="${lvl.duration_min}"></td>
          <td><input class="input" data-f="sb" type="number" min="0" value="${lvl.sb}" ${isBreak ? "disabled" : ""}></td>
          <td><input class="input" data-f="bb" type="number" min="0" value="${lvl.bb}" ${isBreak ? "disabled" : ""}></td>
          <td><input class="input" data-f="ante" type="number" min="0" value="${lvl.ante}" ${isBreak ? "disabled" : ""}></td>
          <td><select class="input" data-f="type">
                <option value="regular" ${isBreak ? "" : "selected"}>Уровень</option>
                <option value="break" ${isBreak ? "selected" : ""}>Перерыв</option>
              </select></td>
          <td><button class="mini-btn rd" data-del="${i}">✕</button></td>
        </tr>`;
    }).join("");

    el.levelsBody.querySelectorAll("tr[data-i]").forEach((tr) => {
      const i = Number(tr.dataset.i);
      tr.querySelectorAll("input[data-f], select[data-f]").forEach((inp) => {
        inp.addEventListener("input", () => {
          const f = inp.dataset.f;
          const lvl = draftLevels[i];
          if (f === "type") {
            lvl.type = inp.value;
            if (lvl.type === "break" && !lvl.name) lvl.name = `Перерыв ${lvl.duration_min} мин`;
            draftDirty = true;
            renderLevels();
            return;
          }
          const v = Number(inp.value) || 0;
          lvl[f] = f === "duration_min" ? Math.max(1, v) : Math.max(0, v);
          draftDirty = true;
        });
      });
      const delBtn = tr.querySelector("[data-del]");
      if (delBtn) delBtn.addEventListener("click", () => {
        draftLevels.splice(i, 1);
        draftDirty = true;
        renderLevels();
      });
    });

    if (draftDirty) el.saveLevelsBtn.textContent = "💾 Сохранить структуру *";
    else el.saveLevelsBtn.textContent = "💾 Сохранить структуру";
  }

  el.addLevelBtn.addEventListener("click", () => {
    const d = ensureDraft();
    const prev = d[d.length - 1] || { duration_min: 20, sb: 100, bb: 200, ante: 200 };
    // Автоматический BBA: анте = BB
    d.push({
      index: d.length + 1,
      duration_min: prev.duration_min,
      sb: Math.round(prev.bb),
      bb: Math.round(prev.bb * 1.4),
      ante: Math.round(prev.bb * 1.4),
      type: "regular",
      name: "",
    });
    draftDirty = true;
    renderLevels();
  });

  el.addBreakBtn.addEventListener("click", () => {
    const d = ensureDraft();
    d.push({
      index: d.length + 1,
      duration_min: 10,
      sb: 0, bb: 0, ante: 0,
      type: "break",
      name: "Перерыв 10 мин",
    });
    draftDirty = true;
    renderLevels();
  });

  el.saveLevelsBtn.addEventListener("click", async () => {
    try {
      const payload = { levels: draftLevels.map((l, i) => ({ ...l, index: i + 1 })) };
      const res = await api("/api/levels", "POST", payload);
      draftDirty = false;
      draftLevels = null;
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast("Структура сохранена");
    } catch (e) { showToast("Ошибка: " + e.message); }
  });

  // ---------- Пресеты ----------
  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.preset;
      try {
        const res = await api(`/api/presets/${id}`, "POST");
        draftLevels = null;
        draftDirty = false;
        if (res.snapshot) { state = res.snapshot; render(); }
        showToast("Пресет применён");
      } catch (e) { showToast("Ошибка: " + e.message); }
    });
  });

  // ---------- Пользовательские пресеты (сохраняются между сессиями) ----------
  let userPresets = [];

  async function loadUserPresets() {
    try {
      userPresets = await api("/api/user-presets");
      renderUserPresets();
    } catch (e) {
      userPresets = [];
      renderUserPresets();
    }
  }

  function renderUserPresets() {
    if (!el.userPresets) return;
    if (!userPresets.length) {
      el.userPresets.innerHTML = `<div class="muted">Сохранённых пресетов пока нет.</div>`;
      return;
    }
    el.userPresets.innerHTML = userPresets.map((p) => `
      <div class="user-preset-row" data-id="${p.id}">
        <div class="user-preset-info">
          <div class="user-preset-name">${escapeHtml(p.name)}</div>
          <div class="user-preset-meta">${p.levels_count} уровней</div>
        </div>
        <div class="user-preset-actions">
          <button class="btn btn-ghost small" data-apply="${p.id}">Применить</button>
          <button class="mini-btn rd" data-remove="${p.id}" title="Удалить пресет">✕</button>
        </div>
      </div>`).join("");

    el.userPresets.querySelectorAll("[data-apply]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const res = await api(`/api/user-presets/${btn.dataset.apply}/apply`, "POST");
          draftLevels = null; draftDirty = false;
          if (res.snapshot) { state = res.snapshot; render(); }
          showToast("Пресет применён");
        } catch (e) { showToast("Ошибка: " + e.message); }
      });
    });
    el.userPresets.querySelectorAll("[data-remove]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const p = userPresets.find((x) => x.id === Number(btn.dataset.remove));
        if (!confirm(`Удалить пресет «${p ? p.name : ""}»?`)) return;
        try {
          await api(`/api/user-presets/${btn.dataset.remove}`, "DELETE");
          showToast("Пресет удалён");
          await loadUserPresets();
        } catch (e) { showToast("Ошибка: " + e.message); }
      });
    });
  }

  if (el.savePresetForm) {
    el.savePresetForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = e.target;
      const name = f.preset_name.value.trim();
      if (!name) { showToast("Введите название пресета"); return; }
      try {
        await api("/api/user-presets", "POST", { name });
        f.preset_name.value = "";
        showToast("Пресет сохранён");
        await loadUserPresets();
      } catch (err) { showToast("Ошибка: " + err.message); }
    });
  }

  loadUserPresets();

  // ---------- Генератор ----------
  el.generatorForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    const body = {
      players: Number(f.players.value),
      hours: Number(f.hours.value),
      start_stack: Number(f.start_stack.value),
      level_minutes: Number(f.level_minutes.value),
    };
    try {
      const res = await api("/api/generate", "POST", body);
      draftLevels = null;
      draftDirty = false;
      if (res.snapshot) { state = res.snapshot; render(); }
      showSummary(state);
      showToast("Структура сгенерирована");
    } catch (err) { showToast("Ошибка: " + err.message); }
  });

  function showSummary(s) {
    const regular = s.levels.filter((l) => l.type === "regular");
    const last = regular[regular.length - 1];
    const growth = [];
    for (let i = 1; i < regular.length; i++) {
      if (regular[i - 1].bb) growth.push(regular[i].bb / regular[i - 1].bb);
    }
    const avgGrowth = growth.length ? (growth.reduce((a, b) => a + b, 0) / growth.length) : 1;
    const finalStackBB = last && last.bb ? Math.round((s.settings.start_stack * s.settings.start_players / Math.min(s.settings.start_players, 9)) / last.bb) : 0;
    el.generatorSummary.innerHTML = `
      Уровней: <b>${regular.length}</b> ·
      средний рост: <b>×${avgGrowth.toFixed(2)}</b> ·
      финальный ББ: <b>${formatNumber(last ? last.bb : 0)}</b> ·
      финальный средний стек: <b class="${finalStackBB >= 10 && finalStackBB <= 20 ? "good" : "bad"}">${finalStackBB} BB</b>`;
  }

  // ---------- Таймер ----------
  document.querySelectorAll("[data-timer]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const action = btn.dataset.timer;
      try {
        const res = await api(`/api/timer/${action}`, "POST");
        if (res.snapshot) { state = res.snapshot; render(); }
        showToast(res.detail || action);
      } catch (e) { showToast("Ошибка: " + e.message); }
    });
  });

  // ---------- Сброс ----------
  el.resetKeepBtn.addEventListener("click", async () => {
    if (!confirm("Сбросить таймер и счётчик ребаев на начало?")) return;
    try {
      const res = await api("/api/tournament/reset", "POST", { clear_players: false });
      draftLevels = null; draftDirty = false;
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast("Таймер сброшен");
    } catch (e) { showToast("Ошибка: " + e.message); }
  });
  el.resetAllBtn.addEventListener("click", async () => {
    if (!confirm("Сбросить таймер и обнулить количество игроков и ребаев?")) return;
    try {
      const res = await api("/api/tournament/reset", "POST", { clear_players: true });
      draftLevels = null; draftDirty = false;
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast("Турнир сброшен");    } catch (e) { showToast("Ошибка: " + e.message); }
  });

  // ---------- Утилиты ----------
  function actionLabel(a) {
    return { rebuy: "Ребай", addon: "Аддон", eliminate: "Игрок выбыл", revive: "Игрок возвращён" }[a] || a;
  }
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  let toastTimer = null;
  function showToast(msg) {
    el.toast.textContent = msg;
    el.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.remove("show"), 2200);
  }

  // Периодическое обновление мини-таймера между серверными тиками
  setInterval(() => {
    if (!state || !state.timer.is_running) return;
    el.miniTimer.textContent = formatClock(Math.ceil(state.timer.remaining_ms / 1000));
  }, 500);
})();
