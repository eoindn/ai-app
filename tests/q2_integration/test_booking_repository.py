"""Q2 integration tests: the booking repository's conflict query against a real SQLite database.

REQ IDs: REQ-BOOK-07.

Why this file exists: mutation analysis (docs/evidence/q2/mutation.md) showed that the overlap rule
is enforced twice, in the SQL pre-filter `repositories/bookings.confirmed_overlapping` and again
in `domain/booking.overlaps`. Through the API each layer hides a mistake in the other, so
changing `Booking.start < end` to `<=` survived every API test. Q1 unit-tests the domain rule;
nothing tested the SQL on its own. These tests do: repository + SQLAlchemy + SQLite,
without the domain layer.

Technique: boundary value analysis on both edges of the half-open interval [10:00, 11:00).
Rows are created through the API so they are real, then queried through the repository.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.repositories import bookings as bookings_repo
from app.repositories.models import Equipment
from tests.q2_integration.helpers import at, book

EQ = "EQ-00001"


@pytest.fixture
def existing(academic: TestClient, make_equipment: Callable[[str], str]) -> int:
    """A CONFIRMED booking on EQ-00001, 10:00-11:00. Returns its id."""
    make_equipment(EQ)
    booking_id: int = book(academic, EQ, at(10), at(11))["id"]
    return booking_id


def query(app: FastAPI, equipment_id: str, start: str, end: str) -> list[int]:
    """Call the repository directly and return the ids it considers candidates."""
    with app.state.sessionmaker() as db:
        pk = db.scalar(select(Equipment.id).where(Equipment.equipment_id == equipment_id))
        rows = bookings_repo.confirmed_overlapping(
            db, pk, datetime.fromisoformat(start), datetime.fromisoformat(end)
        )
        return [row.id for row in rows]


CASES = [
    ("IT-RP-01 ends exactly at existing start", at(9), at(10), False),
    ("IT-RP-02 ends one slot after existing start", at(9), at(10, 15), True),
    ("IT-RP-03 starts one slot before existing end", at(10, 45), at(12), True),
    ("IT-RP-04 starts exactly at existing end", at(11), at(12), False),
]


@pytest.mark.parametrize(
    ("start", "end", "is_candidate"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_sql_prefilter_boundaries(
    app: FastAPI, existing: int, start: str, end: str, is_candidate: bool
) -> None:
    """REQ-BOOK-07: the SQL itself uses strict < and >, so touching intervals are not returned."""
    assert query(app, EQ, start, end) == ([existing] if is_candidate else [])


def test_it_rp_05_cancelled_bookings_are_not_returned(
    app: FastAPI, existing: int, academic: TestClient
) -> None:
    """REQ-BOOK-07: the SQL filters on CONFIRMED, independently of the domain check."""
    academic.post(f"/api/bookings/{existing}/cancel")

    assert query(app, EQ, at(10), at(11)) == []


def test_it_rp_06_other_equipment_is_not_returned(
    app: FastAPI, existing: int, make_equipment: Callable[[str], str]
) -> None:
    """REQ-BOOK-07: the SQL filters on equipment."""
    other = make_equipment("EQ-00002")

    assert query(app, other, at(10), at(11)) == []
