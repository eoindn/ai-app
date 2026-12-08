# C1 to C3: compatibility results and interpretation

Issue #6. Run 2026-11-26. Playwright 1.65.2, real browser engines, app on a live uvicorn server.
Command: `pytest tests/q4_nfr/compatibility --browser chromium --browser firefox --browser webkit`

## C1: core journey on desktop (log in, search, book, cancel)

| Chromium (Chrome, Edge) | Firefox | WebKit (Safari) |
|---|---|---|
| Pass | Pass | Pass |

Includes the redirect to `/login` when logged out (REQ-ROLE-01) and the native date and time pickers,
which each engine draws differently. No engine specific problems on desktop.

## C2: phones (emulated iPhone 13, 390 px, and Pixel 5, 393 px)

| Check | Chromium | WebKit | Firefox |
|---|---|---|---|
| Full journey | **Fail**: Cancel cannot be pressed | Pass | Skipped (no mobile emulation) |
| `/equipment` fits screen | Pass | Pass | Skipped |
| `/bookings` fits screen | **Fail**: 565 px content | **Fail**: 565 px content | Skipped |

Interpretation: one root defect (**#23**) with two symptoms. The bookings table needs 565 px. WebKit
keeps the page at phone size and scrolls sideways; Chromium zooms the whole page out and the Cancel
tap is intercepted. The equipment page passing is a control: the width check does not fail everything.
Screenshots: `compat/bookings-chromium-pixel5.png`, `compat/bookings-webkit-pixel5.png`.

## C3: platform matrix
Planned as a GitHub Actions matrix (Linux, Windows, macOS × Python 3.12, 3.13) in the CI step.

## Limits
- Emulation, not real phones: touch, zoom and on screen keyboards on real devices may differ.
- Firefox mobile was not covered, because Playwright cannot emulate it.
- Only the main academic journey was tested, not admin or technician pages.

## False confidence found
The first C2 width check compared against `window.innerWidth`. Chromium widened `innerWidth` to
565 px to fit the table, so the check reported no overflow. Comparing with the real device width
exposed it. Lesson: measure against the device, not against what the page reports about itself.

## Re-score
- C1: L 2 → 1 (works in all engines).
- C2: L 2 → 3 (defect confirmed), I 1 → 2 (blocks cancelling on phones and fails WCAG AA).
