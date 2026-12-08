# Code coverage (statement and branch)

Run 2026-12-06 with pytest-cov, `--cov=app --cov-branch`. Measured on a local throwaway merge of `main` with
the Q4 branches (`test/2-nfr-security` to `test/6-nfr-compatibility`), so every team suite runs against the same code.
Playwright tests (C1, C2) are excluded because their browsers were not installed on this machine.

| Suite | Tests | Coverage |
|---|---|---|
| Q1 unit + Q2 integration | 261 | 59 % |
| Q4 only | 262 + 39 subtests | 80 % |
| All together | 523 + 39 subtests | **81 %** |

Q4 tests alone reach more code than Q1 and Q2 together, because S1 and S2 call every API route.
They add 22 points to the team total.

## Weakest modules (all suites)

| Module | Cover | Why |
|---|---|---|
| `app/seed.py` | 0 % | Script, run by hand; not part of the running app |
| `app/web/routes.py` | 33 % | HTML pages are only exercised by Playwright, which runs against a separate uvicorn process |
| `app/domain/timeutil.py` | 56 % | Helpers covered by the open Q1 PR #34, not yet merged |

## Limits: what the number does not show

- **Out of process code is not counted.** D1, R1 to R3, P1 to P3 and C1 to C2 drive a real uvicorn process, which
  pytest-cov does not measure. So the real coverage of HTML routes and concurrency paths is higher than shown,
  but unmeasured.
- **Coverage is not correctness.** A line can run without any assertion checking it. The planted bug checks
  in S1, D1 to D3, R1 and R3 prove the assertions catch real faults, which is stronger evidence than this percentage.
- **Line hit is not requirement met.** #16 (accented search) and #39 (long passwords) sit on lines that were
  already covered; it took specific inputs to expose them.
