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
    addPlayerForm: document.getElementById("addPlayerForm"),
    playersList: document.getElementById("playersList"),
    settingsForm: document.getElementById("settingsForm"),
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
    el.sPrize.textContent = formatNumber(Math.round(s.prize_pool));

    renderPlayers();
    renderSettings();
    // Перерисовываем таблицу уровней только если она не редактируется
    if (!draftDirty) renderLevels();
  }

  // ---------- Игроки ----------
  function renderPlayers() {
    if (!state) return;
    const players = state.players || [];
    // Размеры ребая/аддона — для подсказок и подписей кнопок
    const rebuySize = (state.chips && state.chips.rebuy) ?? state.settings.start_stack;
    const addonSize = (state.chips && state.chips.addon) ?? state.settings.start_stack;
    if (players.length === 0) {
      el.playersList.innerHTML = `<div class="muted">Пока нет игроков. Добавьте первого.</div>`;
      return;
    }
    el.playersList.innerHTML = players.map((p) => {
      const meta = [];
      if (p.rebuys) meta.push(`ребай ×${p.rebuys}`);
      if (p.addons) meta.push(`аддон ×${p.addons}`);
      if (p.eliminated) meta.push("выбыл");
      // Ребай — только при нулевом стеке; аддон — только при наличии фишек
      const busted = p.stack <= 0 || p.eliminated;
      const rebuyDisabled = !busted;
      const addonDisabled = busted;
      return `
        <div class="player-row ${p.eliminated ? "eliminated" : ""}" data-id="${p.id}">
          <span class="player-seat">${p.seat ? "#" + p.seat : "—"}</span>
          <div>
            <div class="player-name">${escapeHtml(p.name)}</div>
            <div class="player-meta">${meta.join(" · ") || "в игре"}</div>
          </div>
          <div class="player-stack">${formatNumber(p.stack)}</div>
          <div class="player-actions">
            <button class="mini-btn" data-act="rebuy" title="Ребай: стек = ${formatNumber(rebuySize)}"
              ${rebuyDisabled ? "disabled" : ""}>↻</button>
            <button class="mini-btn" data-act="addon" title="Аддон: +${formatNumber(addonSize)}"
              ${addonDisabled ? "disabled" : ""}>＋</button>
            <button class="mini-btn rd" data-act="eliminate" title="Вылет">✕</button>
          </div>
        </div>`;
    }).join("");

    el.playersList.querySelectorAll(".player-row").forEach((row) => {
      const id = Number(row.dataset.id);
      row.querySelectorAll("[data-act]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const action = btn.dataset.act;
          try {
            const res = await api(`/api/players/${id}/action`, "POST", { action });
            if (res.snapshot) { state = res.snapshot; render(); }
            showToast(actionLabel(action));
          } catch (e) { showToast("Ошибка: " + e.message); }
        });
      });
    });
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
    form.org_percent.value = s.org_percent;
    form.cash_deduction.value = s.cash_deduction;
    form.start_players.value = s.start_players;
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
        org_percent: Number(f.org_percent.value),
        cash_deduction: Number(f.cash_deduction.value),
        start_players: Number(f.start_players.value),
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

  // ---------- Игроки: добавление ----------
  el.addPlayerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    const name = f.name.value.trim();
    if (!name) return;
    const seat = f.seat.value ? Number(f.seat.value) : null;
    try {
      const res = await api("/api/players", "POST", { name, seat });
      f.name.value = "";
      f.seat.value = "";
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast("Игрок добавлен");
    } catch (err) { showToast("Ошибка: " + err.message); }
  });

  // ---------- Сброс ----------
  el.resetKeepBtn.addEventListener("click", async () => {
    if (!confirm("Сбросить таймер на начало, оставив игроков?")) return;
    try {
      const res = await api("/api/tournament/reset", "POST", { clear_players: false });
      draftLevels = null; draftDirty = false;
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast("Таймер сброшен");
    } catch (e) { showToast("Ошибка: " + e.message); }
  });
  el.resetAllBtn.addEventListener("click", async () => {
    if (!confirm("Удалить всех игроков и сбросить таймер? Это необратимо.")) return;
    try {
      const res = await api("/api/tournament/reset", "POST", { clear_players: true });
      draftLevels = null; draftDirty = false;
      if (res.snapshot) { state = res.snapshot; render(); }
      showToast("Турнир сброшен");
    } catch (e) { showToast("Ошибка: " + e.message); }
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
