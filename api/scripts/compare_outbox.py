"""Сравнение доставки 100 сообщений двумя потоками."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from time import perf_counter, sleep
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.models import OutboxMessage
from app.outbox import deliver_pending
from app.settings import settings


def measure(skip_locked: bool) -> dict:
    url = make_url(settings.database_url)
    if url.drivername != "postgresql+psycopg" or not (url.database or "").endswith("_test"):
        raise ValueError("Нужна отдельная PostgreSQL-база с именем на _test")
    schema = "bench_" + uuid4().hex
    owner = create_engine(url)
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    calls = Counter()
    lock, start = Lock(), Barrier(2)

    class Recorder:
        def send(self, message_id, recipient, subject, body):
            sleep(0.005)  # одинаковая задержка у обоих работников
            with lock:
                calls[message_id] += 1

    def worker():
        n = 0
        start.wait(timeout=15)
        with Session(engine) as session:
            while batch := deliver_pending(session, Recorder(), skip_locked=skip_locked):
                n += batch
        return n

    try:
        with owner.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        with engine.begin() as conn:
            OutboxMessage.__table__.create(conn)
            conn.execute(OutboxMessage.__table__.insert(), [
                dict(kind="test", subject="Тест", body="Тест", recipient=f"{i}@example.test")
                for i in range(100)])
        t0 = perf_counter()
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(worker) for _ in range(2)]
            workers = [job.result(timeout=60) for job in jobs]
        assert len(calls) == 100 and set(calls.values()) == {1}, calls
        return {"skip_locked": skip_locked, "workers": workers,
                "histogram": dict(Counter(calls.values())), "seconds": round(perf_counter()-t0, 3)}
    finally:
        engine.dispose()
        with owner.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        owner.dispose()


if __name__ == "__main__":
    for skip in [True, False]:
        print(measure(skip))
