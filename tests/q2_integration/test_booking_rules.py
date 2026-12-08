"""Q2 integration tests: booking business rules that depend on other parts of the system.

REQ IDs: REQ-BOOK-08, REQ-BOOK-09, REQ-BOOK-13, REQ-BOOK-14, REQ-FAULT-06.

Technique: decision table testing.
- REQ-BOOK-08: one rule per equipment status (4 columns).
- REQ-BOOK-09: fault severity (4) x fault status (3) = 12 rules;
  only HIGH/CRITICAL AND OPEN/IN_PROGRESS block.
- REQ-BOOK-14: cancel timing, using boundary values around the booking start on the fixed clock.

These are integration tests because the booking service has to read state owned by the
equipment, fault and maintenance services, which the unit tests do not do.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clock import FixedClock
from tests.q2_integration.helpers import (
    at,
    book,
    booking_body,
    change_status,
    equipment_status,
    report_fault,
    schedule_task,
    user_id,
)

EQ = "EQ-00001"


@pytest.fixture
def equipment(make_equipment: Callable[[str], str]) -> str:
    return make_equipment(EQ)


def put_equipment_in(status: str, admin: TestClient, tech: TestClient, academic: TestClient) -> None:
    """Drive EQ into `status` using only real API calls, then check it got there."""
    if status == "BOOKED":
        active = book(academic, EQ, at(9), at(10))  # contains now (09:00)
        assert change_status(tech, EQ, "check_out", booking_id=active["id"]).status_code == 200
    elif status == "UNDER_MAINTENANCE":
        task = schedule_task(admin, EQ, user_id(tech))
        assert tech.post(f"/api/maintenance/{task['id']}/start").status_code == 200
    elif status == "OUT_OF_SERVICE":
        assert change_status(tech, EQ, "take_out_of_service", reason="Broken lens").status_code == 200
    assert equipment_status(admin, EQ) == status


# ---------------------------------------------------------------- REQ-BOOK-08 decision table

STATUS_RULES = [
    ("IT-BR-01 AVAILABLE can be booked", "AVAILABLE", 201),
    ("IT-BR-02 BOOKED can be booked for a later slot", "BOOKED", 201),
    ("IT-BR-03 UNDER_MAINTENANCE can be booked for a later slot", "UNDER_MAINTENANCE", 201),
    ("IT-BR-04 OUT_OF_SERVICE cannot be booked", "OUT_OF_SERVICE", 409),
]


@pytest.mark.parametrize(
    ("status", "expected"),
    [rule[1:] for rule in STATUS_RULES],
    ids=[rule[0] for rule in STATUS_RULES],
)
def test_equipment_status_decides_bookability(
    equipment: str,
    admin: TestClient,
    tech: TestClient,
    academic: TestClient,
    other_academic: TestClient,
    status: str,
    expected: int,
) -> None:
    """REQ-BOOK-08."""
    put_equipment_in(status, admin, tech, academic)

    response = other_academic.post("/api/bookings", json=booking_body(equipment, at(11), at(12)))

    assert response.status_code == expected, response.text
    if expected == 409:
        assert response.json()["error"]["code"] == "CONFLICT"


# ---------------------------------------------------------------- REQ-BOOK-09 decision table

SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
FAULT_STATUSES = ["OPEN", "IN_PROGRESS", "RESOLVED"]
FAULT_RULES = [
    (severity, fault_status, 409 if severity in {"HIGH", "CRITICAL"} and fault_status != "RESOLVED" else 201)
    for severity in SEVERITIES
    for fault_status in FAULT_STATUSES
]


def move_fault_to(tech: TestClient, fault: dict[str, Any], fault_status: str) -> None:
    if fault_status in {"IN_PROGRESS", "RESOLVED"}:
        assert tech.post(f"/api/faults/{fault['id']}/start").status_code == 200
    if fault_status == "RESOLVED":
        resolved = tech.post(f"/api/faults/{fault['id']}/resolve", json={"resolution_notes": "Replaced part"})
        assert resolved.status_code == 200


@pytest.mark.parametrize(
    ("severity", "fault_status", "expected"),
    FAULT_RULES,
    ids=[f"IT-BR-{5 + i:02d} {s} {f} -> {e}" for i, (s, f, e) in enumerate(FAULT_RULES)],
)
def test_fault_severity_and_status_decide_bookability(
    equipment: str,
    tech: TestClient,
    academic: TestClient,
    severity: str,
    fault_status: str,
    expected: int,
) -> None:
    """REQ-BOOK-09: only an outstanding (OPEN/IN_PROGRESS) HIGH or CRITICAL fault blocks booking."""
    fault = report_fault(academic, equipment, severity)
    move_fault_to(tech, fault, fault_status)

    response = academic.post("/api/bookings", json=booking_body(equipment, at(11), at(12)))

    assert response.status_code == expected, response.text


def test_it_br_17_blocking_fault_only_affects_its_own_equipment(
    equipment: str, academic: TestClient, make_equipment: Callable[[str], str]
) -> None:
    """REQ-BOOK-09: a CRITICAL fault on one item does not block booking a different item."""
    report_fault(academic, equipment, "CRITICAL")
    other = make_equipment("EQ-00002")

    response = academic.post("/api/bookings", json=booking_body(other, at(11), at(12)))

    assert response.status_code == 201, response.text


def test_it_br_18_reporting_a_fault_does_not_change_equipment_status(
    equipment: str, academic: TestClient
) -> None:
    """REQ-FAULT-06: even a CRITICAL fault leaves the equipment AVAILABLE (it blocks booking instead)."""
    report_fault(academic, equipment, "CRITICAL")

    assert equipment_status(academic, equipment) == "AVAILABLE"


# ---------------------------------------------------------------- REQ-BOOK-13/14 cancel timing

CANCEL_TIMING = [
    ("IT-BR-19 one slot before start", timedelta(minutes=45), 200),
    ("IT-BR-20 exactly at start", timedelta(hours=1), 409),
    ("IT-BR-21 after start", timedelta(hours=1, minutes=15), 409),
]


@pytest.mark.parametrize(
    ("advance", "expected"),
    [case[1:] for case in CANCEL_TIMING],
    ids=[case[0] for case in CANCEL_TIMING],
)
def test_cancel_is_only_allowed_before_start(
    equipment: str, academic: TestClient, clock: FixedClock, advance: timedelta, expected: int
) -> None:
    """REQ-BOOK-14: cancel only while now < start. Booking starts 10:00; clock starts 09:00."""
    booking = book(academic, equipment, at(10), at(11))
    clock.advance(advance)

    response = academic.post(f"/api/bookings/{booking['id']}/cancel")

    assert response.status_code == expected, response.text
    if expected == 409:
        assert response.json()["error"]["code"] == "CONFLICT"
        assert academic.get(f"/api/bookings/{booking['id']}").json()["status"] == "CONFIRMED"


def test_it_br_22_cancel_records_who_when_and_why(
    equipment: str, academic: TestClient, clock: FixedClock
) -> None:
    """REQ-BOOK-13: cancelling sets CANCELLED, cancelled_at (now), cancelled_by and USER_CANCELLED."""
    booking = book(academic, equipment, at(10), at(11))

    cancelled = academic.post(f"/api/bookings/{booking['id']}/cancel").json()

    assert cancelled["status"] == "CANCELLED"
    assert cancelled["cancel_reason"] == "USER_CANCELLED"
    assert cancelled["cancelled_by"] == user_id(academic)
    assert cancelled["cancelled_at"] is not None
    # The change is persisted, not just returned.
    assert academic.get(f"/api/bookings/{booking['id']}").json()["status"] == "CANCELLED"


def test_it_br_23_cancelling_twice_is_a_conflict(equipment: str, academic: TestClient) -> None:
    """REQ-BOOK-14: an already-cancelled booking cannot be cancelled again."""
    booking = book(academic, equipment, at(10), at(11))
    assert academic.post(f"/api/bookings/{booking['id']}/cancel").status_code == 200

    response = academic.post(f"/api/bookings/{booking['id']}/cancel")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"
