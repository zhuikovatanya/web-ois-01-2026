import logging

from app.models import Registration
from tests.conftest import in_days


def test_unknown_and_wrong_password_have_same_error(client_for, world, caplog):
    client = client_for()
    errors = []
    with caplog.at_level(logging.WARNING, logger="app.auth"):
        for email in (world["anna"].email, "unknown@test.local"):
            response = client.post("/api/auth/login", json={"email": email, "password": "no-such-password"})
            assert response.status_code == 401
            errors.append(response.json())
    assert errors[0] == errors[1]
    records = [r for r in caplog.records if getattr(r, "action", "") == "login_rejected"]
    assert [(r.levelno, r.email) for r in records] == [
        (logging.WARNING, world["anna"].email), (logging.WARNING, "unknown@test.local"),
    ]
    assert "no-such-password" not in caplog.text


def test_logout_invalidates_server_side_session(client_for, world):
    client = client_for(world["anna"])
    cookie = client.cookies.get("session")
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"cookie": f"session={cookie}"}).status_code == 401


def test_my_registrations_only_active_own_and_ordered(client_for, session, world, make_event):
    def event(day):
        return make_event(starts_at=in_days(day, 18), ends_at=in_days(day, 20))
    late, early, cancelled, foreign = [event(i) for i in (4, 1, 2, 3)]
    def reg(e, person, status="active"):
        return Registration(user_id=world[person].id, event_id=e.id, status=status)
    session.add_all([reg(late, "anna"), reg(cancelled, "anna", "cancelled"),
                     reg(foreign, "boris"), reg(early, "anna")])
    session.flush()
    response = client_for(world["anna"]).get("/api/me/registrations")
    assert response.status_code == 200
    assert [r["event_id"] for r in response.json()] == [early.id, late.id]
