import asyncio
import json
import logging
from dataclasses import dataclass, field

import psycopg
from sqlalchemy import select, func, make_url
from sqlalchemy.orm import Session

from app.db import DATABASE_URL
from app.models import FREE_SEATS, Event

CHANNEL = "seats"
logger= logging.getLogger("app.live")

LISTEN_DSN = make_url(DATABASE_URL).set(drivername="postgresql").render_as_string(hide_password=False)

def notify_seats(session: Session, event_id: int) -> None:
    free = session.scalar(select(FREE_SEATS).where(Event.id == event_id))
    payload = json.dumps({"event_id": event_id, "free_seats": free})
    session.execute(select(func.pg_notify(CHANNEL, payload)))

def seats_snapshot(session: Session) -> list[dict]:
    rows = session.execute(
        select(Event.id, FREE_SEATS, Event.capacity).where(Event.status == "published", Event.starts_at > func.now())
    ).all()
    return [{"event_id": event_id, "free_seats": max(0, free), "status": "published", "capacity": capacity}
            for event_id, free, capacity in rows]

@dataclass(eq=False)
class Subscription:
    queue: asyncio.Queue[str] = field(default_factory=lambda: asyncio.Queue(maxsize=100))
    dropped: bool = False


class SeatsHub:

    def __init__(self) -> None:
        self._subscriptions: set[Subscription] = set()

    @property
    def size(self) -> int:
        return len(self._subscriptions)

    def subscribe(self) -> Subscription:
        subscription = Subscription()
        self._subscriptions.add(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        self._subscriptions.discard(subscription)

    def publish(self, payload: str) -> None:
        for subscription in list(self._subscriptions):
            try:
                subscription.queue.put_nowait(payload)
            except asyncio.QueueFull:
                subscription.dropped = True
                self._subscriptions.discard(subscription)

    async def listen(self) -> None:
        """Одно соединение LISTEN на весь процесс. Оборвалось — через 2 секунды заново."""
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(LISTEN_DSN, autocommit=True) as conn:
                    await conn.execute(f"LISTEN {CHANNEL}")
                    logger.info("live: слушаю канал %s", CHANNEL)
                    async for notify in conn.notifies():
                        self.publish(notify.payload)
            except psycopg.OperationalError as exc:
                logger.warning("live: нет соединения с базой (%s), повтор через 2 с", exc)
                await asyncio.sleep(2)

hub = SeatsHub()

class ViewersHub:
    def __init__(self) -> None:
        self._queues: dict[int, set[asyncio.Queue[int]]] = {}

    def _broadcast(self, queues: set[asyncio.Queue[int]]) -> None:
        for queue in queues:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(len(queues))

    def subscribe(self, event_id: int) -> asyncio.Queue[int]:
        queue: asyncio.Queue[int] = asyncio.Queue(maxsize=1)
        queues = self._queues.setdefault(event_id, set())
        queues.add(queue)
        self._broadcast(queues)
        return queue

    def unsubscribe(self, event_id: int, queue: asyncio.Queue[int]) -> None:
        queues = self._queues[event_id]
        queues.discard(queue)
        if queues:
            self._broadcast(queues)
        else:
            del self._queues[event_id]


viewers = ViewersHub()
