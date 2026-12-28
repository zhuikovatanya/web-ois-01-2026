from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta, timezone
from typing import TYPE_CHECKING, Any

from app.domain_events import EventRescheduled, EventCancelled, SeatsChanged
from app.live import notify_cancelled, notify_seats

if TYPE_CHECKING:
    from app.uow import UnitOfWork

TOMSK = timezone(timedelta(hours=7))

def publish_seats(event: SeatsChanged, uow: UnitOfWork) -> None:
    notify_seats(uow.session, event.event_id)

def notify_participants_about_new_time(event: EventRescheduled, uow: UnitOfWork) -> None:
    meeting = uow.events.get(event.event_id)
    start, end = event.starts_at.astimezone(TOMSK), event.ends_at.astimezone(TOMSK)
    for _, user in uow.registrations.participants(event.event_id):
        uow.outbox.add(
            kind="event_rescheduled",
            recipient=user.email,
            subject=f"Мероприятие перенесено: {meeting.title}",
            body=(
                f"{user.full_name}, мероприятие «{meeting.title}» пройдёт {start:%d.%m %H:%M}–{end:%H:%M}, "
                f"аудитория «{meeting.room.name}». Если не получается прийти — отмените запись, "
                "место достанется другому."
            ),
        )

def cancel_registrations_and_notify(event: EventCancelled, uow: UnitOfWork) -> None:
    meeting = uow.events.get(event.event_id)
    for registration, user in uow.registrations.participants(event.event_id):
        uow.outbox.add(kind="event_cancelled", recipient=user.email,
                       subject=f"Мероприятие отменено: {meeting.title}",
                       body=f"{user.full_name}, мероприятие «{meeting.title}» отменено. Ваша запись закрыта.")
        registration.status = "cancelled"
    notify_cancelled(uow.session, event.event_id)


def notify_if_full(event: SeatsChanged, uow: UnitOfWork) -> None:
    meeting = uow.events.get(event.event_id)
    if (meeting is None or meeting.status != "published"
            or uow.registrations.count_active(meeting.id) != meeting.capacity):
        return
    if not uow.events.claim_full_notice(meeting.id):
        return
    for organizer in meeting.club.organizers:
        if organizer.role == "organizer" and organizer.is_active:
            uow.outbox.add(kind="no_seats", recipient=organizer.email,
                           subject=f"Мест не осталось: {meeting.title}",
                           body=f"На «{meeting.title}» в клубе «{meeting.club.name}» заняты все места.")


HANDLERS: dict[type, list[Callable[[Any, UnitOfWork], None]]] = {
    SeatsChanged: [publish_seats, notify_if_full],
    EventCancelled: [cancel_registrations_and_notify],
    EventRescheduled: [notify_participants_about_new_time]
}