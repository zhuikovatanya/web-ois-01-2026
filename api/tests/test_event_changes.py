from datetime import datetime

import pytest
from sqlalchemy import func, select

from app.models import Registration
from tests.conftest import in_days


def test_patch_refuses_room_overlap(client_for, world, make_event):
    event = make_event()
    make_event(title="Кинопоказ", starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    client = client_for(world["irina"])
    url = f"/api/events/{event.id}"
    response = client.patch(url, json={
        "starts_at": in_days(2, 19).isoformat(), "ends_at": in_days(2, 21).isoformat(),
    })
    assert response.status_code == 409
    assert "Кинопоказ" in response.json()["detail"]
    assert datetime.fromisoformat(client.get(url).json()["starts_at"]) == in_days(1, 18)


def test_patch_may_overlap_its_previous_slot(client_for, world, make_event):
    event = make_event()
    start, end = in_days(1, 19), in_days(1, 21)
    response = client_for(world["irina"]).patch(f"/api/events/{event.id}", json={
        "starts_at": start.isoformat(), "ends_at": end.isoformat(),
    })
    assert response.status_code == 200
    assert datetime.fromisoformat(response.json()["starts_at"]) == start
    assert datetime.fromisoformat(response.json()["ends_at"]) == end


def test_patch_capacity_cannot_exceed_room(client_for, world, make_event):
    event = make_event()
    client = client_for(world["irina"])
    url = f"/api/events/{event.id}"
    response = client.patch(url, json={"capacity": world["small"].capacity + 1})
    assert response.status_code == 409
    assert "вмещает 2" in response.json()["detail"]
    assert client.get(url).json()["capacity"] == 2


def test_patch_end_must_be_after_unchanged_start(client_for, world, make_event):
    event = make_event()
    client = client_for(world["irina"])
    url = f"/api/events/{event.id}"
    response = client.patch(url, json={"ends_at": event.starts_at.isoformat()})
    assert response.status_code == 422
    assert datetime.fromisoformat(client.get(url).json()["ends_at"]) == in_days(1, 20)


@pytest.mark.parametrize(("who", "code"), [(None, 401), ("anna", 403), ("gleb", 403), ("admin", 200)])
def test_patch_checks_club_rights(client_for, world, make_event, who, code):
    event = make_event()
    client = client_for(world[who] if who else None)
    url = f"/api/events/{event.id}"
    response = client.patch(url, json={"title": "Новая тема"})
    assert response.status_code == code
    assert client.get(url).json()["title"] == ("Новая тема" if code == 200 else "Лекция")


@pytest.mark.parametrize(("who", "code"), [
    (None, 401), ("anna", 403), ("gleb", 403), ("irina", 204), ("admin", 204),
])
def test_delete_preserves_other_clubs_and_cascades(client_for, session, world, make_event, who, code):
    target = make_event()
    untouched = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    session.add_all([Registration(event_id=e.id, user_id=world["anna"].id) for e in (target, untouched)])
    session.flush()
    target_id = target.id
    other_id = untouched.id
    client = client_for(world[who] if who else None)
    response = client.delete(f"/api/events/{target_id}")
    assert response.status_code == code
    assert client.get(f"/api/events/{target_id}").status_code == (404 if code == 204 else 200)
    count = select(func.count()).select_from(Registration)
    assert session.scalar(count.where(Registration.event_id == target_id)) == (0 if code == 204 else 1)
    assert session.scalar(count.where(Registration.event_id == other_id)) == 1
