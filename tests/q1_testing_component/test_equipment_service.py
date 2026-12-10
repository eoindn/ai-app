"""Component tests: app/services/equipment.py + app/repositories/equipment.py against a real DB.

These exercise behaviour that a pure domain unit test cannot see: a unique-constraint conflict,
a multi-table reference check across Booking/Fault/MaintenanceTask, a cascading delete of
status history, and SQL LIKE-wildcard escaping in search. REQ-INV-01..09, REQ-STAT-07.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.clock import FixedClock
from app.domain.enums import BookingStatus, EquipmentStatus, StatusEvent
from app.domain.errors import Conflict, Forbidden, NotFound
from app.repositories.models import Booking, Fault, MaintenanceTask
from app.services import equipment as equipment_service
from app.services.context import Actor


class TestCreate:
    def test_create_persists_and_starts_available(self, db: Session, clock: FixedClock, admin: Actor) -> None:
        """REQ-INV-01."""
        created = equipment_service.create(db, clock, admin, "EQ-80001", "Scope", "Lab 1", None)

        assert created.status == EquipmentStatus.AVAILABLE
        db.expire_all()
        reloaded = equipment_service.load(db, "EQ-80001")
        assert reloaded.name == "Scope"

    def test_duplicate_equipment_id_is_a_conflict(self, db: Session, clock: FixedClock, admin: Actor) -> None:
        """REQ-INV-02: the check is against real persisted rows, not an in-memory set."""
        equipment_service.create(db, clock, admin, "EQ-80002", "Scope", "Lab 1", None)

        with pytest.raises(Conflict):
            equipment_service.create(db, clock, admin, "EQ-80002", "Different name", "Lab 2", None)

    def test_empty_description_is_stored_as_null(self, db: Session, clock: FixedClock, admin: Actor) -> None:
        """REQ-INV section 6.2: 'empty or whitespace-only is stored as null'.

        Whitespace-stripping is the API/web schema's job (Pydantic str_strip_whitespace=True
        on EquipmentCreateIn/EquipmentUpdateIn), not the service's: both real entry points
        (app/api/routes.py, app/web/routes.py) strip before calling this service, so the
        service only ever receives an already-trimmed string. It still must turn "" into None.
        """
        created = equipment_service.create(db, clock, admin, "EQ-80003", "Scope", "Lab 1", "")
        assert created.description is None

    def test_technician_cannot_create(self, db: Session, clock: FixedClock, tech: Actor) -> None:
        """REQ-INV-09."""
        with pytest.raises(Forbidden):
            equipment_service.create(db, clock, tech, "EQ-80004", "Scope", "Lab 1", None)


class TestGet:
    """REQ-INV-04: any authenticated user can view one record; unknown ID -> 404."""

    @pytest.mark.parametrize("viewer_fixture", ["admin", "tech", "academic"])
    def test_every_role_can_view_a_record(
        self, request: pytest.FixtureRequest, viewer_fixture: str, db: Session, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        viewer: Actor = request.getfixturevalue(viewer_fixture)

        assert equipment_service.get_equipment(db, viewer, equipment.equipment_id).id == equipment.id

    def test_unknown_equipment_is_not_found(self, db: Session, academic: Actor) -> None:
        with pytest.raises(NotFound):
            equipment_service.get_equipment(db, academic, "EQ-00000")


class TestUpdate:
    def test_partial_update_leaves_other_fields_untouched(
        self, db: Session, clock: FixedClock, admin: Actor, make_equipment: object
    ) -> None:
        """REQ-INV-05."""
        equipment = make_equipment(name="Original name", location="Original lab")  # type: ignore[operator]
        clock.advance(timedelta(hours=1))

        updated = equipment_service.update(db, clock, admin, equipment.equipment_id, {"name": "New name"})

        assert updated.name == "New name"
        assert updated.location == "Original lab"
        assert updated.updated_at == clock.now()

    def test_location_and_description_can_be_updated(
        self, db: Session, clock: FixedClock, admin: Actor, make_equipment: object
    ) -> None:
        """REQ-INV-05."""
        equipment = make_equipment(name="Keep me")  # type: ignore[operator]

        updated = equipment_service.update(
            db, clock, admin, equipment.equipment_id, {"location": "New lab", "description": "New text"}
        )

        db.expire_all()
        assert updated.location == "New lab"
        assert updated.description == "New text"
        assert updated.name == "Keep me"

    def test_updating_description_to_empty_stores_null(
        self, db: Session, clock: FixedClock, admin: Actor, make_equipment: object
    ) -> None:
        """REQ-INV-05 / section 6.2: an empty description is stored as null, not as ''."""
        equipment = make_equipment(description="Old text")  # type: ignore[operator]

        updated = equipment_service.update(db, clock, admin, equipment.equipment_id, {"description": ""})

        assert updated.description is None

    def test_empty_changes_returns_unchanged_and_does_not_touch_updated_at(
        self, db: Session, clock: FixedClock, admin: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        original_updated_at = equipment.updated_at
        clock.advance(timedelta(hours=1))

        result = equipment_service.update(db, clock, admin, equipment.equipment_id, {})

        assert result.updated_at == original_updated_at

    def test_unknown_equipment_is_not_found(self, db: Session, clock: FixedClock, admin: Actor) -> None:
        with pytest.raises(NotFound):
            equipment_service.update(db, clock, admin, "EQ-00000", {"name": "X"})


class TestDeleteReferenceBlocking:
    """REQ-INV-06: delete is blocked by *any* booking, fault or maintenance task, in any status."""

    def test_delete_blocked_by_a_cancelled_booking(
        self, db: Session, clock: FixedClock, admin: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        booking = Booking(
            equipment_pk=equipment.id,
            user_id=academic.id,
            start=clock.now() + timedelta(days=1),
            end=clock.now() + timedelta(days=1, hours=1),
            purpose="Test",
            status=BookingStatus.CANCELLED,
            created_at=clock.now(),
        )
        db.add(booking)
        db.flush()

        with pytest.raises(Conflict):
            equipment_service.delete(db, admin, equipment.equipment_id)

    def test_delete_blocked_by_a_resolved_fault(
        self, db: Session, clock: FixedClock, admin: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        db.add(
            Fault(
                equipment_pk=equipment.id,
                title="Old fault",
                description="Already fixed a while ago.",
                severity="LOW",
                status="RESOLVED",
                reported_by=academic.id,
                reported_at=clock.now(),
            )
        )
        db.flush()

        with pytest.raises(Conflict):
            equipment_service.delete(db, admin, equipment.equipment_id)

    def test_delete_blocked_by_a_completed_maintenance_task(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        db.add(
            MaintenanceTask(
                equipment_pk=equipment.id,
                title="Old task",
                due_date=clock.now().date(),
                assigned_technician_id=tech.id,
                status="COMPLETED",
                created_by=admin.id,
                created_at=clock.now(),
            )
        )
        db.flush()

        with pytest.raises(Conflict):
            equipment_service.delete(db, admin, equipment.equipment_id)

    def test_unreferenced_equipment_can_be_deleted(
        self, db: Session, admin: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        equipment_id = equipment.equipment_id

        equipment_service.delete(db, admin, equipment_id)

        with pytest.raises(NotFound):
            equipment_service.load(db, equipment_id)

    def test_delete_removes_status_history_rows(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        """REQ-INV-06: 'deleting also removes the equipment's status history'."""
        equipment = make_equipment()  # type: ignore[operator]
        equipment_service.apply_transition(
            db, clock, tech, equipment, StatusEvent.TAKE_OUT_OF_SERVICE, "x" * 10
        )
        db.commit()
        assert equipment_service.history(db, admin, equipment.equipment_id)

        equipment_service.delete(db, admin, equipment.equipment_id)

        from sqlalchemy import select

        from app.repositories.models import StatusChange

        remaining = db.scalars(select(StatusChange).where(StatusChange.equipment_pk == equipment.id)).all()
        assert list(remaining) == []

    def test_technician_cannot_delete(self, db: Session, tech: Actor, make_equipment: object) -> None:
        """REQ-INV-09."""
        equipment = make_equipment()  # type: ignore[operator]
        with pytest.raises(Forbidden):
            equipment_service.delete(db, tech, equipment.equipment_id)


class TestSearch:
    """REQ-INV-07: search hits a real SQL LIKE query, including wildcard escaping."""

    def test_percent_in_query_is_matched_literally_not_as_a_wildcard(
        self, db: Session, admin: Actor, make_equipment: object
    ) -> None:
        make_equipment(name="100% Pure Lab Item")  # type: ignore[operator]
        make_equipment(name="Totally unrelated item")  # type: ignore[operator]

        total, items = equipment_service.search(db, admin, q="100%")

        assert total == 1
        assert items[0].name == "100% Pure Lab Item"

    def test_underscore_in_query_is_matched_literally_not_as_a_wildcard(
        self, db: Session, admin: Actor, make_equipment: object
    ) -> None:
        make_equipment(name="under_score_name")  # type: ignore[operator]
        make_equipment(name="underAscoreAname")  # type: ignore[operator]

        total, items = equipment_service.search(db, admin, q="under_score")

        assert total == 1
        assert items[0].name == "under_score_name"

    def test_search_is_case_insensitive_across_id_name_and_location(
        self, db: Session, admin: Actor, make_equipment: object
    ) -> None:
        make_equipment(name="Special Microscope", location="Chem Lab")  # type: ignore[operator]

        total, _ = equipment_service.search(db, admin, q="MICROSCOPE")
        assert total == 1
        total, _ = equipment_service.search(db, admin, q="chem lab")
        assert total == 1

    def test_status_filter_is_exact(self, db: Session, admin: Actor, make_equipment: object) -> None:
        make_equipment(status=EquipmentStatus.OUT_OF_SERVICE)  # type: ignore[operator]
        make_equipment(status=EquipmentStatus.AVAILABLE)  # type: ignore[operator]

        total, items = equipment_service.search(db, admin, status=EquipmentStatus.OUT_OF_SERVICE)

        assert total == 1
        assert items[0].status == EquipmentStatus.OUT_OF_SERVICE

    def test_pagination_total_counts_matches_before_limit_and_offset(
        self, db: Session, admin: Actor, make_equipment: object
    ) -> None:
        for _ in range(5):
            make_equipment()  # type: ignore[operator]

        total, items = equipment_service.search(db, admin, limit=2, offset=0)

        assert total == 5
        assert len(items) == 2

    def test_results_sorted_by_equipment_id_ascending(
        self, db: Session, admin: Actor, make_equipment: object
    ) -> None:
        for _ in range(4):
            make_equipment()  # type: ignore[operator]

        _, items = equipment_service.search(db, admin, limit=100)

        ids = [i.equipment_id for i in items]
        assert ids == sorted(ids)

    def test_academic_can_search(self, db: Session, academic: Actor, make_equipment: object) -> None:
        """REQ-INV-04: view/search is open to all roles."""
        make_equipment()  # type: ignore[operator]
        total, _ = equipment_service.search(db, academic)
        assert total == 1
