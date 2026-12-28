from datetime import datetime
from dataclasses import dataclass

from app.models import Club, Room, Event


@dataclass
class FakeCatalogRepository:
    clubs: list[Club]
    rooms: list[Room]

    def club(self, club_id: int) -> Club | None:
        return next((c for c in self.clubs if c.id == club_id), None)

    def room(self, room_id: int) -> Room | None:
        return next((r for r in self.rooms if r.id == room_id), None)


@dataclass
class FakeEventRepository:
    events: list[Event]

    def find_overlapping(self, room_id: int, starts_at: datetime, ends_at: datetime,
                         exclude_id: int | None = None) -> Event | None:
        return next((e for e in self.events
                     if e.room_id == room_id and e.status in {"pending", "published"}
                     and e.id != exclude_id and e.starts_at < ends_at and e.ends_at > starts_at), None)


@dataclass
class RuleUnit:
    catalog: FakeCatalogRepository
    events: FakeEventRepository
