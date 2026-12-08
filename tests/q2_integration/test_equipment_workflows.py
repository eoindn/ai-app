"""Q2 integration tests: end-to-end workflows that cross equipment, bookings, maintenance and reports.

REQ IDs: REQ-STAT-05, REQ-STAT-06, REQ-STAT-07, REQ-DATA-05, REQ-MAINT-05, REQ-MAINT-06,
REQ-REP-01, REQ-DATA-01, REQ-DATA-04.

Technique: scenario (use-case) testing of user journeys, state-transition testing on the
equipment lifecycle (SPEC 3.1), and fault injection to check atomicity (REQ-DATA-05).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NoReturn

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.clock import FixedClock
from app.config import Settings
from app.domain.enums import Role
from app.main import create_app
from app.repositories import bookings as bookings_repo
from app.repositories.models import User
from tests.q2_integration.conftest import _PASSWORD_HASH, NOW, TEST_PASSWORD
from tests.q2_integration.helpers import (
    at,
    book,
    change_status,
    equipment_status,
    schedule_task,
    user_id,
)

EQ = "EQ-00001"


@pytest.fixture
def equipment(make_equipment: Callable[[str], str]) -> str:
    return make_equipment(EQ)


def booking_state(client: TestClient, booking: dict[str, Any]) -> tuple[str, str | None]:
    stored = client.get(f"/api/bookings/{booking['id']}").json()
    return stored["status"], stored["cancel_reason"]


# ---------------------------------------------------------------- check-out / return journey


def test_it_wf_01_check_out_and_return_journey(
    equipment: str, academic: TestClient, tech: TestClient, clock: FixedClock
) -> None:
    """REQ-STAT-05 + REQ-STAT-07: book -> check out -> return, with every step in the history."""
    booking = book(academic, equipment, at(9), at(11))

    out = change_status(tech, equipment, "check_out", booking_id=booking["id"])
    assert out.status_code == 200, out.text
    assert out.json()["status"] == "BOOKED"

    clock.advance(timedelta(hours=1))
    back = change_status(tech, equipment, "return")
    assert back.status_code == 200, back.text
    assert back.json()["status"] == "AVAILABLE"

    history = tech.get(f"/api/equipment/{equipment}/history").json()
    assert [(h["event"], h["from_status"], h["to_status"]) for h in history] == [
        ("return", "BOOKED", "AVAILABLE"),  # newest first
        ("check_out", "AVAILABLE", "BOOKED"),
    ]
    assert {h["user_id"] for h in history} == {user_id(tech)}


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("future booking", 409),
        ("cancelled booking", 409),
        ("booking for other equipment", 409),
        ("unknown booking", 404),
    ],
    ids=[
        "IT-WF-02 booking not active yet",
        "IT-WF-03 booking cancelled",
        "IT-WF-04 booking is for other equipment",
        "IT-WF-05 booking does not exist",
    ],
)
def test_check_out_needs_an_active_booking_for_this_equipment(
    equipment: str,
    academic: TestClient,
    tech: TestClient,
    make_equipment: Callable[[str], str],
    scenario: str,
    expected: int,
) -> None:
    """REQ-STAT-05: a failed check-out leaves the equipment AVAILABLE with no history."""
    if scenario == "future booking":
        booking_id = book(academic, equipment, at(10), at(11))["id"]
    elif scenario == "cancelled booking":
        booking_id = book(academic, equipment, at(10), at(11))["id"]
        academic.post(f"/api/bookings/{booking_id}/cancel")
    elif scenario == "booking for other equipment":
        booking_id = book(academic, make_equipment("EQ-00002"), at(9), at(10))["id"]
    else:
        booking_id = 999

    response = change_status(tech, equipment, "check_out", booking_id=booking_id)

    assert response.status_code == expected, response.text
    assert equipment_status(tech, equipment) == "AVAILABLE"
    assert tech.get(f"/api/equipment/{equipment}/history").json() == []


@pytest.mark.parametrize(
    ("clock_at", "expected"),
    [((10, 45), 200), ((11, 0), 409)],
    ids=["IT-WF-15 one slot before the booking ends", "IT-WF-16 exactly when the booking ends"],
)
def test_check_out_window_closes_at_booking_end(
    equipment: str,
    academic: TestClient,
    tech: TestClient,
    clock: FixedClock,
    clock_at: tuple[int, int],
    expected: int,
) -> None:
    """REQ-STAT-05: active means start <= now < end, so at `end` the booking can no longer be checked out.

    BVA on the upper edge of the interval. Added because mutation analysis showed `now < end`
    could be changed to `now <= end` without any test failing.
    """
    booking = book(academic, equipment, at(10), at(11))
    clock.set(datetime(2026, 12, 1, *clock_at, tzinfo=UTC))

    response = change_status(tech, equipment, "check_out", booking_id=booking["id"])

    assert response.status_code == expected, response.text


# ---------------------------------------------------------------- out-of-service cascade


def test_it_wf_06_out_of_service_cancels_only_current_and_future_bookings(
    equipment: str,
    academic: TestClient,
    other_academic: TestClient,
    tech: TestClient,
    clock: FixedClock,
    make_equipment: Callable[[str], str],
) -> None:
    """REQ-STAT-06: CONFIRMED bookings for THIS equipment with end > now become CANCELLED."""
    finished = book(academic, equipment, at(9), at(9, 30))
    ongoing = book(academic, equipment, at(9, 30), at(10, 30))
    tomorrow = book(other_academic, equipment, at(10, day_offset=1), at(11, day_offset=1))
    user_cancelled = book(academic, equipment, at(14), at(15))
    academic.post(f"/api/bookings/{user_cancelled['id']}/cancel")
    elsewhere = book(academic, make_equipment("EQ-00002"), at(10), at(11))

    clock.set(datetime(2026, 12, 1, 9, 45, tzinfo=UTC))  # `finished` has ended, `ongoing` has not
    response = change_status(tech, equipment, "take_out_of_service", reason="Cracked housing")
    assert response.status_code == 200, response.text

    assert booking_state(tech, finished) == ("CONFIRMED", None)
    assert booking_state(tech, ongoing) == ("CANCELLED", "EQUIPMENT_OUT_OF_SERVICE")
    assert booking_state(tech, tomorrow) == ("CANCELLED", "EQUIPMENT_OUT_OF_SERVICE")
    assert booking_state(tech, user_cancelled) == ("CANCELLED", "USER_CANCELLED")
    assert booking_state(tech, elsewhere) == ("CONFIRMED", None)

    history = tech.get(f"/api/equipment/{equipment}/history").json()
    assert history[0]["event"] == "take_out_of_service"
    assert history[0]["reason"] == "Cracked housing"


def test_it_wf_07_out_of_service_is_atomic(
    equipment: str,
    academic: TestClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-DATA-05 + REQ-DATA-04: if cancelling bookings fails, the status change is rolled back too.

    Fault injection: the booking query used by the cascade is replaced with one that raises,
    after the status transition has already been applied in the same session.
    """
    booking = book(academic, equipment, at(10), at(11))

    def broken(*_: object, **__: object) -> NoReturn:
        raise RuntimeError("injected failure")

    # app/services/equipment.py calls bookings_repo.confirmed_ending_after(...) via the module.
    monkeypatch.setattr(bookings_repo, "confirmed_ending_after", broken)

    with TestClient(app, raise_server_exceptions=False) as tech:
        tech.post("/api/auth/login", json={"username": "tech1", "password": TEST_PASSWORD})
        response = change_status(tech, equipment, "take_out_of_service", reason="Cracked housing")

        assert response.status_code == 500
        body = response.text
        assert response.json()["error"]["code"] == "INTERNAL_ERROR"
        assert "injected failure" not in body and "Traceback" not in body  # REQ-DATA-04

        monkeypatch.undo()
        assert equipment_status(tech, equipment) == "AVAILABLE"
        assert tech.get(f"/api/equipment/{equipment}/history").json() == []
        assert booking_state(tech, booking) == ("CONFIRMED", None)


def test_it_wf_08_out_of_service_equipment_returns_to_service_and_is_bookable_again(
    equipment: str, admin: TestClient, tech: TestClient, academic: TestClient
) -> None:
    """SPEC 3.1 T5 + T8, REQ-BOOK-08: only admin may return to service; then booking works again."""
    assert change_status(tech, equipment, "take_out_of_service", reason="Cracked housing").status_code == 200

    assert change_status(tech, equipment, "return_to_service").status_code == 403
    assert change_status(admin, equipment, "return_to_service").status_code == 200

    book(academic, equipment, at(10), at(11))


# ---------------------------------------------------------------- maintenance <-> equipment status


def test_it_wf_09_maintenance_task_drives_equipment_status(
    equipment: str, admin: TestClient, tech: TestClient
) -> None:
    """REQ-MAINT-05/06: start -> UNDER_MAINTENANCE, complete -> AVAILABLE, both in the history."""
    task = schedule_task(admin, equipment, user_id(tech))

    assert tech.post(f"/api/maintenance/{task['id']}/start").status_code == 200
    assert equipment_status(tech, equipment) == "UNDER_MAINTENANCE"

    done = tech.post(f"/api/maintenance/{task['id']}/complete", json={"completion_notes": "Calibrated"})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "COMPLETED"
    assert done.json()["completed_by"] == user_id(tech)
    assert equipment_status(tech, equipment) == "AVAILABLE"

    events = [h["event"] for h in tech.get(f"/api/equipment/{equipment}/history").json()]
    assert events == ["complete_maintenance", "start_maintenance"]


def test_it_wf_10_maintenance_cannot_start_on_out_of_service_equipment(
    equipment: str, admin: TestClient, tech: TestClient
) -> None:
    """REQ-MAINT-05: equipment must be AVAILABLE; otherwise 409 and the task stays SCHEDULED."""
    task = schedule_task(admin, equipment, user_id(tech))
    change_status(tech, equipment, "take_out_of_service", reason="Cracked housing")

    response = tech.post(f"/api/maintenance/{task['id']}/start")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ILLEGAL_TRANSITION"
    assert admin.get(f"/api/maintenance/{task['id']}").json()["status"] == "SCHEDULED"
    assert equipment_status(tech, equipment) == "OUT_OF_SERVICE"


def test_it_wf_11_completing_maintenance_leaves_out_of_service_equipment_alone(
    equipment: str, admin: TestClient, tech: TestClient
) -> None:
    """REQ-MAINT-06 + SPEC 3.1 T7: taken out of service mid-maintenance, completion does not revive it."""
    task = schedule_task(admin, equipment, user_id(tech))
    tech.post(f"/api/maintenance/{task['id']}/start")
    assert change_status(tech, equipment, "take_out_of_service", reason="Part unavailable").status_code == 200

    done = tech.post(f"/api/maintenance/{task['id']}/complete")

    assert done.status_code == 200, done.text
    assert done.json()["status"] == "COMPLETED"
    assert equipment_status(tech, equipment) == "OUT_OF_SERVICE"


def test_it_wf_12_another_technician_cannot_start_the_task(
    equipment: str, admin: TestClient, tech: TestClient, login: Callable[[str], TestClient]
) -> None:
    """REQ-MAINT-05: only the assigned technician (or an admin) may start a task."""
    task = schedule_task(admin, equipment, user_id(tech))
    tech2 = login("tech2")

    assert tech2.post(f"/api/maintenance/{task['id']}/start").status_code == 403
    assert equipment_status(admin, equipment) == "AVAILABLE"


# ---------------------------------------------------------------- reports reflect the data


def test_it_wf_13_availability_report_matches_equipment_states(
    admin: TestClient, tech: TestClient, academic: TestClient, make_equipment: Callable[[str], str]
) -> None:
    """REQ-REP-01: counts per status are correct, all four keys present, and they sum to total."""
    booked, maintained, broken, _idle = (make_equipment(f"EQ-0000{n}") for n in range(1, 5))
    change_status(tech, booked, "check_out", booking_id=book(academic, booked, at(9), at(10))["id"])
    tech.post(f"/api/maintenance/{schedule_task(admin, maintained, user_id(tech))['id']}/start")
    change_status(tech, broken, "take_out_of_service", reason="Cracked housing")

    report = admin.get("/api/reports/availability").json()

    assert report == {
        "total": 4,
        "by_status": {"AVAILABLE": 1, "BOOKED": 1, "UNDER_MAINTENANCE": 1, "OUT_OF_SERVICE": 1},
    }


# ---------------------------------------------------------------- persistence


def test_it_wf_14_data_survives_an_application_restart(tmp_path: Path) -> None:
    """REQ-DATA-01: data written by one app instance is read back by a fresh one on the same file DB."""
    database_url = f"sqlite:///{(tmp_path / 'lemms-test.db').as_posix()}"
    settings = Settings(database_url=database_url, secure_cookies=False, session_hours=8)

    first = create_app(settings=settings, clock=FixedClock(NOW))
    with first.state.sessionmaker() as db:
        db.add(
            User(
                username="admin1",
                display_name="Admin One",
                role=Role.ADMIN,
                password_hash=_PASSWORD_HASH,
                is_active=True,
            )
        )
        db.commit()
    with TestClient(first) as client:
        client.post("/api/auth/login", json={"username": "admin1", "password": TEST_PASSWORD})
        client.post(
            "/api/equipment", json={"equipment_id": EQ, "name": "Optical Microscope", "location": "Bio Lab 1"}
        )
        created = book(client, EQ, at(10), at(11))
    first.state.engine.dispose()

    second = create_app(settings=settings, clock=FixedClock(NOW))
    with TestClient(second) as client:
        client.post("/api/auth/login", json={"username": "admin1", "password": TEST_PASSWORD})
        assert client.get(f"/api/equipment/{EQ}").status_code == 200
        assert [b["id"] for b in client.get("/api/bookings").json()] == [created["id"]]
    second.state.engine.dispose()
