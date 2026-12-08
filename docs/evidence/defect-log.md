# Q4 defect log

Summary of defects found by Q4 testing. Full details, evidence and root cause are in each GitHub issue.

| ID | Defect | REQ | Severity | Found by | Found in commit | Status | Fix PR | Regression test |
|---|---|---|---|---|---|---|---|---|
| [#13](https://github.com/eoindn/ai-app/issues/13) | Logout returns 204 without a session | REQ-ROLE-01 | Low | S2 endpoint sweep | `dfa04a5` | Open: team to decide fix code or amend spec | | `test_s2_s3_authentication.py::test_api_requires_session[POST /api/auth/logout]` |
| [#15](https://github.com/eoindn/ai-app/issues/15) | 500 responses missing `X-Request-ID` header | REQ-DATA-06 | Low | S6 fault injection | `698a583` | Open | | `test_s5_s12_hardening.py::test_500_carries_request_id_header` |
| [#16](https://github.com/eoindn/ai-app/issues/16) | Search cannot find accented names, even typed exactly | REQ-INV-07 | Medium | S12 input tests | `698a583` | Open | | `test_s5_s12_hardening.py::test_search_treats_input_as_literal_text` (3 accented cases) |
| [#19](https://github.com/eoindn/ai-app/issues/19) | Server stalls for 30 s and fails when 16+ requests arrive at once | None direct (blocks REQ-BOOK-16 above 15) | **High** | D1 concurrency experiment, then cliff probe | `26389a3` | Open | | `test_d1_concurrent_booking.py::test_exactly_one_booking_wins[N=20]`, `[N=50]` |
| [#23](https://github.com/eoindn/ai-app/issues/23) | Bookings table overflows phone screens; Cancel unreachable in Chrome | None in SPEC (WCAG 2.2 SC 1.4.10; blocks REQ-BOOK-13 on phones) | Medium | C2 mobile tests | `f8a731f` | Open | | `test_c1_c2_browsers.py::test_c2_page_fits_phone_width` (`/bookings` cases) |
| [#38](https://github.com/eoindn/ai-app/issues/38) | Integer IDs of 2^63 or more crash the API with 500 | REQ-DATA-04, REQ-INV-08 | Low | S9 Schemathesis fuzzing | `b3570b5` | Open | | `test_s9_fuzzing.py::test_s9_no_server_error` (12 operations) |
| [#39](https://github.com/eoindn/ai-app/issues/39) | Valid passwords over 72 bytes crash user creation with 500 | REQ-DATA-04, REQ-ROLE-04 | Medium | S9 Schemathesis fuzzing | `b3570b5` | Open: team to decide byte limit or pre hash | | `test_s9_fuzzing.py::test_s9_no_server_error[POST /api/users]` |
| [#50](https://github.com/eoindn/ai-app/issues/50) | App cannot start on Windows: `Europe/London` time zone not found (`tzdata` missing) | None direct (C3) | Medium | C3 CI platform matrix, run 47658825118 | `20b8501` | Open | | CI jobs `Platform matrix (windows-latest, *)` |
| [#51](https://github.com/eoindn/ai-app/issues/51) | `/equipment` overflows phone width on Linux in Chromium and WebKit | None in SPEC (WCAG 2.2 SC 1.4.10) | Low | C2 in CI on Linux, run 47658825118 | `20b8501` | Open | | `test_c1_c2_browsers.py::test_c2_page_fits_phone_width` (`/equipment` cases, Linux) |

## Status key
Open → Triaged (team agreed severity and owner) → In fix (`fix/` branch) → Fixed (PR merged, regression test passes) → Closed

## Test faults found along the way (not app defects)
These were mistakes in the AI generated tests, caught before they gave false results.

| Where | Problem | How it was caught | Fix |
|---|---|---|---|
| S2 route sweep | Found 0 API routes, so every check would pass while testing nothing | Guard test `test_route_discovery_is_not_empty` failed | Read routes from the routers instead of `app.routes` |
| D3 maintenance test | Injected failure fired before the gap it was meant to test, so a planted early commit was not caught | Planted bug check | Moved the failure to the task update with an SQLAlchemy attribute event |
| C2 mobile width test | Compared page width with `innerWidth`, which Chromium widens to fit oversized content, and only checked `/equipment`; would have passed | Investigating why the Chromium journey failed while the width check passed | Compare with the real device width from the device profile, and check `/bookings` too |
| S9 fuzzing | First run passed 66 of 66, but 1990 of 2287 responses were 401: a fuzzed logout ended the shared admin session | Counting the status codes the fuzzer received | Log in afresh for every generated case |
| S6 error test | Checked the header first; when that failed the leak checks never ran | Reviewing why only one assertion was reported | Split into two tests, one per requirement |
