"""Component tests: app/services/auth.py + the user/session repository against a real DB (#54).

Covers password hashing (real bcrypt), login, server-side sessions measured on the injected clock,
logout, and what gets logged. No HTTP layer: cookie flags and 401 status codes are API concerns
tested in Q2/Q4; here we check the service returns/raises the right thing and the session table
holds the right rows.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import FixedClock
from app.domain.enums import Role
from app.domain.errors import NotAuthenticated
from app.repositories.models import User, UserSession
from app.services import auth as auth_service

PASSWORD = "correct-horse-1"
SESSION_HOURS = 8
SECOND = timedelta(seconds=1)

# bcrypt is deliberately slow (~0.2 s per hash), so hash the shared password once per module.
_PASSWORD_HASH = auth_service.hash_password(PASSWORD)


@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    def _make(username: str = "tech1", role: Role = Role.TECHNICIAN, is_active: bool = True) -> User:
        user = User(
            username=username,
            display_name=username.title(),
            role=role,
            password_hash=_PASSWORD_HASH,
            is_active=is_active,
        )
        db.add(user)
        db.commit()
        return user

    return _make


def _sessions(db: Session) -> list[UserSession]:
    return list(db.scalars(select(UserSession)).all())


class TestPasswordHashing:
    """REQ-ROLE-04: passwords are stored only as bcrypt hashes."""

    def test_hash_is_bcrypt_and_not_the_plain_password(self) -> None:
        hashed = auth_service.hash_password(PASSWORD)

        assert hashed.startswith("$2b$")
        assert PASSWORD not in hashed

    def test_same_password_gets_a_different_salt_each_time(self) -> None:
        assert auth_service.hash_password(PASSWORD) != auth_service.hash_password(PASSWORD)

    def test_verify_accepts_the_right_password_and_rejects_others(self) -> None:
        assert auth_service.verify_password(PASSWORD, _PASSWORD_HASH) is True
        assert auth_service.verify_password(PASSWORD + "x", _PASSWORD_HASH) is False
        assert auth_service.verify_password(PASSWORD.upper(), _PASSWORD_HASH) is False
        assert auth_service.verify_password("", _PASSWORD_HASH) is False

    def test_verify_handles_multibyte_passwords(self) -> None:
        password = "pässwörd-ü"
        assert auth_service.verify_password(password, auth_service.hash_password(password)) is True

    def test_72_byte_password_round_trips(self) -> None:
        """bcrypt's limit is 72 bytes: exactly 72 must still work."""
        password = "a" * 72
        assert auth_service.verify_password(password, auth_service.hash_password(password)) is True

    def test_73_byte_password_is_rejected_by_verify_not_truncated(self) -> None:
        """Boundary 72/73 bytes. bcrypt would ignore everything after byte 72, so a 73-byte guess
        that shares the first 72 bytes must NOT be accepted as a match."""
        stored = auth_service.hash_password("a" * 72)

        assert auth_service.verify_password("a" * 73, stored) is False

    @pytest.mark.xfail(
        strict=True,
        raises=ValueError,
        reason="Known defect #39: hashing a valid password over 72 bytes raises instead of being handled",
    )
    def test_hashing_a_password_over_72_bytes_does_not_crash(self) -> None:
        """SPEC 6.1 allows 8-64 *characters*; 37 x 'é' is 37 characters but 74 bytes."""
        auth_service.hash_password("é" * 37)


class TestLoginSuccess:
    """REQ-ROLE-02 / REQ-ROLE-03."""

    def test_login_returns_the_user_and_a_new_token(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        user = make_user()

        returned, token = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)

        assert returned.id == user.id
        assert len(token) >= 32

    def test_login_stores_a_session_expiring_session_hours_later_on_the_injected_clock(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        user = make_user()

        _, token = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)

        db.expire_all()
        [session] = _sessions(db)
        assert session.token == token
        assert session.user_id == user.id
        assert session.created_at == clock.now()
        assert session.expires_at == clock.now() + timedelta(hours=SESSION_HOURS)

    def test_two_logins_give_two_independent_sessions(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        make_user()

        _, first = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)
        _, second = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)

        assert first != second
        assert auth_service.user_for_token(db, clock, first) is not None
        assert auth_service.user_for_token(db, clock, second) is not None

    def test_login_cleans_up_expired_sessions_but_keeps_live_ones(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        make_user()
        make_user("tech2")
        _, old = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)
        clock.advance(timedelta(hours=SESSION_HOURS - 1))
        _, live = auth_service.login(db, clock, "tech2", PASSWORD, SESSION_HOURS)
        clock.advance(timedelta(hours=1))  # `old` is now exactly at expiry

        _, newest = auth_service.login(db, clock, "tech2", PASSWORD, SESSION_HOURS)

        db.expire_all()
        assert {s.token for s in _sessions(db)} == {live, newest}
        assert old not in {s.token for s in _sessions(db)}


class TestLoginFailure:
    """REQ-ROLE-02: wrong password, unknown username and inactive user fail identically, so a
    caller cannot tell which usernames exist (equivalence partitions of the failure input)."""

    @pytest.fixture
    def failures(self, make_user: Callable[..., User]) -> dict[str, tuple[str, str]]:
        make_user("tech1")
        make_user("retired", is_active=False)
        return {
            "wrong_password": ("tech1", "wrong-password"),
            "unknown_username": ("nobody", PASSWORD),
            "inactive_user": ("retired", PASSWORD),
            "empty_password": ("tech1", ""),
            "password_over_72_bytes": ("tech1", PASSWORD + "x" * 72),
        }

    @pytest.mark.parametrize(
        "case",
        ["wrong_password", "unknown_username", "inactive_user", "empty_password", "password_over_72_bytes"],
    )
    def test_failure_raises_not_authenticated_and_creates_no_session(
        self, case: str, failures: dict[str, tuple[str, str]], db: Session, clock: FixedClock
    ) -> None:
        username, password = failures[case]

        with pytest.raises(NotAuthenticated):
            auth_service.login(db, clock, username, password, SESSION_HOURS)

        assert _sessions(db) == []

    def test_every_failure_gives_the_same_error_message(
        self, failures: dict[str, tuple[str, str]], db: Session, clock: FixedClock
    ) -> None:
        messages = set()
        for username, password in failures.values():
            with pytest.raises(NotAuthenticated) as exc:
                auth_service.login(db, clock, username, password, SESSION_HOURS)
            messages.add(str(exc.value))

        assert len(messages) == 1

    def test_username_match_is_exact_not_case_insensitive(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        """SPEC 6.1: usernames are lowercase only, so 'TECH1' is a different (unknown) user."""
        make_user("tech1")

        with pytest.raises(NotAuthenticated):
            auth_service.login(db, clock, "TECH1", PASSWORD, SESSION_HOURS)


class TestSessionLookup:
    """REQ-ROLE-03: sessions expire SESSION_HOURS after login, measured on the injected clock."""

    @pytest.fixture
    def token(self, db: Session, clock: FixedClock, make_user: Callable[..., User]) -> str:
        make_user()
        _, token = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)
        return token

    def test_valid_token_returns_the_user(self, db: Session, clock: FixedClock, token: str) -> None:
        user = auth_service.user_for_token(db, clock, token)

        assert user is not None and user.username == "tech1"

    @pytest.mark.parametrize("bad", [None, "", "not-a-real-token"], ids=["none", "empty", "unknown"])
    def test_missing_or_unknown_token_returns_none(
        self, bad: str | None, db: Session, clock: FixedClock, token: str
    ) -> None:
        assert auth_service.user_for_token(db, clock, bad) is None

    @pytest.mark.parametrize(
        ("age", "valid"),
        [
            (timedelta(hours=SESSION_HOURS) - SECOND, True),
            (timedelta(hours=SESSION_HOURS), False),
            (timedelta(hours=SESSION_HOURS) + SECOND, False),
        ],
        ids=["8h-1s", "8h", "8h+1s"],
    )
    def test_expiry_boundary(
        self, age: timedelta, valid: bool, db: Session, clock: FixedClock, token: str
    ) -> None:
        """Boundary value analysis on session age: expired at exactly SESSION_HOURS."""
        clock.advance(age)

        assert (auth_service.user_for_token(db, clock, token) is not None) is valid

    def test_deactivating_a_user_ends_their_live_session(
        self, db: Session, clock: FixedClock, token: str
    ) -> None:
        user = db.scalar(select(User).where(User.username == "tech1"))
        assert user is not None
        user.is_active = False
        db.commit()

        assert auth_service.user_for_token(db, clock, token) is None


class TestLogout:
    """REQ-ROLE-03: logout deletes the server-side session, so the old token stops working."""

    def test_logout_deletes_the_session_and_the_token_stops_working(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        make_user()
        _, token = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)

        auth_service.logout(db, token)

        assert _sessions(db) == []
        assert auth_service.user_for_token(db, clock, token) is None

    def test_logout_only_ends_that_one_session(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        make_user()
        _, laptop = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)
        _, phone = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)

        auth_service.logout(db, laptop)

        assert auth_service.user_for_token(db, clock, laptop) is None
        assert auth_service.user_for_token(db, clock, phone) is not None

    @pytest.mark.parametrize("token", [None, "", "not-a-real-token"], ids=["none", "empty", "unknown"])
    def test_logout_without_a_valid_session_changes_nothing(
        self, token: str | None, db: Session, clock: FixedClock, make_user: Callable[..., User]
    ) -> None:
        """The service is a no-op here. Whether the API should answer 401 instead of 204 is
        tracked separately as defect #13 (an HTTP-layer rule, not tested at this level)."""
        make_user()
        _, live = auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)

        auth_service.logout(db, token)

        assert [s.token for s in _sessions(db)] == [live]


class TestAuthLogging:
    """Observability rules (CLAUDE.md) + REQ-ROLE-04: auth failures are logged; passwords never are."""

    def _records(self, caplog: pytest.LogCaptureFixture) -> list[tuple[str, dict[str, object]]]:
        return [(r.getMessage(), getattr(r, "fields", {})) for r in caplog.records if r.name == "lemms"]

    def test_failed_login_logs_auth_failure_with_username_but_not_password(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User], caplog: pytest.LogCaptureFixture
    ) -> None:
        make_user()
        caplog.set_level(logging.INFO, logger="lemms")

        with pytest.raises(NotAuthenticated):
            auth_service.login(db, clock, "tech1", "wrong-password-xyz", SESSION_HOURS)

        records = self._records(caplog)
        assert ("auth_failure", {"username": "tech1"}) in records
        warning = [r for r in caplog.records if r.getMessage() == "auth_failure"]
        assert warning and warning[0].levelno == logging.WARNING
        assert "wrong-password-xyz" not in caplog.text
        assert all("wrong-password-xyz" not in str(fields) for _, fields in records)

    def test_successful_login_logs_user_id_but_not_password(
        self, db: Session, clock: FixedClock, make_user: Callable[..., User], caplog: pytest.LogCaptureFixture
    ) -> None:
        user = make_user()
        caplog.set_level(logging.INFO, logger="lemms")

        auth_service.login(db, clock, "tech1", PASSWORD, SESSION_HOURS)

        records = self._records(caplog)
        assert ("login", {"user_id": user.id}) in records
        assert PASSWORD not in caplog.text
        assert all(PASSWORD not in str(fields) for _, fields in records)
