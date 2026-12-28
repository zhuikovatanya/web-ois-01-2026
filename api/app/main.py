import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.live import hub
from app.logs import RequestLogMiddleware, setup_logging
from app.routers import auth, registrations, catalog, events, me, system, live
from app.admin import setup_admin
from app.settings import settings
from app.errors import Conflict, DomainError, Forbidden, Invalid, NotFound
from app.notifier import LogNotifier
from app.outbox import run_outbox

setup_logging(settings)

HTTP_STATUS = {
    NotFound: status.HTTP_404_NOT_FOUND,
    Forbidden: status.HTTP_403_FORBIDDEN,
    Conflict: status.HTTP_409_CONFLICT,
    Invalid: status.HTTP_422_UNPROCESSABLE_CONTENT
}

TAGS = [
    {"name": "Мероприятия", "description": "Афиша: создание, просмотр, изменение и удаление."},
    {"name": "Записи", "description": "Запись студентов на мероприятия."},
    {"name": "Вход", "description": "Регистрация, вход и выход. Сессия хранится в cookie `session`."},
    {"name": "Реальное время", "description": "Потоки Server-Sent Events."},
    {"name": "Справочники", "description": "Клубы и аудитории."},
    {"name": "Служебное", "description": "Проверка, что сервис жив."},
]

async def domain_error(requset: Request, exc: DomainError) -> JSONResponse:
    code = next(code for kind, code in HTTP_STATUS.items() if isinstance(exc, kind))
    return JSONResponse({ "detail": exc.detail }, status_code=code)

@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [asyncio.create_task(hub.listen()), asyncio.create_task(run_outbox(LogNotifier()))]
    yield
    for task in tasks:
        task.cancel()

app = FastAPI(
    lifespan=lifespan,
    title="WEB-ОИС API",
    description="API студенческой афиши мероприятий. Бизнес-правила BR-1…BR-10 — в docs/tz.md.",
    version="0.6.0",
    openapi_tags=TAGS,
)

app.add_exception_handler(DomainError, domain_error)
app.add_middleware(RequestLogMiddleware)

app.include_router(system.router)
app.include_router(catalog.router)
app.include_router(events.router)
app.include_router(auth.router)
app.include_router(registrations.router)
app.include_router(me.router)
app.include_router(live.router)

setup_admin(app)