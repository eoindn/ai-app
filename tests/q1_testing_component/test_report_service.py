"""Component tests: app/services/reports.py against a real DB (#55).

The overdue/upcoming *rules* are unit-tested in tests/q1_testing_unit/test_maintenance.py. Here we
check the reports built from real rows: GROUP BY counts from SQLite, every key present when a
category is empty, outstanding faults filtered and ordered by the query, the date-window
boundaries applied to stored tasks, and calendar dates taken in Europe/London local time (so a
task completed just after local midnight in summer lands on the next day, not the UTC day).

The conftest clock is 1 Dec 2026 09:00 UTC (GMT, so UTC == local). "today" below is 2026-12-01.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.clock import FixedClock
from app.domain.enums import EquipmentStatus, FaultSeverity, FaultStatus, MaintenanceStatus
from app.domain.errors import Forbidden, ValidationFailed
from app.repositories.models import Equipment, Fault, MaintenanceTask
from app.services import reports as report_service
from app.services.context import Actor

MakeEquipment = Callable[..., Equipment]
TODAY = date(2026, 12, 1)
DAY = timedelta(days=1)


@pytest.fixture
def make_task(
    db: Session, clock: FixedClock, admin: Actor, tech: Actor, make_equipment: MakeEquipment
) -> Callable[..., MaintenanceTask]:
    """Inserts a task row directly in any status/date, bypassing the 'due date not in the past'
    rule (REQ-MAINT-03) that would otherwise stop us building overdue history."""

    def _make(
        due_date: date,
        status: MaintenanceStatus = MaintenanceStatus.SCHEDULED,
        completed_at: datetime | None = None,
    ) -> MaintenanceTask:
        task = MaintenanceTask(
            equipment_pk=make_equipment().id,
            title="Task",
            description=None,
            due_date=due_date,
            assigned_technician_id=tech.id,
            status=status,
            created_by=admin.id,
            created_at=clock.now() - timedelta(days=60),
            completed_at=completed_at,
            completed_by=tech.id if completed_at else None,
        )
        db.add(task)
        db.flush()
        return task

    return _make


@pytest.fixture
def make_fault(
    db: Session, clock: FixedClock, academic: Actor, make_equipment: MakeEquipment
) -> Callable[..., Fault]:
    def _make(
        severity: FaultSeverity = FaultSeverity.LOW,
        status: FaultStatus = FaultStatus.OPEN,
        reported_at: datetime | None = None,
    ) -> Fault:
        fault = Fault(
            equipment_pk=make_equipment().id,
            title="Fault",
            description="A fault inserted for a report test.",
            severity=severity,
            status=status,
            reported_by=academic.id,
            reported_at=reported_at or clock.now(),
        )
        db.add(fault)
        db.flush()
        return fault

    return _make


class TestPermissions:
    """REQ-ROLE-05 / permission matrix (SPEC 4): reports are admin and technician only."""

    @pytest.mark.parametrize("role_fixture", ["admin", "tech"])
    def test_staff_can_view_every_report(
        self, request: pytest.FixtureRequest, role_fixture: str, db: Session, clock: FixedClock
    ) -> None:
        actor: Actor = request.getfixturevalue(role_fixture)

        report_service.availability(db, actor)
        report_service.outstanding_faults(db, actor)
        report_service.maintenance_summary(db, clock, actor)

    @pytest.mark.parametrize("report", ["availability", "faults", "maintenance"])
    def test_academic_is_forbidden(
        self, report: str, db: Session, clock: FixedClock, academic: Actor
    ) -> None:
        with pytest.raises(Forbidden):
            if report == "availability":
                report_service.availability(db, academic)
            elif report == "faults":
                report_service.outstanding_faults(db, academic)
            else:
                report_service.maintenance_summary(db, clock, academic)


class TestAvailability:
    """REQ-REP-01: all four status keys always present (0 if none) and a + b + c + d = total."""

    def test_empty_inventory_has_every_key_at_zero(self, db: Session, admin: Actor) -> None:
        report = report_service.availability(db, admin)

        assert report.total == 0
        assert report.by_status == {s.value: 0 for s in EquipmentStatus}

    def test_counts_per_status_and_total(
        self, db: Session, admin: Actor, make_equipment: MakeEquipment
    ) -> None:
        for status, n in [
            (EquipmentStatus.AVAILABLE, 3),
            (EquipmentStatus.BOOKED, 1),
            (EquipmentStatus.UNDER_MAINTENANCE, 2),
            (EquipmentStatus.OUT_OF_SERVICE, 1),
        ]:
            for _ in range(n):
                make_equipment(status=status)

        report = report_service.availability(db, admin)

        assert report.by_status == {
            "AVAILABLE": 3,
            "BOOKED": 1,
            "UNDER_MAINTENANCE": 2,
            "OUT_OF_SERVICE": 1,
        }
        assert report.total == 7 == sum(report.by_status.values())

    @pytest.mark.parametrize("only", list(EquipmentStatus))
    def test_single_status_still_reports_the_other_three_as_zero(
        self, only: EquipmentStatus, db: Session, admin: Actor, make_equipment: MakeEquipment
    ) -> None:
        make_equipment(status=only)

        report = report_service.availability(db, admin)

        assert set(report.by_status) == {s.value for s in EquipmentStatus}
        assert report.by_status[only.value] == 1
        assert report.total == 1


class TestOutstandingFaults:
    """REQ-REP-02: OPEN and IN_PROGRESS only, all four severity keys, oldest reported_at first."""

    def test_no_faults_gives_zero_and_every_severity_key(self, db: Session, admin: Actor) -> None:
        report = report_service.outstanding_faults(db, admin)

        assert report.total_outstanding == 0
        assert report.by_severity == {s.value: 0 for s in FaultSeverity}
        assert report.faults == []

    def test_resolved_faults_are_excluded_from_list_and_counts(
        self, db: Session, admin: Actor, make_fault: Callable[..., Fault]
    ) -> None:
        open_fault = make_fault(FaultSeverity.HIGH, FaultStatus.OPEN)
        working = make_fault(FaultSeverity.HIGH, FaultStatus.IN_PROGRESS)
        make_fault(FaultSeverity.HIGH, FaultStatus.RESOLVED)
        make_fault(FaultSeverity.CRITICAL, FaultStatus.RESOLVED)

        report = report_service.outstanding_faults(db, admin)

        assert {f.id for f in report.faults} == {open_fault.id, working.id}
        assert report.total_outstanding == 2
        assert report.by_severity == {"LOW": 0, "MEDIUM": 0, "HIGH": 2, "CRITICAL": 0}

    def test_counts_by_severity_sum_to_total(
        self, db: Session, admin: Actor, make_fault: Callable[..., Fault]
    ) -> None:
        for severity, n in [(FaultSeverity.LOW, 2), (FaultSeverity.MEDIUM, 1), (FaultSeverity.CRITICAL, 3)]:
            for _ in range(n):
                make_fault(severity)

        report = report_service.outstanding_faults(db, admin)

        assert report.by_severity == {"LOW": 2, "MEDIUM": 1, "HIGH": 0, "CRITICAL": 3}
        assert report.total_outstanding == 6 == sum(report.by_severity.values()) == len(report.faults)

    def test_faults_are_sorted_oldest_first_regardless_of_insert_order(
        self, db: Session, clock: FixedClock, admin: Actor, make_fault: Callable[..., Fault]
    ) -> None:
        now = clock.now()
        newest = make_fault(reported_at=now)
        oldest = make_fault(reported_at=now - 3 * DAY)
        middle = make_fault(reported_at=now - DAY)

        report = report_service.outstanding_faults(db, admin)

        assert [f.id for f in report.faults] == [oldest.id, middle.id, newest.id]


class TestMaintenanceOverdueAndUpcoming:
    """REQ-REP-03 (+ REQ-MAINT-08): overdue = open task with today strictly after due_date;
    upcoming = open task with today <= due_date <= today + 7."""

    @pytest.mark.parametrize(
        ("due", "overdue", "upcoming"),
        [
            (TODAY - DAY, True, False),
            (TODAY, False, True),
            (TODAY + 7 * DAY, False, True),
            (TODAY + 8 * DAY, False, False),
        ],
        ids=["yesterday", "today", "today+7", "today+8"],
    )
    @pytest.mark.parametrize("status", [MaintenanceStatus.SCHEDULED, MaintenanceStatus.IN_PROGRESS])
    def test_window_boundaries_for_open_tasks(
        self,
        status: MaintenanceStatus,
        due: date,
        overdue: bool,
        upcoming: bool,
        db: Session,
        clock: FixedClock,
        admin: Actor,
        make_task: Callable[..., MaintenanceTask],
    ) -> None:
        task = make_task(due, status)

        report = report_service.maintenance_summary(db, clock, admin)

        assert (task in report.overdue) is overdue
        assert (task in report.upcoming) is upcoming

    @pytest.mark.parametrize("status", [MaintenanceStatus.COMPLETED, MaintenanceStatus.CANCELLED])
    @pytest.mark.parametrize("due", [TODAY - 30 * DAY, TODAY - DAY, TODAY, TODAY + 3 * DAY])
    def test_closed_tasks_are_never_overdue_or_upcoming(
        self,
        status: MaintenanceStatus,
        due: date,
        db: Session,
        clock: FixedClock,
        admin: Actor,
        make_task: Callable[..., MaintenanceTask],
    ) -> None:
        make_task(due, status)

        report = report_service.maintenance_summary(db, clock, admin)

        assert report.overdue == [] and report.upcoming == []

    def test_overdue_uses_london_local_date_not_utc(
        self, db: Session, clock: FixedClock, admin: Actor, make_task: Callable[..., MaintenanceTask]
    ) -> None:
        """In summer (BST = UTC+1) 23:30 UTC on 1 July is already 00:30 on 2 July in London, so a
        task due 1 July is overdue. A UTC-date implementation would say it is still due today."""
        clock.set(datetime(2026, 7, 1, 23, 30, tzinfo=UTC))
        task = make_task(date(2026, 7, 1))

        report = report_service.maintenance_summary(db, clock, admin)

        assert task in report.overdue
        assert task not in report.upcoming

    def test_overdue_includes_tasks_outside_the_completed_date_range(
        self, db: Session, clock: FixedClock, admin: Actor, make_task: Callable[..., MaintenanceTask]
    ) -> None:
        """REQ-REP-03: 'overdue' lists ALL overdue tasks; from/to only bounds completed_count."""
        ancient = make_task(TODAY - 365 * DAY)

        report = report_service.maintenance_summary(db, clock, admin, from_date=TODAY - DAY, to_date=TODAY)

        assert ancient in report.overdue


class TestMaintenanceCompletedCountAndRange:
    """REQ-REP-03: completed_count counts tasks whose completed_at LOCAL date is in [from, to]
    inclusive. Defaults: to = today, from = to - 30 days. from > to -> 422."""

    def _completed_on(self, make_task: Callable[..., MaintenanceTask], when: datetime) -> MaintenanceTask:
        return make_task(TODAY - 60 * DAY, MaintenanceStatus.COMPLETED, completed_at=when)

    def test_default_range_is_the_last_30_days_up_to_today(
        self, db: Session, clock: FixedClock, admin: Actor
    ) -> None:
        report = report_service.maintenance_summary(db, clock, admin)

        assert report.to_date == TODAY
        assert report.from_date == TODAY - 30 * DAY

    def test_only_to_given_defaults_from_to_30_days_before_it(
        self, db: Session, clock: FixedClock, admin: Actor
    ) -> None:
        to = date(2026, 11, 15)

        report = report_service.maintenance_summary(db, clock, admin, to_date=to)

        assert (report.from_date, report.to_date) == (to - 30 * DAY, to)

    @pytest.mark.parametrize(
        ("completed_day", "counted"),
        [
            (TODAY - 31 * DAY, False),  # day before default `from`
            (TODAY - 30 * DAY, True),  # == from (inclusive)
            (TODAY, True),  # == to (inclusive)
        ],
        ids=["from-1", "from", "to"],
    )
    def test_default_range_boundaries_are_inclusive(
        self,
        completed_day: date,
        counted: bool,
        db: Session,
        clock: FixedClock,
        admin: Actor,
        make_task: Callable[..., MaintenanceTask],
    ) -> None:
        self._completed_on(
            make_task, datetime.combine(completed_day, datetime.min.time(), UTC) + timedelta(hours=8)
        )

        report = report_service.maintenance_summary(db, clock, admin)

        assert report.completed_count == (1 if counted else 0)

    def test_explicit_range_counts_only_completions_inside_it(
        self, db: Session, clock: FixedClock, admin: Actor, make_task: Callable[..., MaintenanceTask]
    ) -> None:
        start, end = date(2026, 11, 10), date(2026, 11, 12)
        for day in [date(2026, 11, 9), start, date(2026, 11, 11), end, date(2026, 11, 13)]:
            self._completed_on(make_task, datetime(day.year, day.month, day.day, 12, tzinfo=UTC))

        report = report_service.maintenance_summary(db, clock, admin, from_date=start, to_date=end)

        assert report.completed_count == 3

    def test_single_day_range_from_equals_to_is_valid(
        self, db: Session, clock: FixedClock, admin: Actor, make_task: Callable[..., MaintenanceTask]
    ) -> None:
        day = date(2026, 11, 20)
        self._completed_on(make_task, datetime(2026, 11, 20, 12, tzinfo=UTC))

        report = report_service.maintenance_summary(db, clock, admin, from_date=day, to_date=day)

        assert report.completed_count == 1

    def test_from_after_to_is_a_validation_error(self, db: Session, clock: FixedClock, admin: Actor) -> None:
        with pytest.raises(ValidationFailed) as exc:
            report_service.maintenance_summary(db, clock, admin, from_date=TODAY, to_date=TODAY - DAY)

        assert exc.value.field == "from"

    def test_completion_just_after_local_midnight_in_summer_counts_on_the_london_day(
        self, db: Session, clock: FixedClock, admin: Actor, make_task: Callable[..., MaintenanceTask]
    ) -> None:
        """23:30 UTC on 30 June = 00:30 BST on 1 July. With range [1 July, 1 July] it must count;
        with [30 June, 30 June] it must not. Catches a UTC-date implementation."""
        self._completed_on(make_task, datetime(2026, 6, 30, 23, 30, tzinfo=UTC))
        july_1, june_30 = date(2026, 7, 1), date(2026, 6, 30)

        in_july = report_service.maintenance_summary(db, clock, admin, from_date=july_1, to_date=july_1)
        in_june = report_service.maintenance_summary(db, clock, admin, from_date=june_30, to_date=june_30)

        assert in_july.completed_count == 1
        assert in_june.completed_count == 0

    def test_open_and_cancelled_tasks_are_not_counted_as_completed(
        self, db: Session, clock: FixedClock, admin: Actor, make_task: Callable[..., MaintenanceTask]
    ) -> None:
        make_task(TODAY, MaintenanceStatus.SCHEDULED)
        make_task(TODAY, MaintenanceStatus.IN_PROGRESS)
        make_task(TODAY, MaintenanceStatus.CANCELLED)

        report = report_service.maintenance_summary(db, clock, admin)

        assert report.completed_count == 0
