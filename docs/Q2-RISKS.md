# LEMMS – Q2 Functional & Integration Testing: Risk Register and Traceability

**Scope (brief, Q2):** test the functional requirements and the interactions between components:
workflows, data validation, business rules, user permissions, data persistence and integration
points, under expected and unexpected conditions. Source of truth: `docs/SPEC.md` (v0.1).

Q2 focuses on the **booking** feature and the workflows that touch it (equipment status,
faults, maintenance, reports). Unit-level rules are covered by Q1 (`tests/q1_testing_unit/`);
non-functional attributes by Q4 (`docs/TEST-STRATEGY.md`). Where a risk is shared with Q4,
the Q4 ID is given in the *See also* column: Q2 checks the functional behaviour in-process,
Q4 checks the quality attribute (for example under load against a running server).

---

## 1. Risk scoring

Same scale as the Q4 strategy so the two registers can be read together:

- **Likelihood (L)** 1–3: how likely the defect is, given the design (AI-generated code, SQLite, in-process lock).
- **Impact (I)** 1–3: harm if it reaches users (3 = double booking, unauthorised access, lost or corrupted data).
- **Risk = L × I** → **Critical** 9 · **High** 6 · **Medium** 3–4 · **Low** 1–2.
- **Adaptive re-score:** a defect found raises L to 3; a clean, repeatable pass lowers L by 1 (minimum 1).
  Impact never changes from test results.

## 2. Risk register

All tests are in `tests/q2_integration/`. Test IDs are in the pytest ids and docstrings.

| # | Risk | REQ IDs | Technique | Tests | L | I | Priority | Result | Re-score | See also |
|---|---|---|---|---|---|---|---|---|---|---|
| **F1** | Overlap logic lets two bookings share a slot, or wrongly blocks touching slots (off-by-one on `<` / `<=`) | REQ-BOOK-07 | Equivalence partitioning + BVA on intervals; SQL pre-filter tested alone | IT-BK-01..11, IT-RP-01..06 | 3 | 3 | **Critical 9** | 17/17 pass | L2 → **High 6** | Q1 booking unit tests |
| **F2** | Simultaneous requests both pass the conflict check and double-book | REQ-BOOK-16 | Concurrency test: 8 clients behind a barrier, 5 rounds, file DB | IT-CC-01..03 | 3 | 3 | **Critical 9** | 3/3 pass; fails with the lock disabled | L2 → **High 6** | Q4 D1, P1 |
| **F3** | Out of service half-saves (status changed but bookings not cancelled, or the reverse), or cancels the wrong bookings | REQ-STAT-06, REQ-DATA-05 | Scenario test + fault injection (monkeypatch) | IT-WF-06, IT-WF-07 | 2 | 3 | **High 6** | 2/2 pass | L1 → Medium 3 | Q4 D2 |
| **F4** | A user views, lists or cancels someone else's booking | REQ-BOOK-11/12/13, REQ-ROLE-05 | Decision table (role × ownership) from SPEC §4 | IT-AC-09..23 | 2 | 3 | **High 6** | 15/15 pass | L1 → Medium 3 | Q4 S1 |
| **F5** | Booking endpoints usable without a valid session (none, logged out, expired) | REQ-ROLE-01, REQ-ROLE-03 | Negative tests; BVA on session age (8 h ± 1 min) | IT-AC-01..08 | 2 | 3 | **High 6** | 8/8 pass | L1 → Medium 3 | Q4 S2, S3 |
| **F6** | Booking accepted on OUT_OF_SERVICE equipment or with an outstanding HIGH/CRITICAL fault | REQ-BOOK-08, REQ-BOOK-09, REQ-FAULT-06 | Decision tables: 4 equipment states; 4 severities × 3 fault states | IT-BR-01..18 | 2 | 3 | **High 6** | 18/18 pass | L1 → Medium 3 | – |
| **F7** | Stored times shifted by a timezone (naive datetimes accepted, offsets lost in SQLite) | SPEC §1.2 | Negative test + round-trip of a non-UTC offset | IT-BV-20, IT-BV-21 | 2 | 3 | **High 6** | 2/2 pass | L1 → Medium 3 | – |
| **F8** | Invalid booking windows accepted (duration, slot, past, more than 30 days ahead) | REQ-BOOK-02..06 | BVA, one 15-minute step either side of each limit | IT-BV-01..14 | 2 | 2 | Medium 4 | 14/14 pass | L1 → Low 2 | Q1 booking unit tests |
| **F9** | Bad input crashes (500), is partly saved, or sets fields the caller must not set (status, owner) | REQ-DATA-02, REQ-DATA-03, REQ-BOOK-01, REQ-BOOK-10 | Negative testing, equivalence partitioning, order-of-checks test | IT-BV-15..19, IT-BV-22..27 | 2 | 2 | Medium 4 | 11/11 pass | L1 → Low 2 | Q4 S9 |
| **F10** | Cancel rules wrong: cancel after start, cancel twice, missing audit fields | REQ-BOOK-13, REQ-BOOK-14 | BVA on the injected clock around `start`; unknown ID | IT-BR-19..23, IT-AC-28 | 2 | 2 | Medium 4 | 6/6 pass | L1 → Low 2 | – |
| **F11** | Schedule leaks other users' identity to academics, or shows cancelled/finished bookings | REQ-BOOK-15 | Role-based comparison; clock moved past `end` | IT-AC-24..27 | 2 | 2 | Medium 4 | 4/4 pass | L1 → Low 2 | Q4 S7 |
| **F12** | Equipment status workflows inconsistent: check-out without an active booking, history missing or out of order | REQ-STAT-05, REQ-STAT-07 | State-transition + scenario testing; BVA on the booking end | IT-WF-01..05, IT-WF-15..16 | 2 | 2 | Medium 4 | 7/7 pass | L1 → Low 2 | Q1 status unit tests, Q4 D4 |
| **F13** | Maintenance and equipment status get out of sync, or the wrong technician can act | REQ-MAINT-05, REQ-MAINT-06, SPEC §3.1 T7/T8 | Scenario + state-transition testing | IT-WF-08..12 | 2 | 2 | Medium 4 | 5/5 pass | L1 → Low 2 | Q4 D3 |
| **F14** | Reports disagree with the data; data lost on restart | REQ-REP-01, REQ-DATA-01 | Cross-check report vs. equipment states; two app instances on one file DB | IT-WF-13, IT-WF-14 | 1 | 3 | Medium 3 | 2/2 pass | L1 → Medium 3 | Q4 R1 |

**Totals:** 114 tests, 114 pass, 0 defects found by Q2. Mutation score 87.3% (Q2 alone), 100% with Q1 (see §3).

## 3. Evidence that the tests can fail

Passing tests only build confidence if they would fail when the code is wrong. Checks done so far:

| Check | Result | What it shows |
|---|---|---|
| Overlap rule mutated `<` → `<=` in `app/domain/booking.py` only, then in `app/repositories/bookings.py` only, then in both | One layer only: all 11 IT-BK tests pass. Both layers: IT-BK-06 and IT-BK-07 fail | F1 boundaries are tested end to end, but the API tests only see a fault when **both** copies of the rule are wrong (re-checked 10 Dec 2026). Each layer needs its own tests: IT-RP for the SQL, Q1 for the domain |
| CONFIRMED filter removed from the domain rule only | All tests still passed | The SQL query in `repositories/bookings.py` also filters, so the domain check is redundant there. A test only sees the combined behaviour (false confidence about the domain function on its own) |
| `_booking_lock` disabled via monkeypatch | IT-CC-01 failed (4 of 8 requests double-booked) | F2 test detects the race |
| Booking-cancel query made to raise mid-transaction | 500, and nothing saved (IT-WF-07) | F3 rollback works, and the test checks it |

**Mutation analysis** (full write-up: `docs/evidence/q2/mutation.md`): 63 mutants of the three booking modules. Q2 killed 52 (82.5%). Of the 11 survivors, 3 exposed two real gaps (the SQL pre-filter was never tested alone, 2 mutants; check-out at the exact booking end was untested, 1 mutant), now closed by IT-RP-01..06 and IT-WF-15/16 (87.3%). The other 8 are unreachable through the API, equivalent, or hidden by the second layer of the overlap rule, and all 8 are killed by the Q1 unit tests (Q1 + Q2 = 100%).

## 4. Coverage (Q2 tests only, 27 Nov 2026)

Measured with `pytest tests/q2_integration --cov=app --cov-branch` (pytest-cov 7.1.0, coverage 7.17.5).
Full report: `docs/evidence/q2/coverage.txt`.

| Area | Line + branch coverage | Interpretation |
|---|---|---|
| `app/services/bookings.py` | 98% → **100%** | Only miss was cancel of an unknown ID (line 112). Found by coverage, closed by IT-AC-28 |
| `app/domain/booking.py` | 97% | Line 34 (naive datetime) is unreachable through the API: Pydantic `AwareDatetime` rejects it first (IT-BV-20). Defence in depth, covered by Q1 unit tests |
| `app/repositories/bookings.py` | 100% | |
| `app/services/equipment.py` | 73% | Misses are equipment create/update/delete/search (REQ-INV), outside Q2's booking focus |
| `app/services/maintenance.py`, `reports.py` | 68%, 66% | Only the parts used by the booking workflows are exercised |
| `app/web/routes.py` | 25% | HTML routes are not in Q2 scope (Q3, Q4 C1) |
| `app/seed.py` | 0% | Not application behaviour |
| **Whole `app/` package** | **70%** | |

Coverage shows what was *executed*, not what was *checked*: a line can run without any assertion on its
result. That is why §3 and the mutation analysis matter more than the headline 70%.

## 5. Residual risks (not covered by Q2)

| Risk | Why not covered | Mitigation / owner |
|---|---|---|
| Several worker processes double-book (the lock is in-process only) | Unsupported by design (SPEC §7) | Documented; Q4 D1/P1 measures behaviour under load |
| Bursts larger than 8 simultaneous requests | IT-CC uses 8 clients; Q4 found 16+ simultaneous requests stall the server (#19, open) | No Q2 evidence above 8. Hold release until #19 is fixed |
| HTML pages and forms behave differently from the API | Q2 tests the JSON API only | Q3 exploratory / accessibility, Q4 C1 (Playwright) |
| Equipment, fault and maintenance CRUD outside the booking journeys | Out of Q2's booking focus | Q1 unit tests; candidates for further Q2 work |
| Daylight-saving-time edges (Europe/London) | The fixed clock is in December (GMT), so UTC equals local time | Add a test with the clock set in summer time |

## 6. Next steps

1. Update *Result* and *Re-score* after every CI run on the Q2 PRs.
2. Record which test kills each mutant, to rule out timing-dependent kills from the concurrency tests.
