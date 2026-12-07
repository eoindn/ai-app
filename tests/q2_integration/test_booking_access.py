"""Q2 integration tests: who can see and change bookings.

REQ IDs: REQ-ROLE-01, REQ-ROLE-03, REQ-BOOK-11, REQ-BOOK-12, REQ-BOOK-13, REQ-BOOK-15, REQ-ROLE-05.

Technique: decision table testing on (caller role x ownership) taken from the permission matrix
in SPEC section 4. Every test goes through the real session cookie, so authentication,
the permission table in app/domain/permissions.py and the ownership checks in the
service are exercised together.

Setup used by most tests: academic1 owns a booking on EQ-00001, 10:00-11:00 on 1 Dec 2026.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.clock import FixedClock
from tests.q2_integration.helpers import at, book, booking_body, user_id

EQ = "EQ-00001"


@pytest.fixture
def owned_booking(academic: TestClient, make_equipment: Callable[[str], str]) -> dict[str, Any]:
    make_equipment(EQ)
    return book(academic, EQ, at(10), at(11))


@pytest.fixture
def clients(
    admin: TestClient, tech: TestClient, academic: TestClient, other_academic: TestClient
) -> dict[str, TestClient]:
    return {"admin": admin, "technician": tech, "owner": academic, "other academic": other_academic}


# ---------------------------------------------------------------- REQ-ROLE-01 / 03 authentication


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/bookings"),
        ("GET", "/api/bookings"),
        ("GET", "/api/bookings/1"),
        ("POST", "/api/bookings/1/cancel"),
        ("GET", f"/api/equipment/{EQ}/bookings"),
    ],
    ids=["IT-AC-01 create", "IT-AC-02 list", "IT-AC-03 view", "IT-AC-04 cancel", "IT-AC-05 schedule"],
)
def test_booking_endpoints_require_a_session(app: Any, method: str, path: str) -> None:
    """REQ-ROLE-01: every booking endpoint returns 401 without a session."""
    with TestClient(app) as anonymous:
        response = anonymous.request(method, path, json=booking_body(EQ, at(10), at(11)))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_it_ac_06_logged_out_session_cannot_book(owned_booking: dict[str, Any], academic: TestClient) -> None:
    """REQ-ROLE-03: after logout the old cookie no longer works."""
    old_cookie = dict(academic.cookies)
    assert academic.post("/api/auth/logout").status_code == 204
    academic.cookies.update(old_cookie)  # replay the old session cookie deliberately

    response = academic.post("/api/bookings", json=booking_body(EQ, at(12), at(13)))

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [(timedelta(hours=7, minutes=59), 200), (timedelta(hours=8, minutes=1), 401)],
    ids=["IT-AC-07 session valid just before 8 h", "IT-AC-08 session expired just after 8 h"],
)
def test_session_expiry_uses_the_injected_clock(
    academic: TestClient, clock: FixedClock, elapsed: timedelta, expected: int
) -> None:
    """REQ-ROLE-03: sessions expire LEMMS_SESSION_HOURS (8) after login, on the injected clock."""
    clock.advance(elapsed)

    assert academic.get("/api/bookings").status_code == expected


# ---------------------------------------------------------------- REQ-BOOK-11 listing

LIST_ALL_RULES = [
    ("IT-AC-09 admin may list all", "admin", 200),
    ("IT-AC-10 technician may list all", "technician", 200),
    ("IT-AC-11 academic may not list all", "owner", 403),
]


@pytest.mark.parametrize(
    ("who", "expected"),
    [rule[1:] for rule in LIST_ALL_RULES],
    ids=[rule[0] for rule in LIST_ALL_RULES],
)
def test_scope_all_is_staff_only(
    owned_booking: dict[str, Any], clients: dict[str, TestClient], who: str, expected: int
) -> None:
    """REQ-BOOK-11: scope=all is allowed for admin and technician; an academic gets 403."""
    response = clients[who].get("/api/bookings", params={"scope": "all"})

    assert response.status_code == expected
    if expected == 200:
        assert [b["id"] for b in response.json()] == [owned_booking["id"]]


def test_it_ac_12_scope_mine_returns_only_own_bookings_sorted_by_start(
    owned_booking: dict[str, Any], academic: TestClient, other_academic: TestClient
) -> None:
    """REQ-BOOK-11: default scope is 'mine', sorted by start ascending (created out of order here)."""
    later = book(academic, EQ, at(14), at(15))
    earlier = book(academic, EQ, at(9), at(10))
    book(other_academic, EQ, at(12), at(13))

    mine = academic.get("/api/bookings").json()

    assert [b["id"] for b in mine] == [earlier["id"], owned_booking["id"], later["id"]]


def test_it_ac_13_invalid_scope_is_rejected(academic: TestClient) -> None:
    """SPEC 6.7: scope must be 'mine' or 'all'."""
    assert academic.get("/api/bookings", params={"scope": "everyone"}).status_code == 422


# ---------------------------------------------------------------- REQ-BOOK-12 viewing one booking

VIEW_RULES = [
    ("IT-AC-14 owner may view", "owner", 200),
    ("IT-AC-15 admin may view", "admin", 200),
    ("IT-AC-16 technician may view", "technician", 200),
    ("IT-AC-17 another academic may not view", "other academic", 403),
]


@pytest.mark.parametrize(
    ("who", "expected"),
    [rule[1:] for rule in VIEW_RULES],
    ids=[rule[0] for rule in VIEW_RULES],
)
def test_who_can_view_a_booking(
    owned_booking: dict[str, Any], clients: dict[str, TestClient], who: str, expected: int
) -> None:
    """REQ-BOOK-12."""
    response = clients[who].get(f"/api/bookings/{owned_booking['id']}")

    assert response.status_code == expected


def test_it_ac_18_unknown_booking_is_not_found(academic: TestClient) -> None:
    """REQ-BOOK-12: unknown ID -> 404."""
    response = academic.get("/api/bookings/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------- REQ-BOOK-13 cancelling

CANCEL_RULES = [
    ("IT-AC-19 owner may cancel own", "owner", 200),
    ("IT-AC-20 admin may cancel anyone's", "admin", 200),
    ("IT-AC-21 technician may not cancel someone else's", "technician", 403),
    ("IT-AC-22 another academic may not cancel", "other academic", 403),
]


@pytest.mark.parametrize(
    ("who", "expected"),
    [rule[1:] for rule in CANCEL_RULES],
    ids=[rule[0] for rule in CANCEL_RULES],
)
def test_who_can_cancel_a_booking(
    owned_booking: dict[str, Any], clients: dict[str, TestClient], who: str, expected: int
) -> None:
    """REQ-BOOK-13 + REQ-ROLE-05: a 403 must leave the booking untouched."""
    caller = clients[who]

    response = caller.post(f"/api/bookings/{owned_booking['id']}/cancel")

    assert response.status_code == expected, response.text
    stored = clients["admin"].get(f"/api/bookings/{owned_booking['id']}").json()
    if expected == 200:
        assert stored["status"] == "CANCELLED"
        assert stored["cancelled_by"] == user_id(caller)
    else:
        assert response.json()["error"]["code"] == "FORBIDDEN"
        assert stored["status"] == "CONFIRMED"


def test_it_ac_28_cancelling_an_unknown_booking_is_not_found(academic: TestClient) -> None:
    """REQ-BOOK-13 + SPEC 1.3: cancelling an unknown booking ID -> 404 (gap found by coverage)."""
    response = academic.post("/api/bookings/999/cancel")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_it_ac_23_technician_may_cancel_their_own_booking(
    tech: TestClient, make_equipment: Callable[[str], str]
) -> None:
    """REQ-BOOK-13: a technician can cancel bookings they own."""
    make_equipment(EQ)
    booking = book(tech, EQ, at(10), at(11))

    assert tech.post(f"/api/bookings/{booking['id']}/cancel").status_code == 200


# ---------------------------------------------------------------- REQ-BOOK-15 schedule privacy


def test_it_ac_24_academics_see_other_peoples_bookings_masked(
    owned_booking: dict[str, Any], academic: TestClient, other_academic: TestClient
) -> None:
    """REQ-BOOK-15: for an academic caller, user_id and purpose of others' bookings are null."""
    mine = book(other_academic, EQ, at(12), at(13))

    schedule = {b["id"]: b for b in other_academic.get(f"/api/equipment/{EQ}/bookings").json()}

    assert schedule[owned_booking["id"]]["user_id"] is None
    assert schedule[owned_booking["id"]]["purpose"] is None
    assert schedule[mine["id"]]["user_id"] == user_id(other_academic)
    assert schedule[mine["id"]]["purpose"] is not None


@pytest.mark.parametrize("who", ["admin", "technician"], ids=["IT-AC-25 admin", "IT-AC-26 technician"])
def test_staff_see_the_schedule_unmasked(
    owned_booking: dict[str, Any], clients: dict[str, TestClient], who: str
) -> None:
    """REQ-BOOK-15: admin and technician callers see identities."""
    schedule = clients[who].get(f"/api/equipment/{EQ}/bookings").json()

    assert schedule[0]["user_id"] == user_id(clients["owner"])
    assert schedule[0]["purpose"] == owned_booking["purpose"]


def test_it_ac_27_schedule_hides_cancelled_and_finished_bookings(
    owned_booking: dict[str, Any], academic: TestClient, clock: FixedClock
) -> None:
    """REQ-BOOK-15: only CONFIRMED bookings with end > now, sorted by start."""
    cancelled = book(academic, EQ, at(12), at(13))
    academic.post(f"/api/bookings/{cancelled['id']}/cancel")
    later = book(academic, EQ, at(14), at(15))

    clock.set(clock.now().replace(hour=11))  # owned_booking ends at 11:00, so end > now is false

    schedule = academic.get(f"/api/equipment/{EQ}/bookings").json()

    assert [b["id"] for b in schedule] == [later["id"]]
