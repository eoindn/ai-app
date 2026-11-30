"""Unit tests for app/domain/permissions.py (REQ-ROLE-05, SPEC section 4).

EXPECTED is copied by hand from the SPEC section 4 matrix, not read from PERMISSIONS.
"""

from __future__ import annotations

from typing import cast

import pytest

from app.domain.enums import Role
from app.domain.errors import Forbidden
from app.domain.permissions import PERMISSIONS, Action, can, require

A, T, C = Role.ADMIN, Role.TECHNICIAN, Role.ACADEMIC

EXPECTED: dict[Action, set[Role]] = {
    Action.EQUIPMENT_VIEW: {A, T, C},
    Action.EQUIPMENT_CREATE: {A},
    Action.EQUIPMENT_UPDATE: {A},
    Action.EQUIPMENT_DELETE: {A},
    Action.EQUIPMENT_CHANGE_STATUS: {A, T},
    Action.EQUIPMENT_VIEW_HISTORY: {A, T},
    Action.BOOKING_CREATE: {A, T, C},
    Action.BOOKING_VIEW_OWN: {A, T, C},
    Action.BOOKING_VIEW_ALL: {A, T},
    Action.BOOKING_CANCEL_OWN: {A, T, C},
    Action.BOOKING_CANCEL_ANY: {A},
    Action.BOOKING_VIEW_OTHERS_IDENTITY: {A, T},
    Action.FAULT_REPORT: {A, T, C},
    Action.FAULT_VIEW: {A, T, C},
    Action.FAULT_UPDATE: {A, T},
    Action.MAINT_VIEW: {A, T},
    Action.MAINT_SCHEDULE: {A},
    Action.MAINT_ASSIGN: {A},
    Action.MAINT_WORK_OWN: {A, T},
    Action.MAINT_WORK_ANY: {A},
    Action.MAINT_CANCEL: {A},
    Action.REPORT_VIEW: {A, T},
    Action.USER_MANAGE: {A},
}


class TestExpectedMatrixIntegrity:
    """Sanity checks on the hand-copied table itself, so a typo above is caught early."""

    def test_expected_matrix_covers_every_action(self) -> None:
        assert set(EXPECTED) == set(Action)

    def test_permission_table_covers_every_action(self) -> None:
        assert set(PERMISSIONS) == set(Action)


class TestCanMatchesSpec:
    """REQ-ROLE-05: full decision table, 23 actions x 3 roles."""

    @pytest.mark.parametrize("role", list(Role))
    @pytest.mark.parametrize("action", list(Action))
    def test_can_matches_spec_matrix(self, action: Action, role: Role) -> None:
        assert can(role, action) is (role in EXPECTED[action])

    def test_admin_holds_every_permission(self) -> None:
        assert all(can(Role.ADMIN, action) for action in Action)

    def test_academic_cannot_perform_any_staff_only_action(self) -> None:
        staff_only = [a for a, roles in EXPECTED.items() if C not in roles]
        assert staff_only  # guard against an empty list making the next assert vacuous
        assert not any(can(Role.ACADEMIC, a) for a in staff_only)

    def test_technician_cannot_manage_users_or_delete_equipment(self) -> None:
        assert can(Role.TECHNICIAN, Action.USER_MANAGE) is False
        assert can(Role.TECHNICIAN, Action.EQUIPMENT_DELETE) is False

    def test_technician_can_change_equipment_status_but_not_cancel_maintenance(self) -> None:
        assert can(Role.TECHNICIAN, Action.EQUIPMENT_CHANGE_STATUS) is True
        assert can(Role.TECHNICIAN, Action.MAINT_CANCEL) is False


class TestRequireAgreesWithCan:
    @pytest.mark.parametrize("role", list(Role))
    @pytest.mark.parametrize("action", list(Action))
    def test_require_raises_forbidden_exactly_when_can_is_false(self, action: Action, role: Role) -> None:
        if can(role, action):
            require(role, action)  # must not raise
        else:
            with pytest.raises(Forbidden):
                require(role, action)

    def test_forbidden_message_names_role_and_action(self) -> None:
        with pytest.raises(Forbidden) as exc:
            require(Role.ACADEMIC, Action.EQUIPMENT_DELETE)
        assert "academic" in exc.value.message
        assert "equipment.delete" in exc.value.message


class TestDefaultDeny:
    """REQ-ROLE-05: an action missing from the table is denied for every role."""

    def test_unknown_action_is_denied_for_every_role(self) -> None:
        bogus = cast(Action, "equipment.teleport")
        assert all(can(role, bogus) is False for role in Role)

    def test_unknown_action_raises_forbidden_via_require(self) -> None:
        bogus = cast(Action, "equipment.teleport")
        with pytest.raises(Forbidden):
            require(Role.ADMIN, bogus)
