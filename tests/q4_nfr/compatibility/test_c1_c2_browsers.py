"""C1 cross browser and C2 mobile viewport smoke tests. Issue #6.

Run: pytest tests/q4_nfr/compatibility --browser chromium --browser firefox --browser webkit
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import Browser, Page, Playwright, expect

from app.db import Base, make_engine, make_sessionmaker
from app.domain.enums import EquipmentStatus, Role
from app.repositories.models import Equipment, User
from tests.conftest import _TEST_HASH, TEST_PASSWORD
from tests.q4_nfr.live_server import live_server

pytestmark = pytest.mark.compatibility

LONDON = ZoneInfo("Europe/London")
_day = itertools.count(2)


@pytest.fixture(scope="module")
def base_url_live(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    db_url = f"sqlite:///{tmp_path_factory.mktemp('c1') / 'c1.db'}"
    engine = make_engine(db_url)
    Base.metadata.create_all(engine)
    now = datetime.now(LONDON)
    with make_sessionmaker(engine)() as s:
        s.add(
            User(
                username="c1_academic",
                display_name="C1 Academic",
                role=Role.ACADEMIC,
                password_hash=_TEST_HASH,
            )
        )
        s.add(
            Equipment(
                equipment_id="EQ-00001",
                name="Optical microscope",
                location="Bio Lab",
                status=EquipmentStatus.AVAILABLE,
                created_at=now,
                updated_at=now,
            )
        )
        s.commit()
    engine.dispose()
    with live_server(db_url) as (base, _):
        yield base


def journey(page: Page, base: str) -> None:
    """Log in, search, book, cancel (REQ-ROLE-01, REQ-INV-07, REQ-BOOK-01, REQ-BOOK-13)."""
    page.goto(f"{base}/bookings")
    expect(page).to_have_url(f"{base}/login")

    page.get_by_label("Username").fill("c1_academic")
    page.get_by_label("Password").fill(TEST_PASSWORD)
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("link", name="Equipment").first).to_be_visible()

    page.goto(f"{base}/equipment")
    page.get_by_role("searchbox", name="Search").fill("microscope")
    page.get_by_role("button", name="Search").click()
    page.get_by_role("link", name="EQ-00001").click()

    start = (datetime.now(LONDON) + timedelta(days=next(_day))).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    page.locator("#book-start").fill(start.strftime("%Y-%m-%dT%H:%M"))
    page.locator("#book-end").fill((start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"))
    page.locator("#book-purpose").fill("Compatibility test")
    page.get_by_role("button", name="Book", exact=True).click()
    expect(page.get_by_role("status")).to_have_text("Booking confirmed.")

    page.goto(f"{base}/bookings")
    page.get_by_role("button", name="Cancel booking").first.click()
    expect(page.get_by_role("status")).to_have_text("Booking cancelled.")


def test_c1_core_journey(page: Page, base_url_live: str, browser_name: str) -> None:
    journey(page, base_url_live)


@pytest.mark.parametrize("device", ["iPhone 13", "Pixel 5"])
def test_c2_mobile_journey(
    device: str,
    browser: Browser,
    browser_name: str,
    playwright: Playwright,
    base_url_live: str,
    tmp_path: Path,
) -> None:
    if browser_name == "firefox":
        pytest.skip("Firefox does not support mobile device emulation")
    context = browser.new_context(**playwright.devices[device])
    page = context.new_page()
    try:
        journey(page, base_url_live)
    finally:
        for path in ("/equipment", "/bookings"):
            page.goto(f"{base_url_live}{path}")
            page.screenshot(path=str(tmp_path / f"{device}{path.replace('/', '_')}.png"), full_page=True)
        context.close()


@pytest.mark.parametrize("device", ["iPhone 13", "Pixel 5"])
@pytest.mark.parametrize("path", ["/equipment", "/bookings"])
def test_c2_page_fits_phone_width(
    device: str, path: str, browser: Browser, browser_name: str, playwright: Playwright, base_url_live: str
) -> None:
    """WCAG 2.2 SC 1.4.10 Reflow: no sideways scrolling. Compared with the real device width,
    because Chromium widens innerWidth to fit oversized content and would hide the overflow."""
    if browser_name == "firefox":
        pytest.skip("Firefox does not support mobile device emulation")
    screen = playwright.devices[device]["viewport"]["width"]
    context = browser.new_context(**playwright.devices[device])
    page = context.new_page()
    try:
        page.goto(f"{base_url_live}/login")
        page.get_by_label("Username").fill("c1_academic")
        page.get_by_label("Password").fill(TEST_PASSWORD)
        page.get_by_role("button", name="Log in").click()
        page.goto(f"{base_url_live}{path}")
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= screen, f"{device} {path}: content is {width}px wide on a {screen}px screen"
    finally:
        context.close()
