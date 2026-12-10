"""Component tests: app/services/users.py + the user repository against a real DB (#56).

Covers who may list and create users, that a created user is stored with a bcrypt hash and can
then log in, that duplicate usernames are rejected without a second row, and the internal
technician list used for maintenance assignment. Field rules (SPEC 6.1) are enforced by the API
request models, so TestUserRequestValidation tests those directly with boundary values.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import LoginIn, UserCreateIn
from app.clock import FixedClock
from app.domain.enums import Role
from app.domain.errors import Conflict, Forbidden
from app.repositories.models import User
from app.services import auth as auth_service
from app.services import users as user_service
from app.services.context import Actor

PASSWORD = "s3cure-pass"


def _user_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)) or 0


class TestPermissions:
    """REQ-ROLE-06 / permission matrix: only admin may list or create users."""

    @pytest.mark.parametrize("role_fixture", ["tech", "academic"])
    def test_non_admin_cannot_list_users(
        self, request: pytest.FixtureRequest, role_fixture: str, db: Session
    ) -> None:
        actor: Actor = request.getfixturevalue(role_fixture)

        with pytest.raises(Forbidden):
            user_service.list_users(db, actor)

    @pytest.mark.parametrize("role_fixture", ["tech", "academic"])
    def test_non_admin_cannot_create_users_and_no_row_is_written(
        self, request: pytest.FixtureRequest, role_fixture: str, db: Session
    ) -> None:
        actor: Actor = request.getfixturevalue(role_fixture)
        before = _user_count(db)

        with pytest.raises(Forbidden):
            user_service.create_user(db, actor, "new_user", "New User", Role.ADMIN, PASSWORD)

        assert _user_count(db) == before


class TestListUsers:
    def test_admin_lists_all_users_sorted_by_username(
        self, db: Session, admin: Actor, tech: Actor, academic: Actor, tech2: Actor
    ) -> None:
        """Fixture users are created as admin1, tech1, academic1, tech2 (not in name order)."""
        result = user_service.list_users(db, admin)

        assert [u.username for u in result] == ["academic1", "admin1", "tech1", "tech2"]

    @pytest.mark.parametrize(
        ("role", "expected"),
        [
            (Role.ADMIN, ["admin1"]),
            (Role.TECHNICIAN, ["tech1", "tech2"]),
            (Role.ACADEMIC, ["academic1"]),
        ],
    )
    def test_role_filter(
        self,
        role: Role,
        expected: list[str],
        db: Session,
        admin: Actor,
        tech: Actor,
        tech2: Actor,
        academic: Actor,
    ) -> None:
        result = user_service.list_users(db, admin, role=role)

        assert [u.username for u in result] == expected

    def test_inactive_users_are_still_listed_for_admins(self, db: Session, admin: Actor) -> None:
        db.add(
            User(
                username="retired",
                display_name="Retired",
                role=Role.ACADEMIC,
                password_hash="x",
                is_active=False,
            )
        )
        db.flush()

        assert "retired" in [u.username for u in user_service.list_users(db, admin)]


class TestCreateUser:
    @pytest.mark.parametrize("role", list(Role))
    def test_admin_creates_an_active_user_of_any_role(self, role: Role, db: Session, admin: Actor) -> None:
        user = user_service.create_user(db, admin, "new_user", "New User", role, PASSWORD)

        db.expire_all()
        stored = db.get(User, user.id)
        assert stored is not None
        assert (stored.username, stored.display_name, stored.role, stored.is_active) == (
            "new_user",
            "New User",
            role,
            True,
        )

    def test_password_is_stored_only_as_a_bcrypt_hash(self, db: Session, admin: Actor) -> None:
        """REQ-ROLE-04."""
        user = user_service.create_user(db, admin, "new_user", "New User", Role.ACADEMIC, PASSWORD)

        db.expire_all()
        stored = db.get(User, user.id)
        assert stored is not None
        assert stored.password_hash.startswith("$2b$")
        assert PASSWORD not in stored.password_hash

    def test_created_user_can_log_in_with_their_password(
        self, db: Session, clock: FixedClock, admin: Actor
    ) -> None:
        """Ties user creation to auth: the stored hash is one login() actually accepts."""
        created = user_service.create_user(db, admin, "new_user", "New User", Role.ACADEMIC, PASSWORD)

        user, _ = auth_service.login(db, clock, "new_user", PASSWORD, 8)

        assert user.id == created.id

    def test_duplicate_username_is_a_conflict_and_the_original_is_unchanged(
        self, db: Session, admin: Actor, academic: Actor
    ) -> None:
        """REQ-ROLE-06: duplicate username -> 409. The fixture academic is 'academic1'."""
        before = _user_count(db)

        with pytest.raises(Conflict):
            user_service.create_user(db, admin, "academic1", "Impostor", Role.ADMIN, PASSWORD)

        db.expire_all()
        assert _user_count(db) == before
        original = db.get(User, academic.id)
        assert original is not None
        assert (original.role, original.display_name) == (Role.ACADEMIC, "Academic1")

    def test_usernames_differing_only_by_case_are_distinct_rows(self, db: Session, admin: Actor) -> None:
        """At service level the uniqueness check is exact. Uppercase never reaches here through
        the API (SPEC 6.1 pattern is lowercase only, see TestUserRequestValidation)."""
        user_service.create_user(db, admin, "case_user", "Lower", Role.ACADEMIC, PASSWORD)

        user_service.create_user(db, admin, "Case_User", "Mixed", Role.ACADEMIC, PASSWORD)

        assert _user_count(db) == 3


class TestListTechnicians:
    """Internal helper behind the maintenance assignment drop-down (supports REQ-MAINT-02)."""

    def test_only_active_technicians_are_returned(
        self, db: Session, admin: Actor, tech: Actor, tech2: Actor, academic: Actor
    ) -> None:
        db.add(
            User(
                username="old_tech",
                display_name="Old",
                role=Role.TECHNICIAN,
                password_hash="x",
                is_active=False,
            )
        )
        db.flush()

        result = user_service.list_technicians(db)

        assert [u.username for u in result] == ["tech1", "tech2"]

    def test_no_technicians_gives_an_empty_list(self, db: Session, admin: Actor, academic: Actor) -> None:
        assert user_service.list_technicians(db) == []


class TestUserRequestValidation:
    """SPEC 6.1 boundaries, enforced by the API request models (strings stripped first)."""

    _VALID = {"username": "new_user", "display_name": "New User", "role": "academic", "password": PASSWORD}

    def _check(self, field: str, value: object, valid: bool) -> None:
        body = {**self._VALID, field: value}
        if valid:
            UserCreateIn.model_validate(body)
        else:
            with pytest.raises(ValidationError):
                UserCreateIn.model_validate(body)

    @pytest.mark.parametrize(
        ("username", "valid"),
        [
            ("ab", False),
            ("abc", True),
            ("a" * 30, True),
            ("a" * 31, False),
            ("user_01", True),
            ("User1", False),  # uppercase
            ("user-1", False),  # hyphen
            ("user 1", False),  # inner space
            ("usér", False),  # non-ASCII letter
            ("  abc  ", True),  # stripped to 3
        ],
    )
    def test_username(self, username: str, valid: bool) -> None:
        self._check("username", username, valid)

    @pytest.mark.parametrize(("length", "valid"), [(1, False), (2, True), (60, True), (61, False)])
    def test_display_name_length(self, length: int, valid: bool) -> None:
        self._check("display_name", "d" * length, valid)

    @pytest.mark.parametrize(("length", "valid"), [(7, False), (8, True), (64, True), (65, False)])
    def test_new_password_length(self, length: int, valid: bool) -> None:
        self._check("password", "p" * length, valid)

    @pytest.mark.parametrize(
        ("role", "valid"), [("admin", True), ("technician", True), ("ADMIN", False), ("guest", False)]
    )
    def test_role(self, role: str, valid: bool) -> None:
        self._check("role", role, valid)

    def test_unknown_fields_are_rejected(self) -> None:
        """e.g. a client trying to create an inactive user or set a hash directly."""
        with pytest.raises(ValidationError):
            UserCreateIn.model_validate({**self._VALID, "is_active": False})

    @pytest.mark.parametrize(("length", "valid"), [(0, False), (1, True), (128, True), (129, False)])
    def test_login_password_length(self, length: int, valid: bool) -> None:
        """SPEC 6.1: 1-128 characters at login (wider than create, so old passwords still work)."""
        body = {"username": "tech1", "password": "p" * length}
        if valid:
            LoginIn.model_validate(body)
        else:
            with pytest.raises(ValidationError):
                LoginIn.model_validate(body)
