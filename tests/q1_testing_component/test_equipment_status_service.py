"""Component tests: app/services/equipment.py status-change path against a real DB.

Covers check_out (needs a real, currently-active Booking row) and take_out_of_service's
cascading cancellation of future bookings, both committed atomically. REQ-STAT-02..07,
REQ-BOOK-16 is not in scope here (that's concurrency, covered separately); this is the
single-request multi-row-commit behaviour. A unit test cannot see any of this: it needs
real Booking rows, a real StatusChange table and a real transaction.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.clock import FixedClock
from app.domain.enums import BookingStatus, CancelReason, EquipmentStatus, StatusEvent
from app.domain.errors import Conflict, Forbidden, IllegalTransition, NotFound, ValidationFailed
from app.repositories.models import Booking, Equipment
from app.services import bookings as booking_service
from app.services import equipment as equipment_service
from app.services.context import Actor

HOUR = timedelta(hours=1)


def _add_booking(
    db: Session, equipment: Equipment, actor: Actor, clock: FixedClock, offset: timedelta
) -> Booking:
    start = clock.now() + offset
    booking = Booking(
        equipment_pk=equipment.id,
        user_id=actor.id,
        start=start,
        end=start + HOUR,
        purpose="Test",
        status=BookingStatus.CONFIRMED,
        created_at=clock.now(),
    )
    db.add(booking)
    db.flush()
    return booking


class TestCheckOut:
    """REQ-STAT-05: check_out requires a CONFIRMED booking, for this equipment, active now."""

    def test_check_out_succeeds_with_an_active_booking(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking = _add_booking(db, equipment, academic, clock, timedelta(0))  # starts now

        result = equipment_service.change_status(
            db, clock, tech, equipment.equipment_id, StatusEvent.CHECK_OUT, booking_id=booking.id
        )

        assert result.status == EquipmentStatus.BOOKED

    def test_check_out_fails_for_a_future_booking(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking = _add_booking(db, equipment, academic, clock, timedelta(hours=2))

        with pytest.raises(Conflict):
            equipment_service.change_status(
                db, clock, tech, equipment.equipment_id, StatusEvent.CHECK_OUT, booking_id=booking.id
            )

    def test_check_out_fails_for_a_booking_on_different_equipment(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        target = make_equipment()  # type: ignore[operator]
        other = make_equipment()  # type: ignore[operator]
        booking = _add_booking(db, other, academic, clock, timedelta(0))

        with pytest.raises(Conflict):
            equipment_service.change_status(
                db, clock, tech, target.equipment_id, StatusEvent.CHECK_OUT, booking_id=booking.id
            )

    def test_check_out_fails_for_a_cancelled_booking(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking = _add_booking(db, equipment, academic, clock, timedelta(0))
        booking.status = BookingStatus.CANCELLED
        db.flush()

        with pytest.raises(Conflict):
            equipment_service.change_status(
                db, clock, tech, equipment.equipment_id, StatusEvent.CHECK_OUT, booking_id=booking.id
            )

    def test_check_out_without_booking_id_is_a_validation_error(
        self, db: Session, clock: FixedClock, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        with pytest.raises(ValidationFailed):
            equipment_service.change_status(db, clock, tech, equipment.equipment_id, StatusEvent.CHECK_OUT)

    def test_check_out_with_unknown_booking_id_is_not_found(
        self, db: Session, clock: FixedClock, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        with pytest.raises(NotFound):
            equipment_service.change_status(
                db, clock, tech, equipment.equipment_id, StatusEvent.CHECK_OUT, booking_id=999999
            )

    def test_check_out_illegal_from_wrong_state_reports_illegal_transition_not_conflict(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        """Legality is checked before the booking lookup, so a BOOKED item gives the right error."""
        equipment = make_equipment(status=EquipmentStatus.BOOKED)  # type: ignore[operator]
        booking = _add_booking(db, equipment, academic, clock, timedelta(0))

        with pytest.raises(IllegalTransition):
            equipment_service.change_status(
                db, clock, tech, equipment.equipment_id, StatusEvent.CHECK_OUT, booking_id=booking.id
            )

    def test_academic_cannot_check_out_equipment(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: object
    ) -> None:
        """REQ-STAT-03."""
        equipment = make_equipment()  # type: ignore[operator]
        booking = _add_booking(db, equipment, academic, clock, timedelta(0))
        with pytest.raises(Forbidden):
            equipment_service.change_status(
                db, clock, academic, equipment.equipment_id, StatusEvent.CHECK_OUT, booking_id=booking.id
            )


class TestManualEventGuards:
    """REQ-STAT-04: maintenance-only events are rejected here; REQ-STAT-03: role is checked per event."""

    @pytest.mark.parametrize("event", [StatusEvent.START_MAINTENANCE, StatusEvent.COMPLETE_MAINTENANCE])
    def test_maintenance_only_events_are_a_validation_error(
        self, event: StatusEvent, db: Session, clock: FixedClock, admin: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]

        with pytest.raises(ValidationFailed) as exc:
            equipment_service.change_status(db, clock, admin, equipment.equipment_id, event)

        assert exc.value.field == "event"
        db.expire_all()
        assert equipment.status == EquipmentStatus.AVAILABLE

    def test_technician_cannot_return_equipment_to_service(
        self, db: Session, clock: FixedClock, tech: Actor, make_equipment: object
    ) -> None:
        """T8 is admin-only: a technician passes the general status permission but not this event."""
        equipment = make_equipment(status=EquipmentStatus.OUT_OF_SERVICE)  # type: ignore[operator]

        with pytest.raises(Forbidden):
            equipment_service.change_status(
                db, clock, tech, equipment.equipment_id, StatusEvent.RETURN_TO_SERVICE
            )

        db.expire_all()
        assert equipment.status == EquipmentStatus.OUT_OF_SERVICE


class TestTakeOutOfServiceCascade:
    """REQ-STAT-06: future CONFIRMED bookings are cancelled in the same transaction."""

    def test_future_confirmed_bookings_are_cancelled(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        future = _add_booking(db, equipment, academic, clock, timedelta(days=1))

        equipment_service.change_status(
            db, clock, tech, equipment.equipment_id, StatusEvent.TAKE_OUT_OF_SERVICE, reason="Fault found"
        )

        db.expire_all()
        reloaded = db.get(Booking, future.id)
        assert reloaded is not None
        assert reloaded.status == BookingStatus.CANCELLED
        assert reloaded.cancel_reason == CancelReason.EQUIPMENT_OUT_OF_SERVICE
        assert reloaded.cancelled_by == tech.id

    def test_past_bookings_ending_before_now_are_left_alone(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        past = _add_booking(db, equipment, academic, clock, timedelta(hours=-5))
        past.status = BookingStatus.CONFIRMED
        db.flush()

        equipment_service.change_status(
            db, clock, tech, equipment.equipment_id, StatusEvent.TAKE_OUT_OF_SERVICE, reason="Fault found"
        )

        db.expire_all()
        reloaded = db.get(Booking, past.id)
        assert reloaded is not None
        assert reloaded.status == BookingStatus.CONFIRMED

    def test_already_cancelled_bookings_are_not_touched_again(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking = _add_booking(db, equipment, academic, clock, timedelta(days=1))
        booking.status = BookingStatus.CANCELLED
        booking.cancel_reason = CancelReason.USER_CANCELLED
        db.flush()

        equipment_service.change_status(
            db, clock, tech, equipment.equipment_id, StatusEvent.TAKE_OUT_OF_SERVICE, reason="Fault found"
        )

        db.expire_all()
        reloaded = db.get(Booking, booking.id)
        assert reloaded is not None
        assert reloaded.cancel_reason == CancelReason.USER_CANCELLED

    def test_multiple_future_bookings_are_all_cancelled_in_one_commit(
        self, db: Session, clock: FixedClock, tech: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        b1 = _add_booking(db, equipment, academic, clock, timedelta(days=1))
        b2 = _add_booking(db, equipment, academic, clock, timedelta(days=2))
        b3 = _add_booking(db, equipment, academic, clock, timedelta(days=3))

        equipment_service.change_status(
            db, clock, tech, equipment.equipment_id, StatusEvent.TAKE_OUT_OF_SERVICE, reason="Fault found"
        )

        db.expire_all()
        for b in (b1, b2, b3):
            reloaded = db.get(Booking, b.id)
            assert reloaded is not None and reloaded.status == BookingStatus.CANCELLED

    def test_cancelled_bookings_can_be_rebooked_once_equipment_returns_to_service(
        self,
        db: Session,
        clock: FixedClock,
        tech: Actor,
        admin: Actor,
        academic: Actor,
        make_equipment: object,
    ) -> None:
        """Checks the cascade doesn't leave the slot permanently blocked."""
        equipment = make_equipment()  # type: ignore[operator]
        start, end = clock.now() + timedelta(days=1), clock.now() + timedelta(days=1, hours=1)
        _add_booking(db, equipment, academic, clock, timedelta(days=1))

        equipment_service.change_status(
            db, clock, tech, equipment.equipment_id, StatusEvent.TAKE_OUT_OF_SERVICE, reason="Fault found"
        )
        equipment_service.change_status(
            db, clock, admin, equipment.equipment_id, StatusEvent.RETURN_TO_SERVICE
        )

        rebooked = booking_service.create(db, clock, academic, equipment.equipment_id, start, end, "Again")
        assert rebooked.status == BookingStatus.CONFIRMED


class TestHistory:
    def test_history_records_every_transition_newest_first(
        self, db: Session, clock: FixedClock, tech: Actor, admin: Actor, make_equipment: object
    ) -> None:
        """REQ-STAT-07."""
        equipment = make_equipment()  # type: ignore[operator]
        equipment_service.change_status(
            db, clock, tech, equipment.equipment_id, StatusEvent.TAKE_OUT_OF_SERVICE, reason="Broke"
        )
        equipment_service.change_status(
            db, clock, admin, equipment.equipment_id, StatusEvent.RETURN_TO_SERVICE
        )

        rows = equipment_service.history(db, admin, equipment.equipment_id)

        assert [r.to_status for r in rows] == [EquipmentStatus.AVAILABLE, EquipmentStatus.OUT_OF_SERVICE]
        assert rows[1].reason == "Broke"
        assert rows[1].user_id == tech.id
        assert rows[0].user_id == admin.id
