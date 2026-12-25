from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, AwareDatetime
from sqlalchemy import select

from app.auth import CurrentUser
from app.db import SessionDep
from app.models import Event, Registration, Room
from app.schemas import ErrorResponse

UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Не выполнен вход"}}


class MyRegistration(BaseModel):
    event_id: int
    title: str
    starts_at: AwareDatetime
    room: str


# Отмена своей записи: BR-5. Путь /me, потому что пользователь берётся из сессии.
events_router = APIRouter(prefix="/api/events", tags=["Записи"])

# Список своих записей.
me_router = APIRouter(prefix="/api/me", tags=["Записи"])


@events_router.delete(
    "/{event_id}/registrations/me",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **UNAUTHORIZED,
        404: {"model": ErrorResponse, "description": "Активной записи нет"},
        409: {"model": ErrorResponse, "description": "Мероприятие уже началось"},
    },
    summary="Отменить свою запись (BR-5)",
    description=(
        "Запись не удаляется: статус становится `cancelled`, место освобождается сразу. "
        "Отмена возможна до начала мероприятия."
    ),
)
def cancel_my_registration(event_id: int, user: CurrentUser, session: SessionDep):
    registration = session.scalar(
        select(Registration).where(
            Registration.event_id == event_id,
            Registration.user_id == user.id,
            Registration.status == "active",
        )
    )
    if registration is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активной записи нет")

    event = session.get(Event, event_id)
    if event.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_409_CONFLICT, "Мероприятие уже началось")

    registration.status = "cancelled"
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@me_router.get(
    "/registrations",
    response_model=list[MyRegistration],
    responses=UNAUTHORIZED,
    summary="Мои записи",
    description="Активные записи текущего пользователя по возрастанию времени начала. Один запрос к базе.",
)
def my_registrations(user: CurrentUser, session: SessionDep):
    rows = session.execute(
        select(Event.id, Event.title, Event.starts_at, Room.name)
        .join(Registration, Registration.event_id == Event.id)
        .join(Room, Room.id == Event.room_id)
        .where(Registration.user_id == user.id, Registration.status == "active")
        .order_by(Event.starts_at, Event.id)
    ).all()
    return [
        {"event_id": event_id, "title": title, "starts_at": starts_at, "room": room}
        for event_id, title, starts_at, room in rows
    ]
