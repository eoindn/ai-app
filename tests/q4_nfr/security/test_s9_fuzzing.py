"""S9 from docs/TEST-STRATEGY.md. Issue #2.

Schemathesis generates requests for every /api operation from the OpenAPI schema.
Fuzzing runs as admin so permission checks do not hide deeper code paths.
Hypothesis is derandomised, so every run sends the same requests.
"""

from __future__ import annotations

from typing import Any

import pytest
import schemathesis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, settings
from schemathesis.checks import not_a_server_error
from schemathesis.specs.openapi.checks import response_schema_conformance

from app.clock import FixedClock
from app.config import Settings
from app.main import create_app
from app.repositories.models import User
from tests.conftest import _TEST_HASH, ACTORS, NOW, TEST_PASSWORD

pytestmark = pytest.mark.security

FUZZ = settings(
    max_examples=50,
    derandomize=True,
    deadline=None,
    database=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)


@pytest.fixture(scope="module")
def fuzz_app() -> FastAPI:
    app = create_app(
        settings=Settings(database_url="sqlite://", secure_cookies=False, session_hours=8),
        clock=FixedClock(NOW),
    )
    with app.state.sessionmaker() as db:
        db.add_all(
            User(username=u, display_name=f"Test {k}", role=r, password_hash=_TEST_HASH, is_active=True)
            for k, (u, r) in ACTORS.items()
        )
        db.commit()
    return app


@pytest.fixture(scope="module")
def api_schema(fuzz_app: FastAPI) -> schemathesis.BaseSchema:
    return schemathesis.openapi.from_asgi("/openapi.json", fuzz_app)


schema = schemathesis.pytest.from_fixture("api_schema").include(path_regex="^/api/")


def admin_session(app: FastAPI) -> dict[str, str]:
    """A fresh login per case, because a fuzzed logout would end a shared session."""
    with TestClient(app) as client:
        resp = client.post(
            "/api/auth/login", json={"username": ACTORS["admin"][0], "password": TEST_PASSWORD}
        )
        assert resp.status_code == 200, resp.text
        return dict(client.cookies)


@schema.parametrize()
@FUZZ
def test_s9_no_server_error(case: schemathesis.Case[Any], fuzz_app: FastAPI) -> None:
    """REQ-DATA-02, REQ-DATA-03, REQ-DATA-04: bad input gives 4xx, never 500."""
    case.call_and_validate(cookies=admin_session(fuzz_app), checks=[not_a_server_error])


@schema.parametrize()
@FUZZ
def test_s9_response_matches_schema(case: schemathesis.Case[Any], fuzz_app: FastAPI) -> None:
    """REQ-DATA-02: every response body matches what the OpenAPI schema documents."""
    case.call_and_validate(cookies=admin_session(fuzz_app), checks=[response_schema_conformance])
