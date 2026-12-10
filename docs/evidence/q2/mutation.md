# Q2 mutation analysis: booking modules

**What:** every mutant of `app/domain/booking.py`, `app/services/bookings.py` and
`app/repositories/bookings.py`, run against the Q2 integration suite (`tests/q2_integration`).
**When:** 27 Nov – 1 Dec 2026, Windows 11, Python 3.12.10.
**Tool:** a small AST mutation runner (mutmut does not run natively on Windows). It works on a
copy of the repository, so the real source is never changed. Operators, generated for every
matching node: comparison swap (`<`↔`<=`, `>`↔`>=`, `==`↔`!=`, `in`↔`not in`), `and`↔`or`,
integer constant +1, and deleting a `raise`. A mutant is **killed** if any Q2 test fails.
Raw results: `mutants-raw.json`.

## Results

| | Mutants | Killed by Q2 | Score |
|---|---|---|---|
| First run | 63 | 52 | **82.5%** |
| After adding the 3 missing tests (IT-WF-16, IT-RP-01/04) | 63 | 55 | **87.3%** |
| Q2 + Q1 unit tests together (survivors re-run against `tests/q1_testing_unit`) | 63 | 63 | **100%** |

By file (first run): `domain/booking.py` 26/35, `services/bookings.py` 20/20, `repositories/bookings.py` 6/8.

## The 11 survivors and what they mean

| Survivor | Cause | Verdict |
|---|---|---|
| domain L33, L34: no-timezone check weakened / deleted | Pydantic `AwareDatetime` rejects naive datetimes before this code runs | Unreachable through the API. Killed by Q1 |
| domain L39, L40: `end <= start` → `<`, or deleted | Any end at or before start also fails the 30-minute minimum: same 422, same field `end` | Equivalent at API level (redundant check). Killed by Q1 |
| domain L54 (×3), L59: overlap rule / CONFIRMED filter | The SQL pre-filter only returns CONFIRMED, truly overlapping rows | Hidden by the repository. Killed by Q1 |
| **repo L29, L30: SQL `<` → `<=`, `>` → `>=`** | The domain rule filters the extra touching rows back out | **Hidden by the domain, and nothing tested the SQL alone.** Fixed: `test_booking_repository.py` (IT-RP-01..06) |
| **domain L69: `now < end` → `now <= end` in `is_active_at`** | No test checked out equipment exactly when the booking ends | **Missing boundary test.** Fixed: IT-WF-15/16 |

## Interpretation

1. **Defence in depth hides faults from integration tests.** The overlap rule is enforced twice, in
   SQL and in Python. Break either alone and the other masks it, so API-level tests cannot tell
   which layer works. A green API suite gave false confidence about each layer on its own.
   That is why Q1 (domain) and the new repository tests are needed alongside the API tests.
2. **Three survivors exposed two genuine gaps** (the SQL pre-filter, 2 mutants; check-out at the booking end, 1 mutant), found only by mutation, not by coverage: the lines were
   covered (executed) but their boundaries were not checked. Coverage 97–100% on these files did
   not reveal them.
3. **Four survivors are not test weaknesses**: unreachable or equivalent code. They point to
   redundant code in `validate_window` (a code-quality observation, not a defect).
4. **Limits:** only three files and four operator types were mutated; services outside booking
   were not. The runner recorded *whether* a mutant was killed, not *which* test killed it, so a
   kill could in principle come from the timing-based concurrency tests; recording the killing
   test would make the result more convincing.

## Full results

| File | Mutation | Q2 result (first run) | After gap tests | Note |
|---|---|---|---|---|
| `domain/booking.py` | L12: 30 -> 31 | killed | killed |  |
| `domain/booking.py` | L13: 8 -> 9 | killed | killed |  |
| `domain/booking.py` | L14: 30 -> 31 | killed | killed |  |
| `domain/booking.py` | L15: 15 -> 16 | killed | killed |  |
| `domain/booking.py` | L28: And -> Or | killed | killed |  |
| `domain/booking.py` | L28: Eq -> NotEq | killed | killed |  |
| `domain/booking.py` | L28: Eq -> NotEq | killed | killed |  |
| `domain/booking.py` | L28: Eq -> NotEq | killed | killed |  |
| `domain/booking.py` | L28: 0 -> 1 | killed | killed |  |
| `domain/booking.py` | L28: 0 -> 1 | killed | killed |  |
| `domain/booking.py` | L28: 0 -> 1 | killed | killed |  |
| `domain/booking.py` | L33: Or -> And | SURVIVED | survives (killed by Q1) | Unreachable via API: Pydantic AwareDatetime rejects naive datetimes first (IT-BV-20) |
| `domain/booking.py` | L34: delete raise | SURVIVED | survives (killed by Q1) | Unreachable via API: Pydantic AwareDatetime rejects naive datetimes first (IT-BV-20) |
| `domain/booking.py` | L36: delete raise | killed | killed |  |
| `domain/booking.py` | L38: delete raise | killed | killed |  |
| `domain/booking.py` | L39: LtE -> Lt | SURVIVED | survives (killed by Q1) | Equivalent at API level: end <= start also fails the 30-minute minimum, same 422 and field |
| `domain/booking.py` | L40: delete raise | SURVIVED | survives (killed by Q1) | Equivalent at API level: end <= start also fails the 30-minute minimum, same 422 and field |
| `domain/booking.py` | L42: Lt -> LtE | killed | killed |  |
| `domain/booking.py` | L43: delete raise | killed | killed |  |
| `domain/booking.py` | L44: Gt -> GtE | killed | killed |  |
| `domain/booking.py` | L45: delete raise | killed | killed |  |
| `domain/booking.py` | L46: Lt -> LtE | killed | killed |  |
| `domain/booking.py` | L47: delete raise | killed | killed |  |
| `domain/booking.py` | L48: Gt -> GtE | killed | killed |  |
| `domain/booking.py` | L49: delete raise | killed | killed |  |
| `domain/booking.py` | L54: And -> Or | SURVIVED | survives (killed by Q1) | Hidden by the SQL pre-filter, which only returns truly overlapping rows |
| `domain/booking.py` | L54: Lt -> LtE | SURVIVED | survives (killed by Q1) | Hidden by the SQL pre-filter, which only returns truly overlapping rows |
| `domain/booking.py` | L54: Lt -> LtE | SURVIVED | survives (killed by Q1) | Hidden by the SQL pre-filter, which only returns truly overlapping rows |
| `domain/booking.py` | L59: Eq -> NotEq | killed | killed |  |
| `domain/booking.py` | L59: And -> Or | SURVIVED | survives (killed by Q1) | Hidden by the SQL pre-filter, which only returns CONFIRMED overlapping rows |
| `domain/booking.py` | L64: And -> Or | killed | killed |  |
| `domain/booking.py` | L64: In -> NotIn | killed | killed |  |
| `domain/booking.py` | L64: In -> NotIn | killed | killed |  |
| `domain/booking.py` | L69: LtE -> Lt | killed | killed |  |
| `domain/booking.py` | L69: Lt -> LtE | SURVIVED | killed by IT-WF-16 | Missing test, added |
| `services/bookings.py` | L44: Eq -> NotEq | killed | killed |  |
| `services/bookings.py` | L45: delete raise | killed | killed |  |
| `services/bookings.py` | L51: delete raise | killed | killed |  |
| `services/bookings.py` | L66: delete raise | killed | killed |  |
| `services/bookings.py` | L84: delete raise | killed | killed |  |
| `services/bookings.py` | L89: Eq -> NotEq | killed | killed |  |
| `services/bookings.py` | L101: delete raise | killed | killed |  |
| `services/bookings.py` | L102: And -> Or | killed | killed |  |
| `services/bookings.py` | L102: NotEq -> Eq | killed | killed |  |
| `services/bookings.py` | L103: delete raise | killed | killed |  |
| `services/bookings.py` | L112: delete raise | killed | killed |  |
| `services/bookings.py` | L113: And -> Or | killed | killed |  |
| `services/bookings.py` | L113: NotEq -> Eq | killed | killed |  |
| `services/bookings.py` | L114: delete raise | killed | killed |  |
| `services/bookings.py` | L115: NotEq -> Eq | killed | killed |  |
| `services/bookings.py` | L116: delete raise | killed | killed |  |
| `services/bookings.py` | L118: GtE -> Gt | killed | killed |  |
| `services/bookings.py` | L119: delete raise | killed | killed |  |
| `services/bookings.py` | L136: Or -> And | killed | killed |  |
| `services/bookings.py` | L136: Eq -> NotEq | killed | killed |  |
| `repositories/bookings.py` | L27: Eq -> NotEq | killed | killed |  |
| `repositories/bookings.py` | L28: Eq -> NotEq | killed | killed |  |
| `repositories/bookings.py` | L29: Lt -> LtE | SURVIVED | killed by IT-RP-01/04 | Missing test, added |
| `repositories/bookings.py` | L30: Gt -> GtE | SURVIVED | killed by IT-RP-01/04 | Missing test, added |
| `repositories/bookings.py` | L38: Eq -> NotEq | killed | killed |  |
| `repositories/bookings.py` | L46: Eq -> NotEq | killed | killed |  |
| `repositories/bookings.py` | L47: Eq -> NotEq | killed | killed |  |
| `repositories/bookings.py` | L48: Gt -> GtE | killed | killed |  |
