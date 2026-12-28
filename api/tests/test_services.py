import pytest

from app.errors import Conflict, Forbidden, NotFound
from app.models import Event
from app.services.events import EventService
from app.services.registrations import RegistrationService
from app.uow import UnitOfWork
from tests.conftest import in_days


@pytest.fixture
def uow(session):
    return UnitOfWork(session)


def fields(world, **changes) -> dict:
    return {
        "club_id": world["it"].id, "room_id": world["small"].id, "title": "Семинар", "description": "",
        "starts_at": in_days(2, 18), "ends_at": in_days(2, 20), "capacity": 2,
    } | changes


def test_room_capacity(uow, world):
    with pytest.raises(Conflict, match="вмещает 2 человек"):
        EventService(uow).check_rules(fields(world, capacity=3))


def test_room_overlap(uow, world, make_event):
    make_event(title="Занято", starts_at=in_days(2, 19), ends_at=in_days(2, 21))
    with pytest.raises(Conflict, match="занята: Занято"):
        EventService(uow).check_rules(fields(world))


def test_event_does_not_overlap_itself(uow, world, make_event):
    event = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    EventService(uow).check_rules(fields(world), event_id=event.id)  # без ошибки


def test_foreign_club_is_forbidden(uow, world):
    with pytest.raises(Forbidden, match="не организатор клуба «IT»"):
        EventService(uow).create(world["gleb"], fields(world))


def test_hidden_event_is_not_found(uow, world, make_event):
    event = make_event(status="pending")
    with pytest.raises(NotFound):
        EventService(uow).get_visible(world["anna"], event.id)
    assert EventService(uow).get_visible(world["irina"], event.id).id == event.id


def test_register_twice(uow, world, make_event):
    event = make_event()
    service = RegistrationService(uow)
    service.register(world["anna"], event.id)
    with pytest.raises(Conflict, match="уже записаны"):
        service.register(world["anna"], event.id)


def test_constraint_becomes_conflict(uow, world, make_event):
    make_event(starts_at=in_days(2, 19), ends_at=in_days(2, 21))
    uow.events.add(Event(**fields(world), author=world["irina"]))  # мимо check_rules
    with pytest.raises(Conflict, match="только что заняли"):
        uow.commit()



@pytest.mark.parametrize("target", ["published", "rejected"])
def test_moderation(uow, make_event, target):
    event = make_event(status="pending")
    EventService(uow).moderate(event.id, target)
    uow.session.refresh(event)
    assert event.status == target


@pytest.mark.parametrize("state,target", [
    ("published", "published"), ("published", "rejected"), ("rejected", "published"),
    ("pending", "cancelled"), ("pending", "pending"),
])
def test_moderation_wrong_transition(uow, make_event, state, target):
    event = make_event(status=state)
    with pytest.raises(Conflict, match="модерации"):
        EventService(uow).moderate(event.id, target)
    assert event.status == state


def test_moderation_unknown(uow):
    with pytest.raises(NotFound):
        EventService(uow).moderate(-1, "published")


@pytest.mark.parametrize("offset", [-1, 0, 1], ids=["before", "at", "after"])
@pytest.mark.parametrize("operation", ["register", "cancel", "publish"])
def test_start_boundary(uow, world, make_event, offset, operation):
    from datetime import timedelta

    event = make_event(status="pending" if operation == "publish" else "published")
    clock = lambda: event.starts_at + timedelta(minutes=offset)
    registrations = RegistrationService(uow, now=clock)
    student = world["anna"]
    if operation == "cancel":
        RegistrationService(uow, now=lambda: event.starts_at - timedelta(days=1)).register(student, event.id)
        action = lambda: registrations.cancel(student, event.id)
    elif operation == "register":
        action = lambda: registrations.register(student, event.id)
    else:
        action = lambda: EventService(uow, now=clock).moderate(event.id, "published")

    if offset >= 0:
        with pytest.raises(Conflict, match="уже началось"):
            action()
    else:
        action()
    if operation == "publish":
        assert event.status == ("published" if offset < 0 else "pending")
    else:
        assert uow.registrations.is_registered(event.id, student.id) == (
            offset < 0 if operation == "register" else offset >= 0
        )


def test_reject_after_start_is_allowed(uow, make_event):
    event = make_event(status="pending")
    EventService(uow, now=lambda: event.starts_at).moderate(event.id, "rejected")
    assert event.status == "rejected"


def test_public_registration_creates_student_and_rejects_duplicate(client_for):
    client = client_for()
    payload = {"email": "new.person@example.org", "full_name": "Новый студент",
               "password": "a very long test password"}
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201
    assert response.json()["role"] == "student"
    duplicate = client.post("/api/auth/register", json=payload | {"email": "NEW.person@example.org"})
    assert duplicate.status_code == 409
    assert "уже зарегистрирован" in duplicate.json()["detail"]


def test_mixed_admin_selection_publishes_only_eligible(world, make_event, session, monkeypatch, caplog):
    from contextlib import nullcontext
    import logging
    from starlette.testclient import TestClient
    from app import admin
    from app.main import app
    from tests.conftest import PASSWORD

    old = make_event(status="pending", starts_at=in_days(-2, 14), ends_at=in_days(-2, 16))
    ready = make_event(status="pending")
    monkeypatch.setattr(admin, "SessionLocal", lambda: nullcontext(session))
    with caplog.at_level(logging.INFO, logger="sqladmin.audit"):
        client = TestClient(app, base_url="https://testserver")
        login = client.post("/admin/login", data={"username": world["admin"].email,
                                                 "password": PASSWORD},
                            follow_redirects=False)
        assert login.is_redirect
        result = client.get("/admin/event/action/publish", params={"pks": f"{old.id},{ready.id}"},
                            follow_redirects=False)
        assert result.status_code == 302, result.text
    session.refresh(old)
    session.refresh(ready)
    assert (old.status, ready.status) == ("pending", "published")
    assert f"action=published identity=event pk={ready.id} user_id={world['admin'].id}" in caplog.text
    assert f"action=published identity=event pk={old.id} " not in caplog.text
