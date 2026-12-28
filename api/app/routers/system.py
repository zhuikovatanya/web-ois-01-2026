from datetime import datetime, timezone
from fastapi import APIRouter
from app.auth import CurrentUser
from app.db import SessionDep
from app.errors import Forbidden
from app.outbox import MAX_ATTEMPTS
from app.repositories import OutboxRepository

router = APIRouter(prefix="/api", tags=["Служебное"])


@router.get("/health", summary="Проверка работоспособности")
def health():
    return {"status": "ok"}

@router.get("/admin/outbox-stats", summary="Состояние очереди доставки")
def outbox_stats(user: CurrentUser, session: SessionDep):
    if user.role != "admin":
        raise Forbidden("Требуются права администратора")
    return OutboxRepository(session).stats(MAX_ATTEMPTS, datetime.now(timezone.utc))
