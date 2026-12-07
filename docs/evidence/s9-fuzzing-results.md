# S9: API fuzzing results and interpretation

Issue #2. Run 2026-12-03 on commit `b3570b5`. Schemathesis 4.34.4, Hypothesis derandomised (same requests every run),
50 examples per operation, all 32 `/api` operations, logged in as admin.
Command: `pytest tests/q4_nfr/security/test_s9_fuzzing.py`. Raw output: `s9-fuzzing-run.txt`.

## Result

| Check | Operations | Pass | Fail | Defect |
|---|---|---|---|---|
| No 5xx (REQ-DATA-04) | 32 | 19 | 13 | #38 (12 operations), #39 (`POST /api/users`) |
| Response matches schema | 32 | 20 | 12 | Same #38 crashes; no schema mismatches |

## Defects
- **#38**: any integer ID or query value of 2^63 or more gives 500. SQLite integers are 64 bit, but the routes
  accept any Python int. Boundary confirmed by hand: `9223372036854775807` → 404, `9223372036854775808` → 500.
- **#39**: the spec allows 8 to 64 *characters*, but bcrypt allows 72 *bytes*. 37 × `é` (74 bytes) gives 500.
  Login is not affected.

## False confidence found
The first run passed everything: 66 of 66. Counting status codes showed that 1990 of 2287 responses were 401.
The fuzzer had called `POST /api/auth/logout` early, which ended the shared admin session, so every later
request was rejected before it reached any real code. A path filter meant to exclude `/health` was also
silently ignored. Fix: log in afresh for every generated case, and apply the filter to the lazy schema.
After the fix: 764 × 422, 415 × 404, 174 × 200, 51 × 201, 20 × 409, and both defects appeared.
Lesson: a green fuzz run means nothing until you check what the responses actually were.

## Limits
- Admin only. Other roles get 403 early, so they would reach less code.
- Random IDs almost never match real records, so deep paths (state transitions on real items) are covered by
  the D and S tests, not by S9.
- The schema check is weak. FastAPI documents 422 with a loose schema that also accepts the app's
  `{"error": ...}` body, and 403, 404 and 409 are not documented at all.
- 50 examples per operation; more examples could find more.

## Re-score
S9: L 2 → 3 (two defects confirmed). I stays 2 (generic 500 body, no leak, no data change).
