"""Q2 integration tests: simultaneous booking requests (REQ-BOOK-16, REQ-BOOK-07).

Technique: concurrency testing. Several clients, each with its own session, are released at the
same instant by a threading.Barrier and all try to book overlapping slots on the same equipment.
FastAPI runs the sync route handlers in a thread pool, so the requests really do run in parallel.

A file-based SQLite database is used (not the in-memory one from conftest) because production uses
a file DB, where every request gets its own connection. The in-memory StaticPool shares a single
connection between threads, which would hide real database contention.

Each scenario is repeated several times because a race may only show up on some runs.
"""

from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.clock import FixedClock
from app.config import Settings
from app.main import create_app
from app.repositories.models import User
from tests.q2_integration.conftest import _PASSWORD_HASH, NOW, TEST_PASSWORD, USERS
from tests.q2_integration.helpers import at, booking_body

EQ = "EQ-00001"
CLIENTS = 8
ROUNDS = 5


@pytest.fixture
def file_app(tmp_path: Path) -> Iterator[FastAPI]:
    database_url = f"sqlite:///{(tmp_path / 'concurrency.db').as_posix()}"
    application = create_app(
        settings=Settings(database_url=database_url, secure_cookies=False, session_hours=8),
        clock=FixedClock(NOW),
    )
    with application.state.sessionmaker() as db:
        db.add_all(
            User(username=u, display_name=d, role=r, password_hash=_PASSWORD_HASH, is_active=True)
            for u, d, r in USERS
        )
        db.commit()
    yield application
    application.state.engine.dispose()


@pytest.fixture
def racers(file_app: FastAPI) -> Iterator[list[TestClient]]:
    """CLIENTS logged-in clients, alternating between two academics."""
    clients = []
    for i in range(CLIENTS):
        client = TestClient(file_app, raise_server_exceptions=False)
        username = "academic1" if i % 2 == 0 else "academic2"
        login = client.post("/api/auth/login", json={"username": username, "password": TEST_PASSWORD})
        assert login.status_code == 200, login.text
        clients.append(client)
    admin_client = TestClient(file_app)
    admin_client.post("/api/auth/login", json={"username": "admin1", "password": TEST_PASSWORD})
    created = admin_client.post(
        "/api/equipment", json={"equipment_id": EQ, "name": "Optical Microscope", "location": "Bio Lab 1"}
    )
    assert created.status_code == 201, created.text
    clients.append(admin_client)  # last element: admin, used only for setup and checking results
    yield clients
    for client in clients:
        client.close()


def race(clients: list[TestClient], slots: list[tuple[str, str]]) -> list[int]:
    """Release every client at once; client i books slots[i % len(slots)]. Returns status codes."""
    barrier = threading.Barrier(len(clients))

    def attempt(i: int) -> int:
        start, end = slots[i % len(slots)]
        barrier.wait()
        status: int = clients[i].post("/api/bookings", json=booking_body(EQ, start, end)).status_code
        return status

    with ThreadPoolExecutor(max_workers=len(clients)) as pool:
        return list(pool.map(attempt, range(len(clients))))


SCENARIOS = [
    ("IT-CC-01 identical slot", [(at(10), at(11))]),
    # Every pair must overlap, or two winners would be correct. All three share 10:30-10:45.
    ("IT-CC-02 overlapping slots", [(at(10), at(11)), (at(10, 30), at(11, 30)), (at(10, 15), at(10, 45))]),
]


@pytest.mark.parametrize("slots", [s[1] for s in SCENARIOS], ids=[s[0] for s in SCENARIOS])
def test_only_one_of_several_simultaneous_overlapping_bookings_succeeds(
    racers: list[TestClient], slots: list[tuple[str, str]]
) -> None:
    """REQ-BOOK-16: at most one booking is created; the others get 409, and nobody gets a 5xx."""
    *clients, admin = racers

    for round_no in range(ROUNDS):
        codes = race(clients, slots)

        counts = Counter(codes)
        assert counts[201] == 1, f"round {round_no}: expected exactly one 201, got {dict(counts)}"
        assert counts[409] == len(clients) - 1, f"round {round_no}: {dict(counts)}"

        stored = [
            b
            for b in admin.get("/api/bookings", params={"scope": "all"}).json()
            if b["status"] == "CONFIRMED"
        ]
        assert len(stored) == 1, f"round {round_no}: {len(stored)} CONFIRMED bookings saved"

        # Free the slot again for the next round.
        assert admin.post(f"/api/bookings/{stored[0]['id']}/cancel").status_code == 200


def test_it_cc_03_simultaneous_non_overlapping_bookings_all_succeed(racers: list[TestClient]) -> None:
    """REQ-BOOK-16 must not over-serialise: disjoint slots booked at the same moment all succeed."""
    *clients, admin = racers
    slots = [(at(10 + i), at(11 + i)) for i in range(len(clients))]

    codes = race(clients, slots)

    assert Counter(codes) == {201: len(clients)}
    assert len(admin.get("/api/bookings", params={"scope": "all"}).json()) == len(clients)
