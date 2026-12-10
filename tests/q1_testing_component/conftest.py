"""Shared fixtures for Q1 component tests.

Component tests call service functions directly against a real Session backed by a fresh
in-memory SQLite database (via app.db.make_engine / make_sessionmaker). No HTTP layer and no
TestClient: this is one level below tests/q2_integration (which goes through the API) and one
level above tests/q1_testing_unit (which tests pure domain functions with no database at all).
The point is to exercise service + repository + real SQL together: foreign keys, unique
constraints, multi-row commits and multi-table joins that a pure unit test cannot see.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.clock import FixedClock
from app.db import Base, make_engine, make_sessionmaker
from app.domain.enums import EquipmentStatus, Role
from app.repositories.models import Equipment, User
from app.services.context import Actor

# 1 Dec 2026 09:00 is in GMT, so UTC == Europe/London local time; times read naturally.
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def db() -> Iterator[Session]:
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = make_sessionmaker(engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def make_actor(db: Session) -> Callable[[str, Role], Actor]:
    """Inserts a User row and returns a matching Actor. password_hash is a dummy: no login here."""
    counter = iter(range(1, 10_000))

    def _make(username: str, role: Role) -> Actor:
        user = User(
            username=username,
            display_name=username.title(),
            role=role,
            password_hash="unused-in-component-tests",
            is_active=True,
        )
        db.add(user)
        db.flush()
        _ = next(counter)
        return Actor(id=user.id, username=user.username, display_name=user.display_name, role=user.role)

    return _make


@pytest.fixture
def admin(make_actor: Callable[[str, Role], Actor]) -> Actor:
    return make_actor("admin1", Role.ADMIN)


@pytest.fixture
def tech(make_actor: Callable[[str, Role], Actor]) -> Actor:
    return make_actor("tech1", Role.TECHNICIAN)


@pytest.fixture
def tech2(make_actor: Callable[[str, Role], Actor]) -> Actor:
    return make_actor("tech2", Role.TECHNICIAN)


@pytest.fixture
def academic(make_actor: Callable[[str, Role], Actor]) -> Actor:
    return make_actor("academic1", Role.ACADEMIC)


@pytest.fixture
def academic2(make_actor: Callable[[str, Role], Actor]) -> Actor:
    return make_actor("academic2", Role.ACADEMIC)


@pytest.fixture
def make_equipment(db: Session, clock: FixedClock) -> Callable[..., Equipment]:
    """Inserts an Equipment row directly (bypassing the service) and returns it."""
    counter = iter(range(1, 10_000))

    def _make(status: EquipmentStatus = EquipmentStatus.AVAILABLE, **overrides: object) -> Equipment:
        n = next(counter)
        now = clock.now()
        fields: dict[str, object] = {
            "equipment_id": f"EQ-{90000 + n:05d}",
            "name": "Component test item",
            "location": "Test Lab",
            "description": None,
            "status": status,
            "created_at": now,
            "updated_at": now,
        }
        fields.update(overrides)
        equipment = Equipment(**fields)  # type: ignore[arg-type]
        db.add(equipment)
        db.flush()
        return equipment

    return _make
