"""HTML-страницы: табло, панель управления и редирект с корня."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from ..config import TEMPLATES_DIR
from ..presets import preset_list

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    """Корень — небольшой лендинг со ссылками на табло и админку."""
    return templates.TemplateResponse(
        request=request, name="index.html", context={}
    )


@router.get("/display", response_class=HTMLResponse)
async def display(request: Request) -> HTMLResponse:
    """Табло для проектора/ТВ — только отображение, без управления."""
    return templates.TemplateResponse(
        request=request, name="display.html", context={}
    )


@router.get("/audio", response_class=HTMLResponse)
async def audio(request: Request) -> HTMLResponse:
    """Страница прослушивания звуков: выбрать вариант отсчёта и смены уровня."""
    return templates.TemplateResponse(
        request=request, name="audio.html", context={}
    )


@router.get("/admin", response_class=HTMLResponse)
async def admin(request: Request) -> HTMLResponse:
    """Панель управления турниром (телефон/ноутбук)."""
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={"presets": preset_list()},
    )
