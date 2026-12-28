import logging
from app.clock import Clock, utc_now

from app.auth import ensure_can_manage
from app.errors import Conflict, NotFound
from app.live import notify_seats
from app.models import Registration, User
from app.uow import UnitOfWork

logger = logging.getLogger("app.registrations")

class RegistrationService:
    def __init__(self, uow: UnitOfWork, now: Clock = utc_now) -> None:
        self.uow = uow
        self.now = now

    def register(self, user: User, event_id: int) -> Registration:
        event = self.uow.events.get(event_id, lock=True)
        if event is None:
            raise NotFound("Мероприятие не найдено")

        if event.status != "published":
            raise Conflict("Запись открыта только на опубликованные мероприятия")
        if event.starts_at <= self.now():
            raise Conflict("Мероприятие уже началось")

        if self.uow.registrations.is_registered(event_id, user.id):
            raise Conflict("Вы уже записаны на это мероприятие")
        if self.uow.registrations.count_active(event_id) >= event.capacity:
            logger.info("Нет мест: мероприятие %s, пользователь %s", event_id, user.id,
                        extra={"action": "register_rejected", "event_id": event_id, "user_id": user.id})
            raise Conflict("Свободных мест нет")

        registration = Registration(event_id=event_id, user_id=user.id)
        self.uow.registrations.add(registration)
        self.uow.flush()
        notify_seats(self.uow.session, event_id)
        self.uow.commit()
        logger.info("Запись: мероприятие %s, пользователь %s", event_id, user.id,
                    extra={"action": "register", "event_id": event_id, "user_id": user.id})
        return registration

    def cancel(self, user: User, event_id: int) -> None:
        registration = self.uow.registrations.find_active(event_id, user.id)
        if registration is None:
            raise NotFound("Вы не записаны на это мероприятие")
        if registration.event.starts_at <= self.now():
            raise Conflict("Мероприятие уже началось — отменить запись нельзя")
        registration.status = "cancelled"
        self.uow.flush()
        notify_seats(self.uow.session, event_id)
        self.uow.commit()
        logger.info("Отмена записи: мероприятие %s, пользователь %s", event_id, user.id,
                    extra={"action": "cancel", "event_id": event_id, "user_id": user.id})

    def participants(self, user: User, event_id: int) -> list[dict]:
        event = self.uow.events.get(event_id)
        if event is None:
            raise NotFound("Мероприятие не найдено")
        ensure_can_manage(user, event.club)
        return [
            {"user_id": u.id, "full_name": u.full_name, "email": u.email, "created_at": r.created_at}
            for r, u in self.uow.registrations.participants(event_id)
        ]

    def of_user(self, user: User) -> list[dict]:
        return [
            {
                "registration_id": registration_id,
                "event_id": event.id,
                "title": event.title,
                "starts_at": event.starts_at,
                "ends_at": event.ends_at,
                "club": event.club,
                "room": event.room,
            }
            for registration_id, event in self.uow.registrations.of_user(user.id)
        ]
