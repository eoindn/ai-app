"""Component tests: app/services/maintenance.py + app/repositories/maintenance.py, real DB.

The interesting behaviour here all needs real rows: _require_technician checks a real User
row's role and is_active flag (REQ-MAINT-02); start/complete atomically update both the task
row and a real Equipment row in one commit (REQ-MAINT-05/06); completing a task on equipment
that is OUT_OF_SERVICE must leave it OUT_OF_SERVICE, which needs a real equipment row to prove.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.clock import FixedClock
from app.domain.enums import EquipmentStatus, MaintenanceStatus, Role
from app.domain.errors import Forbidden, IllegalTransition, NotFound, ValidationFailed
from app.repositories.models import MaintenanceTask, User
from app.services import maintenance as maintenance_service
from app.services.context import Actor


class TestScheduleAssigneeValidation:
    """REQ-MAINT-02: assignee must be an existing, active user with role technician."""

    def test_schedule_succeeds_for_an_active_technician(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )
        assert task.status == MaintenanceStatus.SCHEDULED
        assert task.assigned_technician_id == tech.id

    def test_schedule_rejects_an_academic_assignee(
        self, db: Session, clock: FixedClock, admin: Actor, academic: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        with pytest.raises(ValidationFailed) as exc:
            maintenance_service.schedule(
                db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), academic.id
            )
        assert exc.value.field == "assigned_technician_id"

    def test_schedule_rejects_an_inactive_technician(
        self, db: Session, clock: FixedClock, admin: Actor, make_equipment: object
    ) -> None:
        """This needs a real row: is_active cannot be expressed by a pure domain function."""
        equipment = make_equipment()  # type: ignore[operator]
        inactive = User(
            username="retired_tech",
            display_name="Retired Tech",
            role=Role.TECHNICIAN,
            password_hash="unused",
            is_active=False,
        )
        db.add(inactive)
        db.flush()

        with pytest.raises(ValidationFailed):
            maintenance_service.schedule(
                db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), inactive.id
            )

    def test_schedule_rejects_an_unknown_user_id(
        self, db: Session, clock: FixedClock, admin: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        with pytest.raises(ValidationFailed):
            maintenance_service.schedule(
                db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), 999999
            )

    def test_technician_cannot_schedule(
        self, db: Session, clock: FixedClock, tech: Actor, make_equipment: object
    ) -> None:
        """REQ-MAINT-01."""
        equipment = make_equipment()  # type: ignore[operator]
        with pytest.raises(Forbidden):
            maintenance_service.schedule(
                db, clock, tech, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
            )


class TestStartAtomicWithEquipmentStatus:
    """REQ-MAINT-05: task -> IN_PROGRESS and equipment -> UNDER_MAINTENANCE, same commit."""

    def test_starting_a_task_moves_both_task_and_equipment(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )

        started = maintenance_service.start(db, clock, tech, task.id)

        assert started.status == MaintenanceStatus.IN_PROGRESS
        assert started.started_at == clock.now()
        db.expire_all()
        assert equipment_status(db, equipment.equipment_id) == EquipmentStatus.UNDER_MAINTENANCE

    def test_other_technician_cannot_start_someone_elses_task(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, tech2: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )

        with pytest.raises(Forbidden):
            maintenance_service.start(db, clock, tech2, task.id)

    def test_admin_can_start_anyones_task(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )

        started = maintenance_service.start(db, clock, admin, task.id)
        assert started.status == MaintenanceStatus.IN_PROGRESS

    def test_starting_fails_if_equipment_is_not_available(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        """Equipment must be AVAILABLE for start_maintenance; if a booking already checked it
        out (BOOKED), starting the task must fail and roll back, leaving the task untouched."""
        equipment = make_equipment(status=EquipmentStatus.BOOKED)  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )

        with pytest.raises(IllegalTransition):
            maintenance_service.start(db, clock, tech, task.id)

        db.expire_all()
        assert maintenance_service.get(db, admin, task.id).status == MaintenanceStatus.SCHEDULED


class TestCompleteAtomicWithEquipmentStatus:
    """REQ-MAINT-06: equipment returns to AVAILABLE unless it was OUT_OF_SERVICE."""

    def test_completing_returns_equipment_to_available(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )
        maintenance_service.start(db, clock, tech, task.id)

        completed = maintenance_service.complete(db, clock, tech, task.id, "All done")

        assert completed.status == MaintenanceStatus.COMPLETED
        assert completed.completed_by == tech.id
        db.expire_all()
        assert equipment_status(db, equipment.equipment_id) == EquipmentStatus.AVAILABLE

    def test_completing_leaves_out_of_service_equipment_out_of_service(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        """REQ-MAINT-06: 'If it is OUT_OF_SERVICE, its status is left unchanged.'

        This models a task started while AVAILABLE, then equipment taken OUT_OF_SERVICE for
        an unrelated reason (e.g. a different fault) before the task is completed.
        """
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )
        maintenance_service.start(db, clock, tech, task.id)
        equipment.status = EquipmentStatus.OUT_OF_SERVICE
        db.flush()

        maintenance_service.complete(db, clock, tech, task.id, None)

        db.expire_all()
        assert equipment_status(db, equipment.equipment_id) == EquipmentStatus.OUT_OF_SERVICE

    def test_old_assignee_cannot_complete_after_reassignment(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, tech2: Actor, make_equipment: object
    ) -> None:
        """REQ-MAINT-04 interacting with REQ-MAINT-06: reassignment really does change who may work it."""
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )
        maintenance_service.start(db, clock, tech, task.id)
        maintenance_service.assign(db, admin, task.id, tech2.id)

        with pytest.raises(Forbidden):
            maintenance_service.complete(db, clock, tech, task.id, None)

        completed = maintenance_service.complete(db, clock, tech2, task.id, None)
        assert completed.status == MaintenanceStatus.COMPLETED


class TestCompleteRollsBackOnFailure:
    """REQ-DATA-05: completing a task changes the task and the equipment together, so if the
    commit fails neither change may survive. The failure is injected by making commit() raise."""

    def test_failed_commit_leaves_task_in_progress_and_equipment_under_maintenance(
        self,
        db: Session,
        clock: FixedClock,
        admin: Actor,
        tech: Actor,
        make_equipment: object,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )
        maintenance_service.start(db, clock, tech, task.id)

        def failing_commit() -> None:
            raise RuntimeError("simulated database failure")

        monkeypatch.setattr(db, "commit", failing_commit)
        with pytest.raises(RuntimeError):
            maintenance_service.complete(db, clock, tech, task.id, "All done")
        monkeypatch.undo()

        db.expire_all()
        reloaded = db.get(MaintenanceTask, task.id)
        assert reloaded is not None
        assert reloaded.status == MaintenanceStatus.IN_PROGRESS
        assert reloaded.completed_at is None
        assert equipment_status(db, equipment.equipment_id) == EquipmentStatus.UNDER_MAINTENANCE


class TestGetTask:
    def test_unknown_task_is_not_found(self, db: Session, admin: Actor) -> None:
        """Error contract (SPEC 1.3): unknown ID -> 404."""
        with pytest.raises(NotFound):
            maintenance_service.get(db, admin, 999_999)


class TestReassignment:
    """REQ-MAINT-04: only SCHEDULED or IN_PROGRESS tasks may be reassigned."""

    def test_reassigning_a_completed_task_is_illegal(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, tech2: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )
        maintenance_service.start(db, clock, tech, task.id)
        maintenance_service.complete(db, clock, tech, task.id, None)

        with pytest.raises(IllegalTransition):
            maintenance_service.assign(db, admin, task.id, tech2.id)

    def test_reassigning_a_cancelled_task_is_illegal(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, tech2: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )
        maintenance_service.cancel(db, admin, task.id)

        with pytest.raises(IllegalTransition):
            maintenance_service.assign(db, admin, task.id, tech2.id)

    def test_technician_cannot_reassign(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, tech2: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        task = maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Calibration", None, clock.now().date(), tech.id
        )

        with pytest.raises(Forbidden):
            maintenance_service.assign(db, tech, task.id, tech2.id)


class TestListTasksOverdueFilter:
    """REQ-MAINT-08/09: the overdue filter combines a DB query with the domain rule, using
    real due_date values and the injected clock — not something a pure unit test can see."""

    def test_overdue_filter_excludes_a_task_due_today(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        maintenance_service.schedule(
            db, clock, admin, equipment.equipment_id, "Due today", None, clock.now().date(), tech.id
        )

        overdue = maintenance_service.list_tasks(db, clock, admin, overdue=True)
        not_overdue = maintenance_service.list_tasks(db, clock, admin, overdue=False)

        assert overdue == []
        assert len(not_overdue) == 1

    def test_overdue_filter_includes_a_task_due_yesterday_once_clock_advances(
        self, db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: object
    ) -> None:
        equipment = make_equipment()  # type: ignore[operator]
        due = clock.now().date()
        maintenance_service.schedule(db, clock, admin, equipment.equipment_id, "Task", None, due, tech.id)
        clock.advance(timedelta(days=1))  # now strictly after due_date

        overdue = maintenance_service.list_tasks(db, clock, admin, overdue=True)

        assert len(overdue) == 1
        assert overdue[0].due_date == due


def equipment_status(db: Session, equipment_id: str) -> EquipmentStatus:
    from app.repositories import equipment as equipment_repo

    equipment = equipment_repo.get_by_public_id(db, equipment_id)
    assert equipment is not None
    status: EquipmentStatus = equipment.status
    return status
