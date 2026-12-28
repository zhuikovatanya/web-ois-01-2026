import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.logs import RequestLogMiddleware, setup_logging
from app.models import Registration
from app.settings import Settings
from tests.conftest import in_days


@pytest.mark.parametrize("reason", ["already_registered", "not_published", "started", "full", "not_found"])
def test_failed_registration_logs_reason(client_for, session, make_event, world, caplog, reason):
    fields = {}
    if reason == "not_published":
        fields["status"] = "pending"
    if reason == "started":
        fields.update(starts_at=in_days(-1, 18), ends_at=in_days(-1, 20))
    event = make_event(capacity=1, **fields)
    if reason in ("already_registered", "full"):
        person = "anna" if reason == "already_registered" else "boris"
        session.add(Registration(event_id=event.id, user_id=world[person].id))
        session.flush()
    requested = event.id if reason != "not_found" else -1
    client = client_for(world["anna"])
    with caplog.at_level(logging.INFO, logger="app.registrations"):
        response = client.post(f"/api/events/{requested}/registrations")
    assert response.status_code == (404 if reason == "not_found" else 409)
    records = [r for r in caplog.records if getattr(r, "action", "") == "register_rejected"]
    assert [(r.reason, r.event_id, r.user_id) for r in records] == [(reason, requested, world["anna"].id)]
    assert records[0].event_title == (None if reason == "not_found" else event.title)


def test_internal_error_has_request_id_and_trace_only_in_log(caplog):
    app = FastAPI()
    app.add_middleware(RequestLogMiddleware)

    @app.get("/fail")
    def fail():
        raise ValueError("деталь для журнала")

    with caplog.at_level(logging.ERROR, logger="app.access"):
        response = TestClient(app, raise_server_exceptions=False).get("/fail", headers={"X-Request-ID": "req-907"})
    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "req-907"
    assert response.json() == {"detail": "Внутренняя ошибка сервера"}
    [record] = [r for r in caplog.records if r.name == "app.access" and r.levelno == logging.ERROR]
    assert record.request_id == "req-907"
    assert record.exc_info[0] is ValueError
    assert "деталь для журнала" in caplog.text


def test_json_output_contains_required_fields(monkeypatch, capsys):
    monkeypatch.setenv("LOG_FORMAT", "json")
    root = logging.getLogger()
    old_handlers, old_level = root.handlers[:], root.level
    access_level = logging.getLogger("uvicorn.access").level
    try:
        setup_logging(Settings())
        log = logging.getLogger("app.example")
        log.info("первая строка")
        log.warning("вторая строка")
        rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        assert [(r["level"], r["request_id"], r["message"]) for r in rows] == [
            ("INFO", "-", "первая строка"), ("WARNING", "-", "вторая строка"),
        ]
    finally:
        root.handlers[:] = old_handlers
        root.setLevel(old_level)
        logging.getLogger("uvicorn.access").setLevel(access_level)
