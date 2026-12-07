# Q4 defect log

Summary of defects found by Q4 testing. Full details, evidence and root cause are in each GitHub issue.

| ID | Defect | REQ | Severity | Found by | Found in commit | Status | Fix PR | Regression test |
|---|---|---|---|---|---|---|---|---|
| [#13](https://github.com/eoindn/ai-app/issues/13) | Logout returns 204 without a session | REQ-ROLE-01 | Low | S2 endpoint sweep | `a43b255` | Open: team to decide fix code or amend spec | | `test_s2_s3_authentication.py::test_api_requires_session[POST /api/auth/logout]` |
| [#15](https://github.com/eoindn/ai-app/issues/15) | 500 responses missing `X-Request-ID` header | REQ-DATA-06 | Low | S6 fault injection | `5a372b2` | Open | | `test_s5_s12_hardening.py::test_500_carries_request_id_header` |
| [#16](https://github.com/eoindn/ai-app/issues/16) | Search cannot find accented names, even typed exactly | REQ-INV-07 | Medium | S12 input tests | `5a372b2` | Open | | `test_s5_s12_hardening.py::test_search_treats_input_as_literal_text` (3 accented cases) |
| [#19](https://github.com/eoindn/ai-app/issues/19) | Server stalls for 30 s and fails when 16+ requests arrive at once | None direct (blocks REQ-BOOK-16 above 15) | **High** | D1 concurrency experiment, then cliff probe | `c7d7a6d` | Open | | `test_d1_concurrent_booking.py::test_exactly_one_booking_wins[N=20]`, `[N=50]` |
| [#38](https://github.com/eoindn/ai-app/issues/38) | Integer IDs of 2^63 or more crash the API with 500 | REQ-DATA-04, REQ-INV-08 | Low | S9 Schemathesis fuzzing | `b3570b5` | Open | | `test_s9_fuzzing.py::test_s9_no_server_error` (12 operations) |
| [#39](https://github.com/eoindn/ai-app/issues/39) | Valid passwords over 72 bytes crash user creation with 500 | REQ-DATA-04, REQ-ROLE-04 | Medium | S9 Schemathesis fuzzing | `b3570b5` | Open: team to decide byte limit or pre hash | | `test_s9_fuzzing.py::test_s9_no_server_error[POST /api/users]` |

## Status key
Open → Triaged (team agreed severity and owner) → In fix (`fix/` branch) → Fixed (PR merged, regression test passes) → Closed

## Test faults found along the way (not app defects)
These were mistakes in the AI generated tests, caught before they gave false results.

| Where | Problem | How it was caught | Fix |
|---|---|---|---|
| S2 route sweep | Found 0 API routes, so every check would pass while testing nothing | Guard test `test_route_discovery_is_not_empty` failed | Read routes from the routers instead of `app.routes` |
| D3 maintenance test | Injected failure fired before the gap it was meant to test, so a planted early commit was not caught | Planted bug check | Moved the failure to the task update with an SQLAlchemy attribute event |
| S9 fuzzing | First run passed 66 of 66, but 1990 of 2287 responses were 401: a fuzzed logout ended the shared admin session | Counting the status codes the fuzzer received | Log in afresh for every generated case |
| S6 error test | Checked the header first; when that failed the leak checks never ran | Reviewing why only one assertion was reported | Split into two tests, one per requirement |
