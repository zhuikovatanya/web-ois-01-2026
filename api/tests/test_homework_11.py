from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from app.models import OutboxMessage, Registration
from app.outbox import MAX_ATTEMPTS
from app.repositories import OutboxRepository
from tests.conftest import in_days


def messages(session, kind):
    return session.scalars(select(OutboxMessage).where(OutboxMessage.kind == kind)
                           .order_by(OutboxMessage.id)).all()


@pytest.mark.parametrize(("actor", "code"), [(None, 401), ("anna", 403), ("gleb", 403),
                                              ("admin", 200), ("irina", 200)])
def test_cancel_permissions(client_for, world, make_event, actor, code):
    e = make_event(status="pending")
    who = world[actor] if actor else None
    r = client_for(who).post(f"/api/events/{e.id}/cancel")
    assert r.status_code == code, r.text


def test_cancel_releases_room_and_notifies_only_active(client_for, world, session, make_event):
    e = make_event()
    session.add_all([Registration(event_id=e.id, user_id=world["anna"].id),
                     Registration(event_id=e.id, user_id=world["boris"].id, status="cancelled")])
    session.flush()
    org = client_for(world["irina"])
    url = f"/api/events/{e.id}/cancel"
    assert org.post(url).json()["status"] == "cancelled"
    assert org.post(url).status_code == 409
    assert [m.recipient for m in messages(session, "event_cancelled")] == [world["anna"].email]
    assert client_for(world["anna"]).get("/api/me/registrations").json() == []
    r = org.post("/api/events", json={"title": "Новая встреча", "club_id": e.club_id, "room_id": e.room_id,
                  "starts_at": e.starts_at.isoformat(), "ends_at": e.ends_at.isoformat(), "capacity": 1})
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("overrides", [{"status": "rejected"}, {"status": "cancelled"},
                                       {"starts_at": in_days(-1, 18), "ends_at": in_days(-1, 20)}])
def test_cancel_invalid_transition(client_for, world, make_event, overrides):
    e = make_event(**overrides)
    assert client_for(world["irina"]).post(f"/api/events/{e.id}/cancel").status_code == 409


def test_no_seats_once_only_club_organizers(client_for, world, make_event, session):
    e = make_event(capacity=2)
    url = f"/api/events/{e.id}/registrations"
    anna, boris = [client_for(world[n]) for n in ("anna", "boris")]
    assert anna.post(url).status_code == 201
    assert messages(session, "no_seats") == []
    assert boris.post(url).status_code == 201
    assert [m.recipient for m in messages(session, "no_seats")] == [world["irina"].email]
    assert anna.delete(url + "/me").status_code == 204
    assert anna.post(url).status_code == 201
    assert [m.recipient for m in messages(session, "no_seats")] == [world["irina"].email]


def test_outbox_stats_and_retention(client_for, world, session):
    now = datetime.now(timezone.utc)
    for name, created, sent, attempts in [
        ("pending", -4, None, 1), ("exhausted", -45, None, MAX_ATTEMPTS),
        ("old", -46, -31, 1), ("exact_cutoff", -46, -30, 1), ("new", -46, -1, 1),
    ]:
        session.add(OutboxMessage(kind="test", subject=name, recipient="person@example.test", body="",
                                  created_at=now + timedelta(days=created),
                                  sent_at=now + timedelta(days=sent) if sent is not None else None,
                                  attempts=attempts))
    session.flush()
    url = "/api/admin/outbox-stats"
    assert client_for().get(url).status_code == 401
    assert client_for(world["irina"]).get(url).status_code == 403
    result = client_for(world["admin"]).get(url).json()
    assert result["pending"] == result["exhausted"] == 1
    assert 45*86400 <= result["oldest_unsent_seconds"] < 45*86400+60
    assert OutboxRepository(session).purge_delivered(now - timedelta(days=30)) == 1
    assert {m.subject for m in messages(session, "test")} == {"pending", "exhausted", "exact_cutoff", "new"}


def test_empty_queue(client_for, world):
    assert client_for(world["admin"]).get("/api/admin/outbox-stats").json() == {
        "pending": 0, "exhausted": 0, "oldest_unsent_seconds": None}
