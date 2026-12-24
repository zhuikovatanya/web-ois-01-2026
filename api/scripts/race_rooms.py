"""Гонка за аудиторию: три запроса одновременно создают мероприятия в одной аудитории на одно время.

Запуск при работающем API:
    python scripts/race_rooms.py http://localhost:8000
"""

import sys
import threading
from datetime import datetime, timedelta, timezone

import httpx

API_URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
TOMSK = timezone(timedelta(hours=7))
ROOM_ID = 3  # Коворкинг
CLUB_ID = 1  # IT-клуб
REQUESTS = 3

start = datetime(2027, 3, 15, 18, 0, tzinfo=TOMSK)
payload_base = {
    "club_id": CLUB_ID,
    "room_id": ROOM_ID,
    "starts_at": start.isoformat(),
    "ends_at": (start + timedelta(hours=2)).isoformat(),
    "capacity": 10,
}

results: list[tuple[int, str]] = []
barrier = threading.Barrier(REQUESTS)


def create(number: int) -> None:
    """Все потоки ждут друг друга на барьере и отправляют запрос почти одновременно."""
    payload = {**payload_base, "title": f"Гонка за аудиторию {number}"}
    with httpx.Client(base_url=API_URL, timeout=10) as client:
        barrier.wait()
        response = client.post("/api/events", json=payload)
    detail = response.json().get("detail", "") if response.status_code >= 400 else "создано"
    results.append((response.status_code, str(detail)))


threads = [threading.Thread(target=create, args=(n,)) for n in range(REQUESTS)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()

created = sum(1 for code, _ in results if code == 201)
print(f"Создано мероприятий: {created} из {REQUESTS}")
for code, text in sorted(results):
    print(f"{code}: {text}")
