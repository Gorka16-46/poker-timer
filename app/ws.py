"""WebSocket-канал синхронизации всех вкладок.

Протокол:
- при подключении клиент сразу получает {"type": "snapshot", "state": ...}
- затем сервер пушит события: tick, timer, levels, players, settings, level_changed
- клиент может слать {"type": "ping"} — сервер отвечает {"type": "pong"} (keep-alive)

Если соединение рвётся — клиент переподключается и получает полный snapshot,
поэтому «потеря» промежуточных событий не критична.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger("poker.ws")

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    manager = ws.app.state.manager
    queue = manager.subscribe()

    try:
        # Полный догружающий sync сразу после подключения
        await ws.send_json({"type": "snapshot", "state": manager.state()})

        async def sender() -> None:
            while True:
                message = await queue.get()
                await ws.send_json(message)

        async def receiver() -> None:
            while True:
                data = await ws.receive_json()
                if isinstance(data, dict) and data.get("type") == "ping":
                    await ws.send_json({"type": "pong"})

        send_task = asyncio.create_task(sender())
        recv_task = asyncio.create_task(receiver())
        done, pending = await asyncio.wait(
            {send_task, recv_task}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        for task in pending:
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
    except WebSocketDisconnect:
        logger.debug("Клиент отключился")
    except Exception:  # noqa: BLE001
        logger.exception("Ошибка WebSocket-соединения")
    finally:
        manager.unsubscribe(queue)
        try:
            await ws.close()
        except Exception:  # noqa: BLE001
            pass
