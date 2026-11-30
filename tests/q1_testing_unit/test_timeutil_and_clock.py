"""Unit tests for app/domain/timeutil.py and app/clock.py (REQ-MAINT-08, REQ-REP-03, SPEC 1.2)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.clock import FixedClock, SystemClock
from app.domain.timeutil import local_date, local_naive_to_utc


class TestLocalDate:
    """REQ-MAINT-08 / REQ-REP-03: calendar rules use the Europe/London local date."""

    def test_naive_datetime_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            local_date(datetime(2026, 3, 10, 12, 0))  # noqa: DTZ001

    def test_winter_utc_and_london_dates_match(self) -> None:
        assert local_date(datetime(2026, 1, 15, 23, 59, tzinfo=UTC)) == date(2026, 1, 15)

    def test_summer_late_utc_rolls_over_to_next_london_day(self) -> None:
        # 23:00 UTC in June is 00:00 BST (UTC+1): already the next London day
        assert local_date(datetime(2026, 6, 15, 23, 0, tzinfo=UTC)) == date(2026, 6, 16)

    def test_summer_just_before_rollover_stays_on_same_day(self) -> None:
        assert local_date(datetime(2026, 6, 15, 22, 59, tzinfo=UTC)) == date(2026, 6, 15)

    def test_non_utc_input_offset_is_converted_to_london(self) -> None:
        ist = timezone(timedelta(hours=5, minutes=30))
        # 2026-01-16 04:00 +05:30 == 2026-01-15 22:30 UTC == same day in winter London
        assert local_date(datetime(2026, 1, 16, 4, 0, tzinfo=ist)) == date(2026, 1, 15)

    def test_spring_forward_day_boundary(self) -> None:
        # Clocks go forward 29 Mar 2026 01:00 UTC -> 02:00 BST
        assert local_date(datetime(2026, 3, 28, 23, 30, tzinfo=UTC)) == date(2026, 3, 28)
        assert local_date(datetime(2026, 3, 29, 23, 30, tzinfo=UTC)) == date(2026, 3, 30)

    def test_autumn_back_day_boundary(self) -> None:
        # Clocks go back 25 Oct 2026 02:00 BST -> 01:00 GMT
        assert local_date(datetime(2026, 10, 24, 23, 30, tzinfo=UTC)) == date(2026, 10, 25)
        assert local_date(datetime(2026, 10, 25, 23, 30, tzinfo=UTC)) == date(2026, 10, 25)


class TestLocalNaiveToUtc:
    """SPEC 1.2: interprets a naive datetime as Europe/London wall time."""

    def test_winter_wall_time_equals_utc(self) -> None:
        assert local_naive_to_utc(datetime(2026, 1, 15, 12, 0)) == datetime(2026, 1, 15, 12, 0, tzinfo=UTC)  # noqa: DTZ001

    def test_summer_wall_time_is_one_hour_ahead_of_utc(self) -> None:
        assert local_naive_to_utc(datetime(2026, 6, 15, 12, 0)) == datetime(2026, 6, 15, 11, 0, tzinfo=UTC)  # noqa: DTZ001

    def test_ambiguous_autumn_time_resolves_to_first_occurrence(self) -> None:
        # 01:30 happens twice on 25 Oct 2026; first occurrence is BST (UTC+1) = 00:30 UTC
        assert local_naive_to_utc(datetime(2026, 10, 25, 1, 30)) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)  # noqa: DTZ001

    def test_aware_datetime_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="naive"):
            local_naive_to_utc(datetime(2026, 1, 15, 12, 0, tzinfo=UTC))

    def test_result_is_utc(self) -> None:
        assert local_naive_to_utc(datetime(2026, 6, 15, 12, 0)).utcoffset() == timedelta(0)  # noqa: DTZ001


class TestFixedClock:
    """SPEC 1.2: 'now' is always injected; FixedClock only moves when told to."""

    def test_returns_the_configured_instant(self) -> None:
        at = datetime(2026, 3, 10, 10, 0, tzinfo=UTC)
        assert FixedClock(at).now() == at

    def test_time_does_not_move_between_calls(self) -> None:
        c = FixedClock(datetime(2026, 3, 10, 10, 0, tzinfo=UTC))
        assert c.now() == c.now()

    def test_constructor_rejects_naive_datetime(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            FixedClock(datetime(2026, 3, 10, 10, 0))  # noqa: DTZ001

    def test_set_rejects_naive_datetime_and_keeps_old_value(self) -> None:
        at = datetime(2026, 3, 10, 10, 0, tzinfo=UTC)
        c = FixedClock(at)
        with pytest.raises(ValueError, match="timezone-aware"):
            c.set(datetime(2030, 1, 1))  # noqa: DTZ001
        assert c.now() == at

    def test_non_utc_input_is_normalised_to_utc(self) -> None:
        ist = timezone(timedelta(hours=5, minutes=30))
        c = FixedClock(datetime(2026, 3, 10, 15, 30, tzinfo=ist))
        assert c.now() == datetime(2026, 3, 10, 10, 0, tzinfo=UTC)
        assert c.now().utcoffset() == timedelta(0)

    def test_set_moves_the_clock(self) -> None:
        c = FixedClock(datetime(2026, 3, 10, 10, 0, tzinfo=UTC))
        target = datetime(2027, 1, 1, tzinfo=UTC)
        c.set(target)
        assert c.now() == target

    def test_advance_moves_forward_and_accumulates(self) -> None:
        start = datetime(2026, 3, 10, 10, 0, tzinfo=UTC)
        c = FixedClock(start)
        c.advance(timedelta(hours=1))
        c.advance(timedelta(minutes=30))
        assert c.now() == start + timedelta(hours=1, minutes=30)

    def test_advance_accepts_negative_delta(self) -> None:
        start = datetime(2026, 3, 10, 10, 0, tzinfo=UTC)
        c = FixedClock(start)
        c.advance(timedelta(days=-1))
        assert c.now() == start - timedelta(days=1)


class TestSystemClock:
    def test_returns_timezone_aware_utc(self) -> None:
        value = SystemClock().now()
        assert value.tzinfo is not None
        assert value.utcoffset() == timedelta(0)

    def test_time_is_non_decreasing(self) -> None:
        clock = SystemClock()
        first = clock.now()
        assert clock.now() >= first
