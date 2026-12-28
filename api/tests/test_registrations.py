import logging

from tests.conftest import in_days


def register(client, event):
    return client.post(f"/api/events/{event.id}/registrations")


def test_register_and_free_seats(client_for, world, make_event):
    event = make_event(capacity=2)
    assert register(client_for(world["anna"]), event).status_code == 201
    assert client_for().get(f"/api/events/{event.id}").json()["free_seats"] == 1


def test_seat_limit(client_for, world, make_event):
    event = make_event(capacity=2)
    assert register(client_for(world["anna"]), event).status_code == 201
    assert register(client_for(world["boris"]), event).status_code == 201
    response = register(client_for(world["vera"]), event)
    assert response.status_code == 409
    assert response.json()["detail"] == "Свободных мест нет"


def test_only_once(client_for, world, make_event):
    event = make_event()
    anna = client_for(world["anna"])
    assert register(anna, event).status_code == 201
    response = register(anna, event)
    assert response.status_code == 409
    assert "уже записаны" in response.json()["detail"]


def test_only_published(client_for, world, make_event):
    event = make_event(status="pending")
    assert register(client_for(world["anna"]), event).status_code == 409


def test_not_after_start(client_for, world, make_event):
    event = make_event(starts_at=in_days(0, 0), ends_at=in_days(2, 0))
    assert register(client_for(world["anna"]), event).status_code == 409


def test_cancel_frees_seat_and_allows_again(client_for, world, make_event):
    event = make_event(capacity=1)
    anna = client_for(world["anna"])
    assert register(anna, event).status_code == 201
    assert anna.delete(f"/api/events/{event.id}/registrations/me").status_code == 204
    assert register(client_for(world["boris"]), event).status_code == 201
    assert anna.delete(f"/api/events/{event.id}/registrations/me").status_code == 404


def test_participants_only_for_own(client_for, world, make_event):
    event = make_event()
    register(client_for(world["anna"]), event)
    url = f"/api/events/{event.id}/registrations"
    assert client_for(world["anna"]).get(url).status_code == 403
    assert client_for(world["gleb"]).get(url).status_code == 403
    names = [row["full_name"] for row in client_for(world["irina"]).get(url).json()]
    assert names == ["Anna"]



def test_registration_is_logged(client_for, world, make_event, caplog):
    event = make_event()
    with caplog.at_level(logging.INFO, logger="app.registrations"):
        register(client_for(world["anna"]), event)
    record = next(r for r in caplog.records if getattr(r, "action", None) == "register")
    assert (record.event_id, record.user_id) == (event.id, world["anna"].id)
