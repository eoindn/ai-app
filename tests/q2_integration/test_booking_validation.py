"""Q2 integration tests: booking input validation through the API.

REQ IDs: REQ-BOOK-02, 03, 04, 05, 06, 10, REQ-DATA-02, REQ-DATA-03, SPEC 6.3 (purpose).

Technique: boundary value analysis. For every numeric limit we test the value on the boundary
(valid) and one step outside it (invalid). One "step" is 15 minutes for times, because REQ-BOOK-04
only allows 15-minute slots. The clock is fixed at 09:00 UTC on 1 Dec 2026.

These rules are unit-tested in tests/q1_testing_unit against validate_window(). Here we check that
the API, Pydantic schemas and service actually apply them, return 422 with the field named,
and save nothing when the request is rejected.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from tests.q2_integration.helpers import at, booking_body

EQ = "EQ-00001"


@pytest.fixture
def equipment(make_equipment: Callable[[str], str]) -> str:
    return make_equipment(EQ)


# (test id, start, end, expected status, field named in the 422 details)
WINDOW_CASES = [
    # REQ-BOOK-02: end strictly after start
    ("IT-BV-01 [REQ-BOOK-02] end equals start", at(10), at(10), 422, "end"),
    ("IT-BV-02 [REQ-BOOK-02] end before start", at(11), at(10), 422, "end"),
    # REQ-BOOK-03: 30 min <= duration <= 8 h, inclusive
    ("IT-BV-03 [REQ-BOOK-03] 15 min, below minimum", at(10), at(10, 15), 422, "end"),
    ("IT-BV-04 [REQ-BOOK-03] 30 min, minimum", at(10), at(10, 30), 201, None),
    ("IT-BV-05 [REQ-BOOK-03] 8 h, maximum", at(10), at(18), 201, None),
    ("IT-BV-06 [REQ-BOOK-03] 8 h 15 min, above maximum", at(10), at(18, 15), 422, "end"),
    # REQ-BOOK-04: 15-minute slot boundaries
    ("IT-BV-07 [REQ-BOOK-04] start off-slot", at(10, 5), at(11), 422, "start"),
    ("IT-BV-08 [REQ-BOOK-04] end off-slot", at(10), at(10, 40), 422, "end"),
    ("IT-BV-09 [REQ-BOOK-04] start has seconds", "2026-12-01T10:00:30+00:00", at(11), 422, "start"),
    (
        "IT-BV-10 [REQ-BOOK-04] start has microseconds",
        "2026-12-01T10:00:00.000001+00:00",
        at(11),
        422,
        "start",
    ),
    # REQ-BOOK-05: start >= now (now = 09:00)
    ("IT-BV-11 [REQ-BOOK-05] start one slot in the past", at(8, 45), at(9, 45), 422, "start"),
    ("IT-BV-12 [REQ-BOOK-05] start exactly now", at(9), at(10), 201, None),
    # REQ-BOOK-06: start <= now + 30 days, inclusive
    (
        "IT-BV-13 [REQ-BOOK-06] start exactly now + 30 days",
        at(9, day_offset=30),
        at(10, day_offset=30),
        201,
        None,
    ),
    (
        "IT-BV-14 [REQ-BOOK-06] start now + 30 days + 1 slot",
        at(9, 15, day_offset=30),
        at(10, 15, day_offset=30),
        422,
        "start",
    ),
]


@pytest.mark.parametrize(
    ("start", "end", "expected", "field"),
    [case[1:] for case in WINDOW_CASES],
    ids=[case[0] for case in WINDOW_CASES],
)
def test_booking_window_boundaries(
    equipment: str, academic: TestClient, start: str, end: str, expected: int, field: str | None
) -> None:
    """REQ-BOOK-02..06: each time rule is enforced at its boundary."""
    response = academic.post("/api/bookings", json=booking_body(equipment, start, end))

    assert response.status_code == expected, response.text
    if expected == 422:
        error = response.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert field in [d["field"] for d in error["details"]]
        # Nothing was saved.
        assert academic.get("/api/bookings").json() == []


PURPOSE_CASES = [
    ("IT-BV-15 purpose 2 chars", "ab", 422),
    ("IT-BV-16 purpose 3 chars", "abc", 201),
    ("IT-BV-17 purpose 200 chars", "p" * 200, 201),
    ("IT-BV-18 purpose 201 chars", "p" * 201, 422),
    ("IT-BV-19 purpose 2 chars after stripping", "   ab   ", 422),
]


@pytest.mark.parametrize(
    ("purpose", "expected"),
    [case[1:] for case in PURPOSE_CASES],
    ids=[case[0] for case in PURPOSE_CASES],
)
def test_purpose_length_boundaries(equipment: str, academic: TestClient, purpose: str, expected: int) -> None:
    """SPEC 6.3 + 1.2: purpose is 3-200 characters, counted after stripping whitespace."""
    response = academic.post("/api/bookings", json=booking_body(equipment, at(10), at(11), purpose))

    assert response.status_code == expected, response.text
    if expected == 422:
        assert [d["field"] for d in response.json()["error"]["details"]] == ["purpose"]


def test_it_bv_20_datetime_without_offset_is_rejected(equipment: str, academic: TestClient) -> None:
    """SPEC 1.2: datetimes without a UTC offset are rejected with 422."""
    response = academic.post(
        "/api/bookings", json=booking_body(equipment, "2026-12-01T10:00:00", "2026-12-01T11:00:00")
    )

    assert response.status_code == 422
    fields = {d["field"] for d in response.json()["error"]["details"]}
    assert fields == {"start", "end"}


def test_it_bv_21_non_utc_offset_is_stored_as_the_same_instant(equipment: str, academic: TestClient) -> None:
    """SPEC 1.2: instants are stored in UTC. 11:00+01:00 is 10:00Z, and must round-trip unchanged."""
    created = academic.post(
        "/api/bookings",
        json=booking_body(equipment, "2026-12-01T11:00:00+01:00", "2026-12-01T12:00:00+01:00"),
    )
    assert created.status_code == 201, created.text

    fetched = academic.get(f"/api/bookings/{created.json()['id']}").json()

    assert datetime.fromisoformat(fetched["start"]) == datetime.fromisoformat(at(10))
    assert datetime.fromisoformat(fetched["end"]) == datetime.fromisoformat(at(11))


def test_it_bv_22_every_invalid_field_is_reported(equipment: str, academic: TestClient) -> None:
    """REQ-DATA-02: one details entry per invalid field, not just the first one found."""
    response = academic.post(
        "/api/bookings", json={"equipment_id": equipment, "start": "not-a-date", "purpose": "x"}
    )

    assert response.status_code == 422
    fields = {d["field"] for d in response.json()["error"]["details"]}
    assert fields == {"start", "end", "purpose"}


@pytest.mark.parametrize(
    "extra_field",
    [{"status": "CANCELLED"}, {"user_id": 1}],
    ids=["IT-BV-23 cannot set status", "IT-BV-24 cannot book on behalf of another user"],
)
def test_unknown_fields_are_rejected(
    equipment: str, academic: TestClient, extra_field: dict[str, object]
) -> None:
    """REQ-DATA-03 + REQ-BOOK-01: unknown body fields -> 422, so a caller cannot set status or owner."""
    body = {**booking_body(equipment, at(10), at(11)), **extra_field}

    response = academic.post("/api/bookings", json=body)

    assert response.status_code == 422
    assert academic.get("/api/bookings").json() == []


def test_it_bv_25_malformed_json_is_rejected(equipment: str, academic: TestClient) -> None:
    """REQ-DATA-03: malformed JSON -> 422 VALIDATION_ERROR (not a 500)."""
    response = academic.post(
        "/api/bookings",
        content=b'{"equipment_id": "EQ-00001", ',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_it_bv_26_unknown_equipment_is_not_found(academic: TestClient) -> None:
    """REQ-BOOK-10: booking an unknown equipment_id -> 404."""
    response = academic.post("/api/bookings", json=booking_body("EQ-99999", at(10), at(11)))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_it_bv_27_body_validation_is_checked_before_existence(academic: TestClient) -> None:
    """SPEC 1.3 order of checks: request-body validation (422) wins over resource-not-found (404)."""
    response = academic.post("/api/bookings", json=booking_body("EQ-99999", at(10), at(11), purpose="x"))

    assert response.status_code == 422
