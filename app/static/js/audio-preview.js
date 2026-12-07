/* ==========================================================================
   audio-preview.js — прослушивание и выбор вариантов звука.
   Ничего не отправляет на сервер: выбор хранится в localStorage, а
   display.js читает его при загрузке.
   ========================================================================== */
(function () {
  "use strict";

  const Audio = window.PokerAudio;
  const STORAGE_KEY = "poker.audio.variants";

  // Метаданные вариантов: что показать в карточке
  const COUNTDOWN = [
    {
      key: "metronome",
      title: "A. Метроном",
      desc: "Однообразный глухой щелчок, как у настоящего механического " +
            "метронома: одинаковый от секунды к секунде, без повышения.",
    },
    {
      key: "gong",
      title: "B. Гонг",
      desc: "Низкий мягкий удар с длинным затуханием и обертоном. " +
            "Солидно, слышно в шумном зале.",
    },
    {
      key: "siren",
      title: "C. Сирена",
      desc: "Двойной «пи-пи» каждую секунду. Самый заметный вариант, " +
            "может напрягать при длительном турнире.",
    },
    {
      key: "bell",
      title: "D. Колокольчик",
      desc: "Чистый высокий тон с обертоном. Самый деликатный — " +
            "почти не мешает разговорам.",
    },
  ];

  const LEVEL = [
    {
      key: "fanfare",
      title: "A. Фанфара",
      desc: "Три восходящих аккорда. Торжественно: «новый уровень».",
    },
    {
      key: "chord",
      title: "B. Мажорный аккорд",
      desc: "До-мажор одним ударом, короткое затухание. Мягко и музыкально.",
    },
    {
      key: "whistle",
      title: "C. Свисток",
      desc: "Короткий скользящий вверх тон — как свисток дилера.",
    },
    {
      key: "knocks",
      title: "D. Три удара",
      desc: "Три равномерных низких удара. Сдержанно и чётко.",
    },
  ];

  // ---- Хранилище выбора (localStorage) ----
  function loadChoice() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) return JSON.parse(raw);
    } catch (e) { /* битый JSON — игнорируем */ }
    return { countdown: "metronome", level: "fanfare" };
  }

  function saveChoice(choice) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(choice));
    } catch (e) { /* приватный режим — просто не сохраняем */ }
  }

  let choice = loadChoice();

  // ---- Показ/обновление карточек ----
  function makeCard(item, kind) {
    const card = document.createElement("div");
    card.className = "audio-card";
    card.dataset.kind = kind;
    card.dataset.key = item.key;

    card.innerHTML = `
      <h3>${item.title} <span class="badge-cur">выбрано</span></h3>
      <p>${item.desc}</p>
      <div class="audio-actions">
        <button class="play" type="button">▶ Прослушать</button>
        <button class="choose" type="button">Выбрать</button>
      </div>
    `;

    card.querySelector(".play").addEventListener("click", () => playPreview(kind, item.key));
    card.querySelector(".choose").addEventListener("click", () => choose(kind, item.key));
    return card;
  }

  function buildGrid(gridEl, items, kind) {
    items.forEach((item) => gridEl.appendChild(makeCard(item, kind)));
  }

  // ---- Прослушивание ----
  // Для отсчёта: 5 тиков подряд (5→1) затем финальный сигнал.
  // Для смены уровня: сам вариант.
  function playPreview(kind, key) {
    Audio.initAudio();
    if (kind === "countdown") {
      const old = Audio.getCountdownVariant();
      Audio.setCountdownVariant(key);
      for (let i = 5; i >= 1; i--) {
        setTimeout(() => Audio.countdownTick(i), (5 - i) * 1000);
      }
      setTimeout(() => {
        Audio.countdownEnd();
        // Возвращаем текущий рабочий вариант после прослушивания
        Audio.setCountdownVariant(choice.countdown);
      }, 5000);
      // не трогаем working-вариант: восстанавливаем сразу
      Audio.setCountdownVariant(choice.countdown);
      void old;
    } else {
      const old = Audio.getLevelVariant();
      Audio.setLevelVariant(key);
      Audio.levelChangeVariantSound();
      Audio.setLevelVariant(choice.level);
      void old;
    }
  }

  // ---- Выбор ----
  function choose(kind, key) {
    choice[kind] = key;
    saveChoice(choice);
    applyWorking();
    refreshCards();
    updateStatus();
  }

  // Применяем выбор к работающим звукам (для остальных вкладок/табло
  // это сделает display.js при загрузке — см. readSavedVariants).
  function applyWorking() {
    Audio.setCountdownVariant(choice.countdown);
    Audio.setLevelVariant(choice.level);
  }

  function refreshCards() {
    document.querySelectorAll(".audio-card").forEach((card) => {
      const kind = card.dataset.kind;
      const key = card.dataset.key;
      card.classList.toggle("selected", choice[kind] === key);
    });
  }

  function updateStatus() {
    const st = document.getElementById("audioStatus");
    const c = COUNTDOWN.find((x) => x.key === choice.countdown);
    const l = LEVEL.find((x) => x.key === choice.level);
    st.innerHTML =
      `Сейчас выбрано: последние секунды — <b>${c ? c.title : choice.countdown}</b>, ` +
      `смена уровня — <b>${l ? l.title : choice.level}</b>.`;
  }

  // Экспортируем, чтобы display.js мог прочитать сохранённый выбор
  window.PokerAudioChoice = { load: loadChoice };

  // ---- Запуск ----
  Audio.unlockOnFirstGesture();
  buildGrid(document.getElementById("countdownGrid"), COUNTDOWN, "countdown");
  buildGrid(document.getElementById("levelGrid"), LEVEL, "level");
  refreshCards();
  applyWorking();
  updateStatus();
})();
