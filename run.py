"""Точка входа для запуска без uvicorn-команды: `python run.py`."""

from __future__ import annotations

import uvicorn

from app.config import HOST, PORT


def main() -> None:
    # reload=False: состояние на сервере, авто-перезагрузка не нужна в проде
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False, log_level="info")


if __name__ == "__main__":
    main()
