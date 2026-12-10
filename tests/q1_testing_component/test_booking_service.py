"""Component tests: app/services/bookings.py + app/repositories/bookings.py against a real DB.

Unit tests in tests/q1_testing_unit/test_booking.py already check the conflict/fault-blocking
*rules* (overlaps(), fault_blocks_booking()) in isolation, with no database. These tests check
that the service correctly loads real rows from the database and applies those rules against
them: a second CONFIRMED booking actually persisted in SQLite, a real Fault row, a real
Equipment row, and that a rejected request leaves no row behind. REQ-BOOK-01, 07, 08, 09, 13, 14.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import FixedClock
from app.domain.enums import BookingStatus, CancelReason, EquipmentStatus
from app.domain.errors import Conflict, Forbidden, NotFound
from app.repositories.models import Booking, Equipment, Fault
from app.services import bookings as booking_service
from app.services.context import Actor

HOUR = timedelta(hours=1)


def _slot(clock: FixedClock, offset: timedelta = timedelta(days=1)) -> tuple[object, object]:
    start = clock.now() + offset
    return start, start + HOUR


class TestCreateAgainstRealRows:
    def test_booking_persists_and_is_owned_by_the_caller(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-01."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)

        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

        assert booking.status == BookingStatus.CONFIRMED
        assert booking.user_id == academic.id
        db.expire_all()
        reloaded = db.get(Booking, booking.id)
        assert reloaded is not None and reloaded.status == BookingStatus.CONFIRMED

    def test_conflict_is_detected_against_a_real_persisted_row(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-07: the first booking must actually be committed and re-queried, not just
        held in a Python object, for this to prove anything."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "First")

        with pytest.raises(Conflict):
            booking_service.create(db, clock, academic2, equipment.equipment_id, start, end, "Second")

    def test_rejected_booking_leaves_no_row_in_the_database(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-07 / REQ-DATA-05: a 409 must not leave a half-written row behind."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "First")

        with pytest.raises(Conflict):
            booking_service.create(db, clock, academic2, equipment.equipment_id, start, end, "Second")

        rows = db.scalars(select(Booking).where(Booking.equipment_pk == equipment.id)).all()
        assert len(rows) == 1
        assert rows[0].user_id == academic.id

    def test_cancelled_booking_row_no_longer_conflicts(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-07."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        first = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "First")
        booking_service.cancel(db, clock, academic, first.id)

        second = booking_service.create(db, clock, academic2, equipment.equipment_id, start, end, "Second")

        assert second.status == BookingStatus.CONFIRMED

    def test_out_of_service_equipment_cannot_be_booked(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-08."""
        equipment = make_equipment(status=EquipmentStatus.OUT_OF_SERVICE)  # type: ignore[operator]
        start, end = _slot(clock)

        with pytest.raises(Conflict):
            booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

    def test_under_maintenance_equipment_can_still_be_booked_for_the_future(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-08: only OUT_OF_SERVICE blocks booking."""
        equipment = make_equipment(status=EquipmentStatus.UNDER_MAINTENANCE)  # type: ignore[operator]
        start, end = _slot(clock)

        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

        assert booking.status == BookingStatus.CONFIRMED


class TestFaultBlocking:
    """REQ-BOOK-09: a real outstanding Fault row of HIGH/CRITICAL severity blocks booking."""

    def _add_fault(
        self,
        db: Session,
        clock: FixedClock,
        equipment: Equipment,
        reporter: Actor,
        severity: str,
        status: str,
    ) -> Fault:
        fault = Fault(
            equipment_pk=equipment.id,
            title="Test fault",
            description="A fault reported for this component test.",
            severity=severity,
            status=status,
            reported_by=reporter.id,
            reported_at=clock.now(),
        )
        db.add(fault)
        db.flush()
        return fault

    def test_open_high_severity_fault_blocks_booking(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        self._add_fault(db, clock, equipment, academic, "HIGH", "OPEN")
        start, end = _slot(clock)

        with pytest.raises(Conflict):
            booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

    def test_in_progress_critical_fault_blocks_booking(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        self._add_fault(db, clock, equipment, academic, "CRITICAL", "IN_PROGRESS")
        start, end = _slot(clock)

        with pytest.raises(Conflict):
            booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

    def test_low_severity_fault_does_not_block(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        self._add_fault(db, clock, equipment, academic, "LOW", "OPEN")
        start, end = _slot(clock)

        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")
        assert booking.status == BookingStatus.CONFIRMED

    def test_resolved_high_severity_fault_does_not_block(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        self._add_fault(db, clock, equipment, academic, "HIGH", "RESOLVED")
        start, end = _slot(clock)

        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")
        assert booking.status == BookingStatus.CONFIRMED

    def test_high_fault_on_different_equipment_does_not_block(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        faulty = make_equipment()  # type: ignore[operator]
        clear = make_equipment()  # type: ignore[operator]
        self._add_fault(db, clock, faulty, academic, "CRITICAL", "OPEN")
        start, end = _slot(clock)

        booking = booking_service.create(db, clock, academic, clear.equipment_id, start, end, "Test")
        assert booking.status == BookingStatus.CONFIRMED


class TestCancel:
    def test_owner_can_cancel_their_own_booking(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-13."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

        cancelled = booking_service.cancel(db, clock, academic, booking.id)

        assert cancelled.status == BookingStatus.CANCELLED
        assert cancelled.cancel_reason == CancelReason.USER_CANCELLED
        assert cancelled.cancelled_by == academic.id

    def test_another_academic_cannot_cancel_someone_elses_booking(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-13."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

        with pytest.raises(Forbidden):
            booking_service.cancel(db, clock, academic2, booking.id)

    def test_admin_can_cancel_anyones_booking(
        self, db: Session, clock: FixedClock, academic: Actor, admin: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-13."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

        cancelled = booking_service.cancel(db, clock, admin, booking.id)
        assert cancelled.status == BookingStatus.CANCELLED

    def test_technician_cannot_cancel_someone_elses_booking(
        self, db: Session, clock: FixedClock, academic: Actor, tech: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-13: only admins may cancel another user's booking, not technicians."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

        with pytest.raises(Forbidden):
            booking_service.cancel(db, clock, tech, booking.id)

    def test_cancelling_twice_is_a_conflict(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-14."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")
        booking_service.cancel(db, clock, academic, booking.id)

        with pytest.raises(Conflict):
            booking_service.cancel(db, clock, academic, booking.id)

    def test_technician_can_cancel_their_own_booking(
        self, db: Session, clock: FixedClock, tech: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-13: a technician may cancel only their own, so their own must succeed."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking = booking_service.create(db, clock, tech, equipment.equipment_id, start, end, "Test")

        cancelled = booking_service.cancel(db, clock, tech, booking.id)
        assert cancelled.status == BookingStatus.CANCELLED

    def test_cancelling_an_unknown_booking_is_not_found(
        self, db: Session, clock: FixedClock, admin: Actor
    ) -> None:
        """REQ-BOOK-13, error contract: unknown ID -> 404 (checked before ownership)."""
        with pytest.raises(NotFound):
            booking_service.cancel(db, clock, admin, 999_999)

    def test_cannot_cancel_a_booking_that_has_already_started(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        """REQ-BOOK-14: now >= start -> 409."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")
        clock.set(start)  # now == start: the booking has started

        with pytest.raises(Conflict):
            booking_service.cancel(db, clock, academic, booking.id)


class TestEquipmentSchedulePrivacy:
    """REQ-BOOK-15: academics see others' identity masked; staff see everyone's."""

    def test_academic_sees_their_own_identity_but_not_anothers(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        mine = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Mine")
        theirs = booking_service.create(
            db, clock, academic2, equipment.equipment_id, end, end + HOUR, "Theirs"
        )

        rows = dict(booking_service.equipment_schedule(db, clock, academic, equipment.equipment_id))

        assert rows[mine] is True
        assert rows[theirs] is False

    def test_technician_sees_everyones_identity(
        self, db: Session, clock: FixedClock, academic: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        start, end = _slot(clock)
        booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Test")

        rows = booking_service.equipment_schedule(db, clock, tech, equipment.equipment_id)

        assert all(show_identity for _, show_identity in rows)


class TestListBookings:
    """REQ-BOOK-11: scope=mine (default) returns the caller's own; scope=all is admin/technician only."""

    def _book_three(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, equipment: Equipment
    ) -> list[Booking]:
        """Created out of start order so the sort is actually tested."""

        def book(actor: Actor, days: int, purpose: str) -> Booking:
            start, end = _slot(clock, timedelta(days=days))
            return booking_service.create(db, clock, actor, equipment.equipment_id, start, end, purpose)  # type: ignore[arg-type]

        later = book(academic, 3, "Later")
        theirs = book(academic2, 2, "Theirs")
        earlier = book(academic, 1, "Earlier")
        return [later, theirs, earlier]

    def test_default_scope_returns_only_the_callers_bookings_sorted_by_start(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        later, _theirs, earlier = self._book_three(db, clock, academic, academic2, make_equipment())  # type: ignore[operator]

        result = booking_service.list_bookings(db, academic)

        assert [b.id for b in result] == [earlier.id, later.id]

    @pytest.mark.parametrize("role_fixture", ["admin", "tech"])
    def test_staff_scope_all_returns_every_booking_sorted_by_start(
        self,
        request: pytest.FixtureRequest,
        role_fixture: str,
        db: Session,
        clock: FixedClock,
        academic: Actor,
        academic2: Actor,
        make_equipment: object,
    ) -> None:
        later, theirs, earlier = self._book_three(db, clock, academic, academic2, make_equipment())  # type: ignore[operator]
        staff: Actor = request.getfixturevalue(role_fixture)

        result = booking_service.list_bookings(db, staff, scope="all")

        assert [b.id for b in result] == [earlier.id, theirs.id, later.id]

    def test_academic_scope_all_is_forbidden(self, db: Session, academic: Actor) -> None:
        with pytest.raises(Forbidden):
            booking_service.list_bookings(db, academic, scope="all")

    def test_caller_with_no_bookings_gets_an_empty_list(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking_service.create(db, clock, academic, equipment.equipment_id, *_slot(clock), "Not yours")

        assert booking_service.list_bookings(db, academic2) == []


class TestGetBooking:
    """REQ-BOOK-12: owner, any admin and any technician may view; another academic -> 403; unknown -> 404."""

    @pytest.mark.parametrize("viewer_fixture", ["academic", "admin", "tech"])
    def test_owner_and_staff_can_view(
        self,
        request: pytest.FixtureRequest,
        viewer_fixture: str,
        db: Session,
        clock: FixedClock,
        academic: Actor,
        make_equipment: object,
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, *_slot(clock), "Test")
        viewer: Actor = request.getfixturevalue(viewer_fixture)

        assert booking_service.get(db, viewer, booking.id).id == booking.id

    def test_another_academic_cannot_view(
        self, db: Session, clock: FixedClock, academic: Actor, academic2: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking = booking_service.create(db, clock, academic, equipment.equipment_id, *_slot(clock), "Test")

        with pytest.raises(Forbidden):
            booking_service.get(db, academic2, booking.id)

    def test_unknown_booking_is_not_found(self, db: Session, admin: Actor) -> None:
        with pytest.raises(NotFound):
            booking_service.get(db, admin, 999_999)
