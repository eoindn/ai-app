# Defect #15 fix: regression evidence

Branch `fix/15-request-id-on-500`, based on `test/2-nfr-security` at `a0fcbf0`. Run 2026-12-06.

## Root cause
The catch all `@app.exception_handler(Exception)` runs in Starlette's `ServerErrorMiddleware`, which is outside
`RequestContextMiddleware`. The 500 response never passed through the middleware's `send_wrapper`, the only place
the header was added.

## Fix
`app/api/errors.py`: the 500 handler sets `X-Request-ID` itself, using the ID the middleware already stored in
`request.state`. One file, 7 lines added, 1 removed.

## Regression test
`pytest tests/q4_nfr/security/test_s5_s12_hardening.py -k 500 -v`

| Test | Before fix | After fix |
|---|---|---|
| `test_500_carries_request_id_header` | FAILED: `assert None == 'trace-123'` | PASSED |
| `test_500_hides_internal_details` | PASSED | PASSED |

## Full suite (`pytest`)
| | Failed | Passed |
|---|---|---|
| Before fix | 31 | 251 |
| After fix | 30 | 252 |

The only change is `test_500_carries_request_id_header` going from failed to passed. The remaining 30 failures are the
open defects #13 (2), #16 (3) and #38 and #39 (25, S9), identical before and after, so the fix broke nothing.
`ruff check app` and `mypy app` pass.
