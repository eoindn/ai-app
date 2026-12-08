# Q4 evidence log: what was run, what happened, what it means

One row per risk in `docs/TEST-STRATEGY.md` §2. Every result links to a raw artefact in `docs/evidence/`.
Issues: #2 security, #3 data integrity, #4 performance, #5 reliability, #6 compatibility.
PRs: #41 security, #42 data integrity, #43 performance, #44 reliability, #45 compatibility, #47 fix for #15, #49 CI.

## Security (#2, PR #41)

| Risk | What I ran | Result | What it means | Evidence | Defects |
|---|---|---|---|---|---|
| S1 Role escalation | 143 cases generated from the SPEC §4 permission matrix; each role tries each action | 143/143 pass. Planted a role bug and an ownership bug: caught by 2 and 3 failures | The permission table is enforced on every route, and the tests are proven to catch a broken rule | `s1-role-escalation-run.txt`, commit `48f253c` | None |
| S2 No session | Every `/api` route with no cookie and with a forged cookie; every HTML route | 90/92 pass | Every route is protected except logout, which returns 204 without a session | `s2-s3-authentication-run.txt` | #13 |
| S3 Expired session | BVA at 8 h − 1 s, 8 h, 8 h + 1 s on `FixedClock`; old cookie replayed after logout | All pass | Expiry is exact to the second, and logout really ends the session | `s2-s3-authentication-run.txt` | None |
| S4 Known CVEs | `pip-audit` on pinned deps and the full environment (68 packages) | 0 known vulnerabilities | Clean today; it's a snapshot, so it now runs in CI on every PR | `s4-pip-audit*.txt`, `s4-s8-scan-triage.md` | None |
| S5 Username enumeration | Wrong password, unknown user, inactive user | Identical status and body | An attacker cannot tell which usernames exist | `s5-s12-hardening-run.txt` | None |
| S6 500 leaks internals | Fault injection: a service raises with paths and SQL in the message | No leak; body has a generic message and `request_id`. Header missing | No information disclosure; a correlation header gap only | `s5-s12-hardening-run.txt`, `fix-15-regression.md` | #15 (fixed, PR #47) |
| S7 Schedule privacy | Academic views a schedule with other users' bookings | Others' `user_id` and `purpose` are null | REQ-BOOK-15 holds | `s5-s12-hardening-run.txt` | None |
| S8 Insecure code | `bandit -r app` | 0 High, 0 Medium, 1 Low (false positive, triaged) | No secrets, raw SQL or weak crypto. Cannot see logic flaws like #13 | `s8-bandit.txt`, `s4-s8-scan-triage.md` | None |
| S9 Unexpected input | Schemathesis: 50 generated requests on each of 32 operations | 13 operations give 500 | Huge integers and long multibyte passwords crash the API instead of a 422 | `s9-fuzzing-results.md`, `s9-fuzzing-run.txt` | #38, #39 |
| S10 Cookie flags | Inspect `Set-Cookie` | `HttpOnly`, `SameSite=Lax`; `Secure` follows the setting | Cookie not readable by JavaScript or sent cross site | `s5-s12-hardening-run.txt` | None |
| S11 Plaintext passwords | DB hash format; search every response and captured log for the password | `$2b$` hashes; password never found | Passwords are stored and handled safely | `s5-s12-hardening-run.txt` | None |
| S12 SQL injection | `' OR 1=1--`, `%`, `_`, unicode in search | Injection treated as literal text. Accented names not found | No injection. A separate search bug with accents | `s5-s12-hardening-run.txt` | #16 |

## Data integrity (#3, PR #42)

| Risk | What I ran | Result | What it means | Evidence | Defects |
|---|---|---|---|---|---|
| D1 Double booking | Real uvicorn, file DB; N parallel clashing bookings, 20 rounds at N = 10, 15, 20, 50 | N = 10 and 15: exactly one winner in every round. N = 20 and 50: server stalls | The booking lock works. Above 15 the server freezes before the lock matters. Control: with the lock removed, 8 of 10 requests won one slot | `d1-concurrent-booking-run.txt`, `d1-lock-removed-control.txt`, `concurrency-cliff-probe.txt` | #19 |
| D2 Out of service atomicity | Fault injected after the status update | Nothing saved: status, bookings and history unchanged | No half saved state. A planted early commit was caught | `d2-d4-atomicity-audit-run.txt` | None |
| D3 Maintenance atomicity | Fault injected during start and complete | Task and equipment both unchanged | As D2. First version of the test missed a planted bug and was fixed | `d2-d4-atomicity-audit-run.txt`, `defect-log.md` | None |
| D4 Audit trail | Count history rows and `status_transition` log lines per change | Exactly one of each; none for rejected changes | Every change is traceable, once | `d2-d4-atomicity-audit-run.txt` | None |

## Performance (#4, PR #43)

| Risk | What I ran | Result | What it means | Evidence | Defects |
|---|---|---|---|---|---|
| P1 Writes degrade | Locust, 10, 50, 100 users with think time, 3 runs of 60 s | p95 at most 26 ms, 0 % errors | Passes the assumed SLO with a big margin. Less than one request in flight on average (Little's law) | `p1-p3-performance-results.md`, `perf/` | None at realistic load |
| P2 Reads slow | Same runs, search and schedule | p95 15 ms at 50 users; throughput linear (5.2, 25.2, 48.5 req/s) | Server never saturated | `perf/summary.md` | None |
| P3 Volume | 50 users with 5,000 extra bookings | p95 change under 20 % | Data growth is not a risk at this scale | `perf/summary.md` | None |
| Stress | No think time, 10 to 50 users | Steady at 15; at 16 serves about 5 s then nothing | Hard cliff at 16 concurrent requests. Locust still said 0 % failures (false confidence) | `perf/stress_u16_run1_stats_history.csv`, `perf-stress-console.txt` | #19 |

## Reliability (#5, PR #44)

| Risk | What I ran | Result | What it means | Evidence | Defects |
|---|---|---|---|---|---|
| R1 Data lost on restart | Write data, stop with SIGTERM and SIGKILL, restart, compare every table | Identical; sessions survive | Every change is committed before the reply. Control: with a commit removed, the test failed | `r1-r3-reliability-results.md` | None |
| R2 Sustained load | 10 minute soak, 50 users | 14,883 requests, 0 failures, p95 flat, memory flat 47 to 51 MB, `/health` 120/120 | No leak or slowdown over time. Cannot show #19 (never 16 in flight) | `soak/` | None |
| R3 Health check | Point the app at a missing DB | `/health` 503, then 200 once restored | Monitoring would see a lost DB. Control: hard coded "ok" failed the test | `r1-r3-reliability-results.md` | None |

## Compatibility (#6, PR #45 and #49)

| Risk | What I ran | Result | What it means | Evidence | Defects |
|---|---|---|---|---|---|
| C1 Browsers | Playwright: log in, search, book, cancel in Chromium, Firefox, WebKit | Pass in all three | No engine specific problems on desktop | `c1-c3-compatibility-results.md`, `c1-c2-browsers-run.txt` | None |
| C2 Phones | Emulated iPhone 13 and Pixel 5 | `/bookings` needs 565 px; Cancel cannot be pressed in Chromium | Booking management is broken on phones (WCAG 1.4.10) | `compat/*.png` | #23 |
| C3 Platforms | CI matrix: Ubuntu, Windows, macOS × Python 3.12, 3.13 (CI run 47658825118) | Ubuntu and macOS pass on both versions. Windows fails on both: the app cannot even be imported | Python 3.13 is fine. Windows lacks the time zone database, so a missing `tzdata` dependency stops the app. Browser tests on Linux also found `/equipment` overflowing phones, which macOS had hidden | PR #49 checks | #50, #51 |

## Across all suites

| What | Result | Evidence |
|---|---|---|
| Coverage | 81 % statement and branch (Q4 alone 80 %, Q1 and Q2 alone 59 %) | `coverage.md` |
| Defects found | 9: eight open (#13, #16, #19, #23, #38, #39, #50, #51) and #15 fixed | `defect-log.md` |
| Regression | #15: test failed before the fix and passes after; full suite otherwise identical | `fix-15-regression.md`, PR #47 |
| Test faults caught | 5 cases where a test would have passed while testing nothing (S2, S6, S9, D3, C2) | `defect-log.md` |
| CI gates | Tests, security scan, browsers and platform matrix block a merge; known defects are strict xfail | PR #49 |
