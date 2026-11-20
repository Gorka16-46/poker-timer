/* ==========================================================================
   ws-client.js — переиспользуемый WebSocket-канал с авто-реконнектом.
   Любой клиент получает полный snapshot при (пере)подключении,
   поэтому «пропущенные» события не ломают состояние.
   ========================================================================== */
(function (global) {
  "use strict";

  class PokerChannel {
    constructor(options) {
      this.onState = (options && options.onState) || function () {};
      this.onEvent = (options && options.onEvent) || function () {};
      this.onStatus = (options && options.onStatus) || function () {};
      this.ws = null;
      this.reconnectDelay = 500;
      this.maxDelay = 10000;
      this.closedByUser = false;
      this._connect();
      // При возврате на вкладку — проверяем соединение
      document.addEventListener("visibilitychange", () => {
        if (!document.hidden && (!this.ws || this.ws.readyState !== WebSocket.OPEN)) {
          this.reconnectDelay = 500;
          this._connect();
        }
      });
      // Keep-alive пинг
      this._pingTimer = setInterval(() => this._ping(), 20000);
    }

    _url() {
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      return `${proto}//${location.host}/ws`;
    }

    _connect() {
      if (this.closedByUser) return;
      try {
        this.ws = new WebSocket(this._url());
      } catch (e) {
        this._scheduleReconnect();
        return;
      }
      this.onStatus("connecting");

      this.ws.onopen = () => {
        this.reconnectDelay = 500;
        this.onStatus("connected");
      };
      this.ws.onmessage = (ev) => {
        let msg;
        try { msg = JSON.parse(ev.data); } catch (e) { return; }
        if (msg.type === "snapshot") {
          this.onStatus("connected");
          this.onState(msg.state, msg.type);
        } else if (msg.state) {
          this.onState(msg.state, msg.type);
          this.onEvent(msg);
        } else {
          this.onEvent(msg);
        }
      };
      this.ws.onclose = () => {
        this.onStatus("disconnected");
        this._scheduleReconnect();
      };
      this.ws.onerror = () => {
        try { this.ws.close(); } catch (e) {}
      };
    }

    _scheduleReconnect() {
      if (this.closedByUser) return;
      const delay = this.reconnectDelay + Math.random() * 200;
      setTimeout(() => this._connect(), delay);
      this.reconnectDelay = Math.min(this.maxDelay, this.reconnectDelay * 1.7);
    }

    _ping() {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "ping" }));
      }
    }

    close() {
      this.closedByUser = true;
      clearInterval(this._pingTimer);
      if (this.ws) this.ws.close();
    }
  }

  // ---------- Вспомогательные функции ----------
  function formatClock(totalSeconds) {
    const s = Math.max(0, Math.floor(totalSeconds));
    const m = Math.floor(s / 60);
    const sec = s % 60;
    return `${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
  }

  function formatNumber(n) {
    if (n === null || n === undefined) return "—";
    return Number(n).toLocaleString("ru-RU");
  }

  function formatDuration(ms) {
    const s = Math.floor(ms / 1000);
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    if (h > 0) return `${h} ч ${m} мин`;
    return `${m} мин`;
  }

  // ---------- API-обёртки ----------
  async function api(path, method = "GET", body = null) {
    const opts = { method, headers: { "Content-Type": "application/json" } };
    if (body !== null) opts.body = JSON.stringify(body);
    const res = await fetch(path, opts);
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(`API ${res.status}: ${txt}`);
    }
    return res.json();
  }

  global.PokerChannel = PokerChannel;
  global.PokerUtil = { formatClock, formatNumber, formatDuration, api };
})(window);
