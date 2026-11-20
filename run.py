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
    содержат кириллицу. Поэтому здесь принудительно ставим UTF-8; в
    «Запустить табло.bat» заданы те же переменные (PYTHONUTF8=1,
    PYTHONIOENCODING=utf-8), чтобы совпадало и для дочерних процессов.

    Если переключить не удалось (старая консоль, перенаправление в файл),
    просто продолжаем — это не критично.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def _lan_address() -> str | None:
    """IP-адрес компьютера в локальной сети (для доступа с телефона).

    Соединение по UDP с внешним адресом нужно только чтобы ОС выбрала
    сетевой интерфейс — пакеты никуда не отправляются, интернет не нужен.
    Возвращает None, если сети нет.
    """
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        # 127.0.0.1 — значит, сетевого интерфейса нет
        return None if ip.startswith("127.") else ip
    except OSError:
        return None
    finally:
        sock.close()


def _print_access_addresses() -> None:
    """Печатаем адреса панели и табло для компьютера и для телефона."""
    base = f"http://127.0.0.1:{PORT}"
    print()
    print("=" * 56)
    print("  Табло готово к работе")
    print("=" * 56)
    print(f"  На этом компьютере: {base}/admin")
    lan = _lan_address()
    if lan:
        print(f"  Телефон / планшет:  http://{lan}:{PORT}/admin")
        if HOST in ("0.0.0.0", ""):
            print("  (телефон должен быть в той же сети Wi-Fi)")
        else:
            print(f"  Внимание: сервер слушает только {HOST} — с телефона не зайти.")
    else:
        print("  Телефон / планшет:  нет подключения к локальной сети")
    print("=" * 56)
    print()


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
    _print_access_addresses()
    threading.Thread(
        target=_open_browser_when_ready,
        args=(f"{base}/admin", f"{base}/health"),
        daemon=True,
    ).start()

    # reload=False: состояние на сервере, авто-перезагрузка не нужна
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False, log_level="info")


if __name__ == "__main__":
    main()
