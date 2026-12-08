# Q4 release decision

Based on `q4-evidence-log.md` and the re-scored risks in `docs/TEST-STRATEGY.md` §2.

## Decision: not ready for release. Ready for a supervised pilot once #19 is fixed.

## Why not now
**#19 is a release blocker.** 16 requests arriving together freeze the whole server for about 30 s, and
then requests fail. Realistic load never gets there: at 100 users there is about 0.3 requests in flight
(P1). But reaching it needs no skill. One script, one impatient user with many tabs, or a burst at the
start of term is enough, and while it lasts nobody can book and `/health` stops answering. It is an
availability failure (STRIDE: denial of service) that anyone can trigger. The root cause is known
(a blocking DB call inside an async dependency, with a 15 connection pool), so the fix is likely small.

## What the evidence supports
| Area | Confidence | Why |
|---|---|---|
| Access control | High | S1 decision table (143 cases) and S2 sweep, both proven by planted bugs |
| Sessions and passwords | High | S3 boundary tests, S10, S11, scans clean |
| Data integrity | High below 16 concurrent requests | D1 never double booked; D2 to D4 nothing half saved, planted bugs caught |
| Persistence | High | R1 survives a crash; control proves the test can fail |
| Performance at realistic load | High | p95 under 26 ms at 100 users, 0 errors, 10 min soak flat |
| Phones | Low | #23: cancelling a booking fails on Chromium phones |

## Residual risks, if released after #19 is fixed
| Defect or risk | Severity | Recommendation |
|---|---|---|
| #23 bookings table on phones | Medium | Fix before the pilot if staff use phones; otherwise document "desktop only" |
| #39 long multibyte passwords give 500 | Medium | Fix (validate bytes, not characters). Admin only path, no data damage |
| #16 accented names not found | Medium | Accept for the pilot; affects search usability only |
| #38 huge integer IDs give 500 | Low | Accept; no data change or leak |
| #50 app cannot start on Windows | Medium | Fix (add `tzdata`); one line. Irrelevant if the server is Linux |
| #51 `/equipment` overflows phones on Linux | Low | Fix with #23 (same cause family) |
| #13 logout without a session | Low | Accept, or team amends the spec |
| No rate limiting, no CSRF tokens | Accepted by design (SPEC §7) | Revisit before any public deployment |

## What this decision does not cover (limits)
- One uvicorn worker on a laptop; production hardware and multiple workers were not tested.
- The performance target is assumed, because SPEC has none.
- Phones were emulated, not real devices.
- Coverage of HTML routes is low (33 %) because browser tests run out of process.
- A 10 minute soak cannot show slow leaks over days.

## Exit criteria for the pilot
1. #19 fixed, with D1 at N = 20 and 50 passing and the stress test steady at 50 users.
2. Removing #19 from `KNOWN_DEFECTS` turns CI green, which proves the regression.
3. #23 fixed or the pilot limited to desktop.
