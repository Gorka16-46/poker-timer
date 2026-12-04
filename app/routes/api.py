"""REST API для управления турниром.

Все мутирующие эндпоинты вызывают методы TournamentManager, которые
делают persist в SQLite и broadcast по WebSocket.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..generator import generate_structure, analyse_structure
from ..models import ActionResponse, GeneratorRequest, Level, LevelCreate
from ..presets import build_preset, preset_list

router = APIRouter(prefix="/api")


def manager(request: Request):
    """Достаём менеджер из app.state (создан в lifespan)."""
    return request.app.state.manager


# --------------------------------------------------------------------------- #
# Состояние
# --------------------------------------------------------------------------- #
@router.get("/state")
async def get_state(request: Request) -> dict:
    return manager(request).state()


@router.get("/presets")
async def get_presets() -> list[dict]:
    return preset_list()


# --------------------------------------------------------------------------- #
# Уровни
# --------------------------------------------------------------------------- #
class LevelsPayload(BaseModel):
    levels: list[Level]


@router.post("/levels")
async def set_levels(request: Request, payload: LevelsPayload) -> ActionResponse:
    state = await manager(request).set_levels(payload.levels)
    return ActionResponse(detail="Структура сохранена", snapshot=state)


@router.post("/levels/preview")
async def preview_levels(payload: LevelsPayload) -> dict:
    """Превью без сохранения (для редактора в админке)."""
    return {"levels": [lvl.model_dump() for lvl in payload.levels]}


class MovePayload(BaseModel):
    index: int
    direction: int  # -1 вверх, +1 вниз


@router.post("/levels/move")
async def move_level(request: Request, payload: MovePayload) -> ActionResponse:
    mgr = manager(request)
    levels = list(mgr.snapshot.levels)
    i = payload.index
    j = i + payload.direction
    if 0 <= i < len(levels) and 0 <= j < len(levels):
        levels[i], levels[j] = levels[j], levels[i]
    state = await mgr.set_levels(levels)
    return ActionResponse(detail="Порядок изменён", snapshot=state)


@router.delete("/levels/{index}")
async def delete_level(request: Request, index: int) -> ActionResponse:
    mgr = manager(request)
    levels = list(mgr.snapshot.levels)
    if 0 <= index < len(levels):
        levels.pop(index)
    state = await mgr.set_levels(levels)
    return ActionResponse(detail="Уровень удалён", snapshot=state)


@router.post("/levels/add")
async def add_level(request: Request, payload: LevelCreate | None = None) -> ActionResponse:
    mgr = manager(request)
    levels = list(mgr.snapshot.levels)
    data = payload or LevelCreate()
    levels.append(
        Level(
            index=len(levels) + 1,
            duration_min=data.duration_min,
            sb=data.sb,
            bb=data.bb,
            ante=data.ante,
            type=data.type,
            name=data.name,
        )
    )
    state = await mgr.set_levels(levels)
    return ActionResponse(detail="Уровень добавлен", snapshot=state)


@router.post("/presets/{preset_id}")
async def apply_preset(request: Request, preset_id: str) -> ActionResponse:
    try:
        state = await manager(request).apply_preset(preset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ActionResponse(detail="Пресет применён", snapshot=state)


# --------------------------------------------------------------------------- #
# Генератор
# --------------------------------------------------------------------------- #
@router.post("/generate")
async def generate(request: Request, payload: GeneratorRequest) -> ActionResponse:
    state = await manager(request).generate(
        payload.players, payload.hours, payload.start_stack, payload.level_minutes
    )
    return ActionResponse(detail="Структура сгенерирована", snapshot=state)


@router.post("/generate/preview")
async def generate_preview(payload: GeneratorRequest) -> dict:
    levels = generate_structure(
        payload.players, payload.hours, payload.start_stack, payload.level_minutes
    )
    return {
        "levels": [lvl.model_dump() for lvl in levels],
        "analysis": analyse_structure(levels, payload.players, payload.start_stack),
    }


# --------------------------------------------------------------------------- #
# Таймер
# --------------------------------------------------------------------------- #
@router.post("/timer/{action}")
async def timer_action(request: Request, action: str) -> ActionResponse:
    mgr = manager(request)
    handlers = {
        "start": mgr.timer_start,
        "pause": mgr.timer_pause,
        "stop": mgr.timer_stop,
        "next": mgr.timer_next,
        "prev": mgr.timer_prev,
    }
    if action in ("plus", "plus_min"):
        state = await mgr.timer_adjust(1)
        return ActionResponse(detail="+1 минута", snapshot=state)
    if action in ("minus", "minus_min"):
        state = await mgr.timer_adjust(-1)
        return ActionResponse(detail="−1 минута", snapshot=state)
    handler = handlers.get(action)
    if handler is None:
        raise HTTPException(status_code=404, detail=f"Неизвестное действие: {action}")
    state = await handler()
    return ActionResponse(detail=action, snapshot=state)


class GotoPayload(BaseModel):
    index: int


@router.post("/timer/goto")
async def timer_goto(request: Request, payload: GotoPayload) -> ActionResponse:
    state = await manager(request).timer_goto(payload.index)
    return ActionResponse(detail="Переход к уровню", snapshot=state)


# --------------------------------------------------------------------------- #
# Игроки
# --------------------------------------------------------------------------- #
class PlayerCreate(BaseModel):
    name: str
    seat: int | None = None


@router.post("/players")
async def add_player(request: Request, payload: PlayerCreate) -> ActionResponse:
    state = await manager(request).add_player(payload.name, payload.seat)
    return ActionResponse(detail="Игрок добавлен", snapshot=state)


class PlayerAction(BaseModel):
    action: str  # rebuy | addon | eliminate | revive


@router.post("/players/{player_id}/action")
async def player_action(request: Request, player_id: int, payload: PlayerAction) -> ActionResponse:
    try:
        state = await manager(request).player_action(player_id, payload.action)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ActionResponse(detail=payload.action, snapshot=state)


class PlayerUpdate(BaseModel):
    name: str | None = None
    seat: int | None = None
    stack: int | None = None


@router.put("/players/{player_id}")
async def update_player(request: Request, player_id: int, payload: PlayerUpdate) -> ActionResponse:
    try:
        state = await manager(request).update_player(
            player_id, payload.name, payload.seat, payload.stack
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ActionResponse(detail="Игрок обновлён", snapshot=state)


@router.delete("/players/{player_id}")
async def delete_player(request: Request, player_id: int) -> ActionResponse:
    state = await manager(request).delete_player(player_id)
    return ActionResponse(detail="Игрок удалён", snapshot=state)


# --------------------------------------------------------------------------- #
# Настройки / турнир
# --------------------------------------------------------------------------- #
class SettingsUpdate(BaseModel):
    name: str | None = None
    start_stack: int | None = None
    start_players: int | None = None
    buyin: float | None = None
    break_every: int | None = None
    # None трактуется как «как стартовый стек»
    rebuy_chips: int | None = None
    addon_chips: int | None = None


@router.post("/settings")
async def update_settings(request: Request, payload: SettingsUpdate) -> ActionResponse:



    # exclude_unset: отличаем «поле не передано» от «передано null»
    values = payload.model_dump(exclude_unset=True)
    state = await manager(request).update_settings(values)
    return ActionResponse(detail="Настройки сохранены", snapshot=state)


class ResetPayload(BaseModel):
    clear_players: bool = True


@router.post("/tournament/reset")
async def reset_tournament(request: Request, payload: ResetPayload | None = None) -> ActionResponse:
    clear = payload.clear_players if payload else True
    state = await manager(request).reset_tournament(clear_players=clear)
    return ActionResponse(detail="Турнир сброшен", snapshot=state)


# --------------------------------------------------------------------------- #
# Счётчики турнира: количество игроков и ребаи (вручную, без рассадки)
# --------------------------------------------------------------------------- #
class PlayersCountPayload(BaseModel):
    count: int


@router.post("/players-count")
async def set_players_count(request: Request, payload: PlayersCountPayload) -> ActionResponse:
    state = await manager(request).set_players_count(payload.count)
    return ActionResponse(detail="Количество игроков обновлено", snapshot=state)


@router.post("/players-start")
async def set_players_start(request: Request, payload: PlayersCountPayload) -> ActionResponse:
    """Изначальное число игроков: база для фишек в игре и фонда."""
    state = await manager(request).set_players_start(payload.count)
    return ActionResponse(detail="Изначальное число игроков задано", snapshot=state)


@router.post("/players-left")
async def set_players_left(request: Request, payload: PlayersCountPayload) -> ActionResponse:
    """Сколько игроков осталось в игре (на фишки НЕ влияет)."""
    try:
        state = await manager(request).set_players_left(payload.count)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ActionResponse(detail="Оставшиеся игроки обновлены", snapshot=state)


class RebuysPayload(BaseModel):
    delta: int | None = None
    value: int | None = None


@router.post("/rebuys")
async def update_rebuys(request: Request, payload: RebuysPayload) -> ActionResponse:
    mgr = manager(request)
    if payload.value is not None:
        state = await mgr.set_rebuys(payload.value)
    else:
        state = await mgr.adjust_rebuys(payload.delta or 0)
    return ActionResponse(detail="Ребаи обновлены", snapshot=state)


@router.post("/addons")
async def update_addons(request: Request, payload: RebuysPayload) -> ActionResponse:
    mgr = manager(request)
    if payload.value is not None:
        state = await mgr.set_addons(payload.value)
    else:
        state = await mgr.adjust_addons(payload.delta or 0)
    return ActionResponse(detail="Аддоны обновлены", snapshot=state)


# Допустимые ранги и масти — валидируем на сервере, а не только в интерфейсе
RANKS = {"2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"}
SUITS = {"s", "h", "d", "c"}


class BonusHandPayload(BaseModel):
    rank1: str
    suit1: str
    rank2: str
    suit2: str
    enabled: bool = True


@router.post("/bonus-hand")
async def set_bonus_hand(request: Request, payload: BonusHandPayload) -> ActionResponse:
    """Задать бонусную руку дня (две карты). На фишки и фонд не влияет."""
    r1, s1 = payload.rank1.upper(), payload.suit1.lower()
    r2, s2 = payload.rank2.upper(), payload.suit2.lower()
    if r1 not in RANKS or r2 not in RANKS:
        raise HTTPException(status_code=400, detail="Недопустимый ранг карты")
    if s1 not in SUITS or s2 not in SUITS:
        raise HTTPException(status_code=400, detail="Недопустимая масть карты")
    state = await manager(request).set_bonus_hand(r1, s1, r2, s2, payload.enabled)
    return ActionResponse(detail="Бонусная рука обновлена", snapshot=state)


@router.post("/bonus-hand/clear")
async def clear_bonus_hand(request: Request) -> ActionResponse:
    """Убрать бонусную руку с табло."""
    state = await manager(request).clear_bonus_hand()
    return ActionResponse(detail="Бонусная рука скрыта", snapshot=state)


# --------------------------------------------------------------------------- #
# Пользовательские пресеты структуры (сохраняются между сессиями)
# --------------------------------------------------------------------------- #
@router.get("/user-presets")
async def list_user_presets(request: Request) -> list[dict]:
    return await manager(request).list_presets()


class SavePresetPayload(BaseModel):
    name: str


@router.post("/user-presets")
async def save_user_preset(request: Request, payload: SavePresetPayload) -> ActionResponse:
    try:
        state = await manager(request).save_current_as_preset(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ActionResponse(detail="Пресет сохранён", snapshot=state)


@router.post("/user-presets/{preset_id}/apply")
async def apply_user_preset(request: Request, preset_id: int) -> ActionResponse:
    try:
        state = await manager(request).apply_user_preset(preset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ActionResponse(detail="Пресет применён", snapshot=state)


@router.delete("/user-presets/{preset_id}")
async def delete_user_preset(request: Request, preset_id: int) -> ActionResponse:
    try:
        state = await manager(request).delete_user_preset(preset_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ActionResponse(detail="Пресет удалён", snapshot=state)
