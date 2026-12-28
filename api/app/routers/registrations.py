import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.auth import CurrentUser, ensure_can_manage
from app.db import SessionDep, violated_constraint
from app.models import Event, Registration, User
from app.schemas import ErrorResponse, Participant, RegistrationRead
from app.live import notify_seats

router = APIRouter(prefix="/api/events/{event_id}/registrations", tags=["Записи"])
logger = logging.getLogger("app.registrations")

UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Не выполнен вход"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Мероприятие не найдено"}}


def rejection(event_id: int, user_id: int, reason: str, detail: str, code: int = 409,
              *, title: str | None = None) -> HTTPException:
    title = "".join(c if c.isprintable() else " " for c in title) if title is not None else None
    logger.info(
        "Отказ записи: reason=%s event_id=%s user_id=%s title=%s", reason, event_id, user_id, title,
        extra={"action": "register_rejected", "reason": reason, "event_id": event_id, "user_id": user_id, "event_title": title},
    )
    return HTTPException(code, detail)


@router.post(
    "",
    response_model=RegistrationRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        **UNAUTHORIZED,
        **NOT_FOUND,
        409: {"model": ErrorResponse, "description": "Нет мест, уже записан или запись закрыта (BR-2, BR-3, BR-4)"},
    },
    summary="Записаться на мероприятие",
)
def register(event_id: int, user: CurrentUser, session: SessionDep):
    event = session.get(Event, event_id, with_for_update=True)
    if event is None:
        raise rejection(event_id, user.id, "not_found", "Мероприятие не найдено", 404)

    if event.status != "published":
        raise rejection(event_id, user.id, "not_published", "Запись открыта только на опубликованные мероприятия", title=event.title)
    if event.starts_at <= datetime.now(timezone.utc):
        raise rejection(event_id, user.id, "started", "Мероприятие уже началось", title=event.title)

    active = select(func.count()).select_from(Registration).where(
        Registration.event_id == event_id, Registration.status == "active"
    )
    if session.scalar(active.where(Registration.user_id == user.id)):
        raise rejection(event_id, user.id, "already_registered", "Вы уже записаны на это мероприятие", title=event.title)
    if session.scalar(active) >= event.capacity:
        raise rejection(event_id, user.id, "full", "Свободных мест нет", title=event.title)

    registration = Registration(event_id=event_id, user_id=user.id)
    session.add(registration)
    try:
        notify_seats(session, event_id)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if violated_constraint(exc) == "registrations_one_active":
            raise rejection(event_id, user.id, "already_registered", "Вы уже записаны на это мероприятие", title=event.title) from exc
        raise
    logger.info("Запись: мероприятие %s, пользователь %s", event_id, user.id,
                extra={"action": "register", "event_id": event_id, "user_id": user.id})
    return registration


@router.get(
    "",
    response_model=list[Participant],
    responses={
        **UNAUTHORIZED,
        **NOT_FOUND,
        403: {"model": ErrorResponse, "description": "Список видят только организаторы клуба и администратор (BR-10)"},
    },
    summary="Участники мероприятия",
)
def list_participants(event_id: int, user: CurrentUser, session: SessionDep):
    event = session.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    ensure_can_manage(user, event.club)

    rows = session.execute(
        select(Registration, User)
        .join(User, User.id == Registration.user_id)
        .where(Registration.event_id == event_id, Registration.status == "active")
        .order_by(Registration.created_at)
    ).all()
    return [
        {"user_id": u.id, "full_name": u.full_name, "email": u.email, "created_at": r.created_at}
        for r, u in rows
    ]

@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **UNAUTHORIZED,
        404: {"model": ErrorResponse, "description": "Активной записи нет"},
        409: {"model": ErrorResponse, "description": "Мероприятие уже началось (BR-5)"},
    },
    summary="Отменить свою запись",
)
def cancel_my_registration(event_id: int, user: CurrentUser, session: SessionDep):
    registration = session.scalars(
        select(Registration).where(
            Registration.event_id == event_id,
            Registration.user_id == user.id,
            Registration.status == "active",
            )
    ).first()
    if registration is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вы не записаны на это мероприятие")
    if registration.event.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_409_CONFLICT, "Мероприятие уже началось — отменить запись нельзя")
    registration.status = "cancelled"
    notify_seats(session, event_id)
    session.commit()
    logger.info("Отмена записи: мероприятие %s, пользователь %s", event_id, user.id,
                extra={"action": "cancel", "event_id": event_id, "user_id": user.id})
