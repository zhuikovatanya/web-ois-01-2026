from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from starlette.testclient import TestClient

from app.db import engine, get_session
from app.main import app
from app.security import hash_password
from app.models import User, Club, Event, Room

TEST_DB = make_url(engine.url)

PASSWORD = "test-password-123"
PASSWORD_HASH = hash_password(PASSWORD)

@pytest.fixture(scope="session")
def database():
    if not TEST_DB.database or not TEST_DB.database.endswith("_test"):
        raise RuntimeError(f"База {TEST_DB.database!r} не тестовая. Запускаем через make test")
    server = create_engine(TEST_DB.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": TEST_DB.database})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DB.database}"'))
    server.dispose()

    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))

    command.upgrade(Config("alembic.ini"), "head")
    yield
    engine.dispose()

@pytest.fixture
def session(database):
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    yield db
    db.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def client_for(session):
    app.dependency_overrides[get_session] = lambda: session

    def make(user: User | None = None) -> TestClient:
        client = TestClient(app, base_url="https://testserver")
        if user is not None:
            response = client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
            assert response.status_code == 200, response.text
        return client

    yield make
    app.dependency_overrides.clear()

@pytest.fixture
def world(session):
    def person(name: str, role: str = "student") -> User:
        return User(email=f"{name}@test.local", full_name=name.title(), role=role, password_hash=PASSWORD_HASH)

    it, chess = Club(name="IT", slug="it"), Club(name="Шахматы", slug="chess")
    small, big = Room(name="Малая", building="А", capacity=2), Room(name="Большая", building="А", capacity=100)
    people = {
        "admin": person("admin", "admin"),
        "irina": person("irina", "organizer"),
        "gleb": person("gleb", "organizer"),
        "anna": person("anna"),
        "boris": person("boris"),
        "vera": person("vera"),
    }
    people["irina"].clubs = [it]
    people["gleb"].clubs = [chess]
    session.add_all([it, chess, small, big, *people.values()])
    session.flush()
    return {"it": it, "chess": chess, "small": small, "big": big, **people}

def in_days(days: int, hour: int) -> datetime:
    tomsk = timezone(timedelta(hours=7))
    day = datetime.now(tomsk).date() + timedelta(days=days)
    return datetime(day.year, day.month, day.day, hour, tzinfo=tomsk)

@pytest.fixture
def make_event(session, world):
    def make(**fields) -> Event:
        values = {
                     "club": world["it"], "room": world["small"], "author": world["irina"],
                     "title": "Лекция", "starts_at": in_days(1, 18), "ends_at": in_days(1, 20),
                     "capacity": 2, "status": "published",
                 } | fields
        event = Event(**values)
        session.add(event)
        session.flush()
        return event

    return make
