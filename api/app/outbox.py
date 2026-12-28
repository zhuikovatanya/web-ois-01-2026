import asyncio
import logging
from datetime import datetime, timedelta, timezone
from time import monotonic

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.notifier import Notifier
from app.repositories import OutboxRepository

logger = logging.getLogger("app.outbox")

BATCH = 20
MAX_ATTEMPTS = 5
INTERVAL = 2.0

def deliver_pending(session: Session, notifier: Notifier, *, skip_locked: bool = True) -> int:
    delivered = 0
    for message in OutboxRepository(session).take_pending(BATCH, MAX_ATTEMPTS, skip_locked=skip_locked):
        message.attempts += 1
        try:
            notifier.send(message.id, message.recipient, message.subject, message.body)
        except Exception as exc:
            message.last_error = f"{type(exc).__name__}: {exc}"[:500]
            logger.warning("Не доставлено сообщение %s (попытка %s): %s", message.id, message.attempts, exc,
                           extra={"action": "notify_failed", "message_id": message.id})
        else:
            message.last_error = None
            message.sent_at = datetime.now(timezone.utc)
            delivered += 1
    session.commit()
    return delivered

def deliver_once(notifier: Notifier) -> int:
    with SessionLocal() as session:
        return deliver_pending(session, notifier)


def purge_old_deliveries(now: datetime | None = None) -> int:
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=30)
    with SessionLocal.begin() as session:
        return OutboxRepository(session).purge_delivered(cutoff)


async def run_outbox(notifier: Notifier) -> None:
    next_cleanup = 0.0
    while True:
        try:
            await asyncio.to_thread(deliver_once, notifier)
            if monotonic() >= next_cleanup:
                await asyncio.to_thread(purge_old_deliveries)
                next_cleanup = monotonic() + 3600
        except Exception:
            logger.exception("Сбой цикла доставки, повтор через %s с", INTERVAL)
        await asyncio.sleep(INTERVAL)

