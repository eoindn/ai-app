"""Component tests: app/services/faults.py + app/repositories/faults.py against a real DB (#53).

tests/q1_testing_unit/test_faults.py already checks the pure transition table (next_fault_status).
These tests check what only a real database shows: rows are written with the right reporter and
clock time, filters and ordering are applied by the SQL query, the role check happens before the
state check, a rejected change leaves the stored row untouched, and reporting a fault never
touches the equipment row (REQ-FAULT-06).

Field length rules (SPEC 6.4) are not enforced by the service: they live in the API request
models, so TestFaultRequestValidation tests those models directly with boundary values.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import FaultCreateIn, FaultResolveIn
from app.clock import FixedClock
from app.domain.enums import EquipmentStatus, FaultSeverity, FaultStatus
from app.domain.errors import Forbidden, IllegalTransition, NotFound
from app.repositories.models import Equipment, Fault
from app.services import faults as fault_service
from app.services.context import Actor

MakeEquipment = Callable[..., Equipment]


@pytest.fixture
def make_fault(db: Session, clock: FixedClock, make_equipment: MakeEquipment) -> Callable[..., Fault]:
    """Inserts a Fault row directly in any status, so every row of the decision table can be set up
    without walking the lifecycle through the service under test."""

    def _make(
        reporter: Actor,
        status: FaultStatus = FaultStatus.OPEN,
        severity: FaultSeverity = FaultSeverity.MEDIUM,
        equipment: Equipment | None = None,
    ) -> Fault:
        fault = Fault(
            equipment_pk=(equipment or make_equipment()).id,
            title="Test fault",
            description="A fault inserted for a component test.",
            severity=severity,
            status=status,
            reported_by=reporter.id,
            reported_at=clock.now(),
        )
        db.add(fault)
        db.flush()
        return fault

    return _make


def _report(db: Session, clock: FixedClock, actor: Actor, equipment: Equipment, **kw: object) -> Fault:
    fields: dict[str, object] = {
        "title": "Display flicker",
        "description": "Screen flickers on start-up.",
        "severity": FaultSeverity.LOW,
    }
    fields.update(kw)
    return fault_service.report(db, clock, actor, equipment.equipment_id, **fields)  # type: ignore[arg-type]


class TestReport:
    @pytest.mark.parametrize("reporter_fixture", ["admin", "tech", "academic"])
    def test_any_role_can_report_and_the_row_is_open_with_reporter_and_time(
        self,
        request: pytest.FixtureRequest,
        reporter_fixture: str,
        db: Session,
        clock: FixedClock,
        make_equipment: MakeEquipment,
    ) -> None:
        """REQ-FAULT-01."""
        reporter: Actor = request.getfixturevalue(reporter_fixture)
        equipment = make_equipment()

        fault = _report(db, clock, reporter, equipment)

        db.expire_all()
        stored = db.get(Fault, fault.id)
        assert stored is not None
        assert stored.status == FaultStatus.OPEN
        assert stored.reported_by == reporter.id
        assert stored.reported_at.replace(tzinfo=None) == clock.now().replace(tzinfo=None)
        assert stored.equipment_pk == equipment.id
        assert stored.resolved_at is None and stored.resolved_by is None

    def test_unknown_equipment_is_not_found_and_no_row_is_written(
        self, db: Session, clock: FixedClock, academic: Actor
    ) -> None:
        """REQ-FAULT-02."""
        with pytest.raises(NotFound):
            fault_service.report(
                db, clock, academic, "EQ-00000", "Title", "Long enough text.", FaultSeverity.LOW
            )

        assert db.scalars(select(Fault)).all() == []

    @pytest.mark.parametrize("equipment_status", list(EquipmentStatus))
    @pytest.mark.parametrize("severity", list(FaultSeverity))
    def test_reporting_works_in_any_status_and_never_changes_equipment_status(
        self,
        equipment_status: EquipmentStatus,
        severity: FaultSeverity,
        db: Session,
        clock: FixedClock,
        academic: Actor,
        make_equipment: MakeEquipment,
    ) -> None:
        """REQ-FAULT-02 (any status) and REQ-FAULT-06 / OD-9 (no automatic status change), all
        4 equipment statuses x 4 severities. CRITICAL on AVAILABLE is the case most likely to be
        "helpfully" automated, so the full grid is cheap insurance."""
        equipment = make_equipment(status=equipment_status)
        updated_at_before = equipment.updated_at

        _report(db, clock, academic, equipment, severity=severity)

        db.expire_all()
        reloaded = db.get(Equipment, equipment.id)
        assert reloaded is not None
        assert reloaded.status == equipment_status
        assert reloaded.updated_at == updated_at_before


class TestListAndGet:
    """REQ-FAULT-03: any role can list (filters: status, severity, equipment_id) and view one fault;
    results are sorted by reported_at ascending."""

    def test_list_is_sorted_oldest_first_regardless_of_insert_order(
        self, db: Session, clock: FixedClock, academic: Actor, make_equipment: MakeEquipment
    ) -> None:
        equipment = make_equipment()
        clock.advance(timedelta(hours=2))
        newest = _report(db, clock, academic, equipment)
        clock.set(clock.now() - timedelta(hours=2))
        oldest = _report(db, clock, academic, equipment)
        clock.advance(timedelta(hours=1))
        middle = _report(db, clock, academic, equipment)

        result = fault_service.list_faults(db, academic)

        assert [f.id for f in result] == [oldest.id, middle.id, newest.id]

    def test_status_filter(self, db: Session, academic: Actor, make_fault: Callable[..., Fault]) -> None:
        open_fault = make_fault(academic, FaultStatus.OPEN)
        make_fault(academic, FaultStatus.IN_PROGRESS)
        make_fault(academic, FaultStatus.RESOLVED)

        result = fault_service.list_faults(db, academic, status=FaultStatus.OPEN)

        assert [f.id for f in result] == [open_fault.id]

    def test_severity_filter(self, db: Session, academic: Actor, make_fault: Callable[..., Fault]) -> None:
        make_fault(academic, severity=FaultSeverity.LOW)
        critical = make_fault(academic, severity=FaultSeverity.CRITICAL)

        result = fault_service.list_faults(db, academic, severity=FaultSeverity.CRITICAL)

        assert [f.id for f in result] == [critical.id]

    def test_equipment_filter(
        self,
        db: Session,
        academic: Actor,
        make_fault: Callable[..., Fault],
        make_equipment: MakeEquipment,
    ) -> None:
        target = make_equipment()
        mine = make_fault(academic, equipment=target)
        make_fault(academic)  # on other equipment

        result = fault_service.list_faults(db, academic, equipment_id=target.equipment_id)

        assert [f.id for f in result] == [mine.id]

    def test_filters_combine_with_and(
        self,
        db: Session,
        academic: Actor,
        make_fault: Callable[..., Fault],
        make_equipment: MakeEquipment,
    ) -> None:
        target = make_equipment()
        match = make_fault(academic, FaultStatus.OPEN, FaultSeverity.HIGH, target)
        make_fault(academic, FaultStatus.OPEN, FaultSeverity.LOW, target)  # wrong severity
        make_fault(academic, FaultStatus.RESOLVED, FaultSeverity.HIGH, target)  # wrong status
        make_fault(academic, FaultStatus.OPEN, FaultSeverity.HIGH)  # wrong equipment

        result = fault_service.list_faults(
            db, academic, FaultStatus.OPEN, FaultSeverity.HIGH, target.equipment_id
        )

        assert [f.id for f in result] == [match.id]

    def test_filter_by_unknown_equipment_is_not_found(self, db: Session, academic: Actor) -> None:
        with pytest.raises(NotFound):
            fault_service.list_faults(db, academic, equipment_id="EQ-00000")

    def test_empty_database_lists_nothing(self, db: Session, academic: Actor) -> None:
        assert fault_service.list_faults(db, academic) == []

    @pytest.mark.parametrize("viewer_fixture", ["admin", "tech", "academic"])
    def test_any_role_can_view_one_fault(
        self,
        request: pytest.FixtureRequest,
        viewer_fixture: str,
        db: Session,
        academic: Actor,
        make_fault: Callable[..., Fault],
    ) -> None:
        fault = make_fault(academic)
        viewer: Actor = request.getfixturevalue(viewer_fixture)

        assert fault_service.get(db, viewer, fault.id).id == fault.id

    def test_unknown_fault_is_not_found(self, db: Session, academic: Actor) -> None:
        with pytest.raises(NotFound):
            fault_service.get(db, academic, 999_999)


# Decision table for REQ-FAULT-04 (SPEC 3.2): role x current status x event.
# Role is checked before state, so an academic gets 403 even where the transition is also illegal.
_OK, _403, _409 = "ok", Forbidden, IllegalTransition
_DECISION_TABLE = [
    # role       from                     event      expected
    ("admin", FaultStatus.OPEN, "start", _OK),
    ("tech", FaultStatus.OPEN, "start", _OK),
    ("academic", FaultStatus.OPEN, "start", _403),
    ("admin", FaultStatus.IN_PROGRESS, "start", _409),
    ("tech", FaultStatus.IN_PROGRESS, "start", _409),
    ("academic", FaultStatus.IN_PROGRESS, "start", _403),
    ("admin", FaultStatus.RESOLVED, "start", _409),
    ("tech", FaultStatus.RESOLVED, "start", _409),
    ("academic", FaultStatus.RESOLVED, "start", _403),
    ("admin", FaultStatus.OPEN, "resolve", _409),
    ("tech", FaultStatus.OPEN, "resolve", _409),
    ("academic", FaultStatus.OPEN, "resolve", _403),
    ("admin", FaultStatus.IN_PROGRESS, "resolve", _OK),
    ("tech", FaultStatus.IN_PROGRESS, "resolve", _OK),
    ("academic", FaultStatus.IN_PROGRESS, "resolve", _403),
    ("admin", FaultStatus.RESOLVED, "resolve", _409),
    ("tech", FaultStatus.RESOLVED, "resolve", _409),
    ("academic", FaultStatus.RESOLVED, "resolve", _403),
]


class TestLifecycleDecisionTable:
    """REQ-FAULT-04: only admin/technician may change status (academic -> 403); illegal -> 409."""

    @pytest.mark.parametrize(("role_fixture", "current", "event", "expected"), _DECISION_TABLE)
    def test_transition(
        self,
        request: pytest.FixtureRequest,
        role_fixture: str,
        current: FaultStatus,
        event: str,
        expected: object,
        db: Session,
        clock: FixedClock,
        academic2: Actor,
        make_fault: Callable[..., Fault],
    ) -> None:
        fault = make_fault(academic2, current)
        db.commit()  # persist the starting state so the rollback below can only undo the action
        actor: Actor = request.getfixturevalue(role_fixture)

        def act() -> Fault:
            if event == "start":
                return fault_service.start(db, actor, fault.id)
            return fault_service.resolve(db, clock, actor, fault.id, "Replaced the fuse.")

        if expected == _OK:
            target = FaultStatus.IN_PROGRESS if event == "start" else FaultStatus.RESOLVED
            assert act().status == target
        else:
            assert isinstance(expected, type)
            with pytest.raises(expected):
                act()
            db.rollback()
            db.expire_all()
            reloaded = db.get(Fault, fault.id)
            assert reloaded is not None
            assert reloaded.status == current, "a rejected change must leave the stored row untouched"

    @pytest.mark.parametrize("event", ["start", "resolve"])
    def test_unknown_fault_is_not_found(
        self, event: str, db: Session, clock: FixedClock, tech: Actor
    ) -> None:
        with pytest.raises(NotFound):
            if event == "start":
                fault_service.start(db, tech, 999_999)
            else:
                fault_service.resolve(db, clock, tech, 999_999, "Replaced the fuse.")


class TestResolveRecordsDetails:
    def test_resolve_persists_notes_resolver_and_clock_time(
        self,
        db: Session,
        clock: FixedClock,
        academic: Actor,
        tech: Actor,
        make_fault: Callable[..., Fault],
    ) -> None:
        """REQ-FAULT-05: notes, resolved_by and resolved_at (the injected clock, not the report time)."""
        fault = make_fault(academic, FaultStatus.IN_PROGRESS)
        reported_at = fault.reported_at
        clock.advance(timedelta(hours=3))

        fault_service.resolve(db, clock, tech, fault.id, "Replaced the fuse.")

        db.expire_all()
        stored = db.get(Fault, fault.id)
        assert stored is not None
        assert stored.status == FaultStatus.RESOLVED
        assert stored.resolution_notes == "Replaced the fuse."
        assert stored.resolved_by == tech.id
        assert stored.resolved_at is not None
        assert stored.resolved_at.replace(tzinfo=None) == clock.now().replace(tzinfo=None)
        assert stored.reported_at == reported_at
        assert stored.reported_by == academic.id

    def test_full_lifecycle_through_the_service(
        self, db: Session, clock: FixedClock, academic: Actor, tech: Actor, make_equipment: MakeEquipment
    ) -> None:
        """REQ-FAULT-01, 04, 05 end to end, and the fault drops out of the outstanding list."""
        fault = _report(db, clock, academic, make_equipment())
        fault_service.start(db, tech, fault.id)
        fault_service.resolve(db, clock, tech, fault.id, "Replaced the fuse.")

        outstanding = fault_service.list_faults(db, academic, status=FaultStatus.OPEN) + (
            fault_service.list_faults(db, academic, status=FaultStatus.IN_PROGRESS)
        )
        assert outstanding == []


class TestFaultRequestValidation:
    """SPEC 6.4 boundaries, enforced by the API request models. Whitespace is stripped first and
    lengths count characters (SPEC 1.2)."""

    @pytest.mark.parametrize(
        ("notes", "valid"),
        [
            ("x" * 4, False),
            ("x" * 5, True),
            ("x" * 1000, True),
            ("x" * 1001, False),
            ("   " + "x" * 4 + "   ", False),  # 4 after stripping
            ("é" * 5, True),  # 5 characters, 10 bytes
            ("", False),
        ],
        ids=["4", "5", "1000", "1001", "4-after-strip", "5-multibyte", "empty"],
    )
    def test_resolution_notes_length(self, notes: str, valid: bool) -> None:
        """REQ-FAULT-05: 5-1000 characters."""
        if valid:
            assert FaultResolveIn(resolution_notes=notes).resolution_notes == notes.strip()
        else:
            with pytest.raises(ValidationError):
                FaultResolveIn(resolution_notes=notes)

    def test_resolution_notes_is_required(self) -> None:
        with pytest.raises(ValidationError):
            FaultResolveIn.model_validate({})

    @pytest.mark.parametrize(
        ("field", "length", "valid"),
        [
            ("title", 2, False),
            ("title", 3, True),
            ("title", 100, True),
            ("title", 101, False),
            ("description", 9, False),
            ("description", 10, True),
            ("description", 1000, True),
            ("description", 1001, False),
        ],
    )
    def test_title_and_description_length(self, field: str, length: int, valid: bool) -> None:
        body: dict[str, object] = {
            "equipment_id": "EQ-00001",
            "title": "Title",
            "description": "Long enough text.",
            "severity": "LOW",
            field: "y" * length,
        }
        if valid:
            FaultCreateIn.model_validate(body)
        else:
            with pytest.raises(ValidationError):
                FaultCreateIn.model_validate(body)

    @pytest.mark.parametrize("severity", ["low", "SEVERE", "", None])
    def test_unknown_severity_is_rejected(self, severity: object) -> None:
        with pytest.raises(ValidationError):
            FaultCreateIn.model_validate(
                {
                    "equipment_id": "EQ-00001",
                    "title": "Title",
                    "description": "Long enough text.",
                    "severity": severity,
                }
            )

    def test_status_cannot_be_set_when_reporting(self) -> None:
        """REQ-FAULT-01: a new fault always starts OPEN; extra fields are rejected, not ignored."""
        with pytest.raises(ValidationError):
            FaultCreateIn.model_validate(
                {
                    "equipment_id": "EQ-00001",
                    "title": "Title",
                    "description": "Long enough text.",
                    "severity": "LOW",
                    "status": "RESOLVED",
                }
            )
