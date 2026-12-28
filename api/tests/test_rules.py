from datetime import datetime, timedelta, timezone

import pytest

from app.errors import Conflict
from app.models import Club, Event, Room
from app.services.events import EventService
from tests.fakes import FakeCatalogRepository, FakeEventRepository, RuleUnit

START = datetime(2099, 6, 1, 9, tzinfo=timezone.utc)


def service(status="pending"):
    room = Room(id=1, name="Малая", capacity=2)
    club = Club(id=1, name="ИТ")
    event = Event(id=1, room_id=1, title="Занято", status=status,
                  starts_at=START, ends_at=START + timedelta(hours=2))
    return EventService(RuleUnit(FakeCatalogRepository([club], [room]), FakeEventRepository([event])))


def fields(**changes):
    return dict(room_id=1, club_id=1, capacity=2, starts_at=START, ends_at=START + timedelta(hours=1)) | changes


def test_room_capacity():
    with pytest.raises(Conflict, match="вмещает 2"):
        service().check_rules(fields(capacity=3))


def test_room_overlap():
    with pytest.raises(Conflict, match="занята: Занято"):
        service().check_rules(fields())


def test_adjacent_interval_and_current_event():
    assert service().check_rules(fields(starts_at=START + timedelta(hours=2),
                                        ends_at=START + timedelta(hours=3))).id == 1
    assert service().check_rules(fields(), event_id=1).id == 1


@pytest.mark.parametrize("status", ["cancelled", "rejected"])
def test_inactive_event_does_not_block(status):
    assert service(status).check_rules(fields()).id == 1
