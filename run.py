"""Точка входа для запуска без uvicorn-команды: `python run.py`.

Используется файлом «Запустить табло.bat»: поднимает сервер и открывает
браузер на панели управления. Лог пишется в data/poker_timer.log —
если что-то не открылось, его можно посмотреть.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import uvicorn

from app.config import DATA_DIR, HOST, PORT

LOGGER = logging.getLogger("poker.run")


def _open_browser_when_ready(url: str, health_url: str, timeout: float = 20.0) -> None:
    """Открыть браузер, как только сервер начнёт отвечать."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1):
                break
        except (urllib.error.URLError, OSError):
            time.sleep(0.3)
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001 - отсутствие браузера не должно ронять сервер
        LOGGER.warning("Не удалось открыть браузер, откройте вручную: %s", url)


def _force_utf8_console() -> None:
    """Консоль Windows: переключаем вывод на UTF-8, чтобы не было «кракозябр».

    В cmd.exe кодировка Python по умолчанию — cp1251, а сообщения и логи
    содержат кириллицу. В «Запустить табло.bat» консоль переведена в UTF-8
    (`chcp 65001`), поэтому Python тоже должен писать в UTF-8, иначе
    кириллица в stderr превращается в «??».

    Если переключить не удалось (старая консоль, перенаправление в файл),
    просто продолжаем — это не критично.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def main() -> None:
    _force_utf8_console()
    # Лог в файл рядом с базой — чтобы можно было диагностировать проблемы
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(DATA_DIR / "poker_timer.log", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )

    base = f"http://127.0.0.1:{PORT}"
    threading.Thread(
        target=_open_browser_when_ready,
        args=(f"{base}/admin", f"{base}/health"),
        daemon=True,
    ).start()

    # reload=False: состояние на сервере, авто-перезагрузка не нужна
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False, log_level="info")


if __name__ == "__main__":
    main()
