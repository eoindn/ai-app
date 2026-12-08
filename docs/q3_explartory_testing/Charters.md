# Q3 Exploratory, Usability and Accessibility Testing: Charters

**Tester:** Luca Hamblen (2413720)
**Module:** CPS6002, Assessment 2, Q3
**Application:** LEMMS (Laboratory Equipment & Maintenance Management System)
**Source of requirements:** docs/SPEC.md
**Branch:** q3-exploratory-accessibility

## Purpose
The purpose of this document is to design and complete charters for exploratory, usability and accessibility testing; undertake sessions to find any unexpected bugs, outputs and edge cases that rigid test scripts have missed.

## Approach
- Session-based exploratory testing: one charter per time-boxed session (30-60 min)
- Charter format: Explore [area] with [approach] to discover [risk]
- Usability judged against Nielsen's 10 heuristics
- Accessibility judged against WCAG 2.2 AA, using axe, Lighthouse, WAVE and keyboard/screen reader checks
- Every defect is filed as a GitHub issue and linked back to its charter

## Environment (fill in when you run the sessions)
- Build / commit hash: e13e8d4
- Browser and version: Google Chrome Version 158.0.8127.108, Windows 11
- Start-up: python -m app.seed, then uvicorn app.main:app --reload
- Test users / roles: admin, technician, academic, Logged out


## Charter overview
| ID | Mission (short) | REQ IDs | Status |
|----|-----------------|---------|--------|
| LH-01 | Access Level Control | REQ-ROLE-01, 03, 05, 06, REQ-INV-09, REQ-BOOK-11, 12, 13, REQ-FAULT-04, REQ-MAINT-01 | Not started |
| LH-02 | Fault Reporting | REQ-FAULT-01, 02, 03, 04, 05, 06 | Not started |
| LH-03 | Error Messages and Feedback | REQ-DATA-02, 04, REQ-ROLE-02, 05, REQ-BOOK-07, REQ-INV-02, 04 | Not started |
| LH-04 | First Journey | REQ-ROLE-02, 03, REQ-INV-07, REQ-BOOK-01, 11, 13, 14, REQ-FAULT-01 | Not started |
| LH-05 | Booking Boundaries | REQ-BOOK-02, 03, 04, 05, 06, 07, 16 | Not started |
| LH-06 | Equipment Status | REQ-STAT-02, 03, 05, 06, 07, REQ-BOOK-08, 09 | Not started |
| LH-07 | Maintenance Lifecycle | REQ-MAINT-02, 03, 04, 05, 06, 07, 08 | Not started |
| LH-08 | Equipment CRUD | REQ-INV-01, 02, 03, 05, 06, 07, 08 | Not started |


## LH-01 = access level control
**Mission**: Explore access controls by attempting forbidden actions as each role to discover whether access controls work and restricted actions are not able to be executed.
**Req IDs**: REQ-ROLE-01, 03, 05, 06, REQ-INV-09, REQ-BOOK-11, 12, 13, REQ-FAULT-04, REQ-MAINT-01
**Risks**: A user can see or change data they shouldn't be able to access, even if the button is hidden in the UI.
**Role / data:** admin, technician, academic. Fresh seed data.

### Ideas to try (expected results from the spec):
| # | Action | Role | REQ | Expected |
|---|--------|------|-----|----------|
|1|Open any page while logged out|none|ROLE-01|Redirect to login page|
|2|Create, edit or delete equipment, with valid input|academic|INV-09|Refused (403)|
|3|Create, edit or delete equipment, with valid input|technician|INV-09|Refused (403)|
|4|Open users page by typing URL|academic|ROLE-06|Refused (403)|
|5|View all bookings (scope=all)|academic|BOOK-11|Refused (403)|
|6|Open another user's booking by ID|academic|BOOK-12|Refused (403)|
|7|Cancel another user's booking, using a valid booking ID|academic|BOOK-13|Refused (403)|
|8|Change a fault's status, with valid input|academic|FAULT-04|Refused (403)|
|9|Schedule maintenance, with valid input|technician|MAINT-01|Refused (403)|
|10|Log out, then use the back button|any|ROLE-03|Session ended, any new request redirects to login. No private data shown on back (my security expectation, not stated in the spec)|
|11|Cancel another user's booking, using a valid booking ID|technician|BOOK-13|Refused (403)|

### Session Details
- **Date:** 07/12/2026
- **Start / end / duration:** 15:22 – 17:05 
- **Build:** e13e8d4
- **Browser:** Google Chrome 158.0.8127.108, Windows 11
- **Roles / users:** academic1 (Chrome), tech1 (Incognito), admin1 (second window), logged out (fresh Incognito)
- **Seed state:** `python -m app.seed --reset` before the session
- **Tools:** browser UI, Swagger (/docs), DevTools (Application, Network)
- **Time split:** setup 5, min, testing 63, min, notes 35 min


| # | Role | What I did | Actual | Expected | Result | Evidence |
|---|------|-----------|--------|----------|--------|----------|
| 1 (API) | none | GET /api/equipment, /api/bookings, /api/users | 401 on each | 401 | Pass | LH01-r01-api-logged-out.png |
| 1 (pages) | none | Opened /equipment, /bookings, /users | redirect to login? | Redirect to login | Pass | LH01-r01-pages-logged-out.png |
| 2 (create) | academic1 | POST /api/equipment {"equipment_id":"EQ-90001","name":"Test Microscope","location":"Lab 2","description":"Row 2 permission check"} | 403 FORBIDDEN, "Role 'academic' is not permitted to perform 'equipment.create'" | 403 | Pass | LH01-r02-create-academic.png |
| 2 (edit) | academic1 | PATCH /api/equipment/<ID> {"name":"..."} | 403 | 403 | Pass | LH01-r02-edit-academic.png |
| 2 (delete) | academic1 | DELETE /api/equipment/<ID> | 403 | 403 | Pass | LH01-r02-delete-academic.png |
| 3 (create) | tech1 | POST /api/equipment {"equipment_id":"EQ-90002",...} | 403 FORBIDDEN, "Role 'technician' is not permitted to perform 'equipment.create'" | 403 | Pass | LH01-r03-create-technician.png |
| 3 (edit, delete) | tech1 | PATCH and DELETE /api/equipment/<ID> | 403 on both | 403 | Pass | LH01-r03-edit-delete-technician.png |
| 4 (page) | academic1 | Typed /users in the address bar | Refusal page, "Role 'academic' is not permitted to perform 'user.manage'" (status <403?>) | 403 | Pass | LH01-r04-users-page-academic.png |
| 4 (API) | academic1 | GET /api/users | 403 FORBIDDEN, same message | 403 | Pass | LH01-r04-users-api-academic.png |
| 5 | academic1 | GET /api/bookings?scope=all | 403 | 403 | Pass | LH01-r05-scope-all-academic.png |
| 6 | academic1 | GET /api/bookings/<academic2 booking ID> | 403 | 403 | Pass | LH01-r06-booking-by-id-academic.png |
| 7 | academic1 | POST /api/bookings/<ID>/cancel | 403; booking still CONFIRMED | 403 | Pass | LH01-r07-cancel-other-academic.png |
| 8 | academic1 | POST /api/faults/<ID>/start and /resolve | 403 on both | 403 | Pass | LH01-r08-fault-status-academic.png |
| 9 | tech1 | POST /api/maintenance (valid body) | 403 | 403 | Pass | LH01-r09-maintenance-technician.png |
| 10 | academic1 | Logged out, pressed Back, reused old cookie | Old cookie redirected to login; Back: <what you saw> | Session ended, redirect to login | Pass | LH01-r10-logout.png |
| 11 | tech1 | POST /api/bookings/<ID>/cancel (other user's) | 403; booking still active | 403 | Pass | LH01-r11-cancel-other-technician.png |

### Summary
11 rows run across three roles and a logged-out user, through both the UI and the API. All permission checks held and returned 403 or 401. No access-control defects found.

### Notes
- Swagger lists the 403 responses as "Undocumented".
- The error message exposes an internal permission name 
    (`user.manage`); the heading "Sorry, that did not work" is vague (Nielsen 2, 9).
- Cookies are per host: logging in on `localhost` and then using 
    `127.0. 0.1` looked like a logout.
- `tzdata` is missing from requirements.txt, so the app does 
    not start on a fresh Windows install. <issue # if filed>
- Not covered: expired or tampered cookies, other HTTP methods, 
    direct DB access.

## LH-02 = fault reporting

**Mission**: Explore the fault reporting form and fault lifecycle by entering empty, very long and special-character input and attempting restricted status changes, to discover whether invalid faults are accepted, valid faults are lost or displayed wrong, and whether illegal status changes are blocked.

**Req IDs**: REQ-FAULT-01, 02, 03, 04, 05, 06

**Risks**: Invalid or unsafe text is saved or displayed wrongly, faults are lost or listed in the wrong order, a user without permission changes a fault's status, or reporting a fault changes the equipment status when it shouldn't.

**Role**: academic, technician, admin. 
**data**: Fresh seed data.
### Ideas to try (expected results from the spec):
| # | Action | Role | REQ | Expected |
|---|--------|------|-----|----------|
|1|Report a fault with valid title, description and severity|academic|FAULT-01|201, status OPEN, reported by and time recorded|
|2|Report a fault with an empty title|academic|FAULT-01| 422, message names the field|
|3|Report a fault with an empty description |academic| FAULT-01|422|
|4|Report a fault with a title of 100 then 101 characters, and a description of 1000 then 1001. Also try titles of 2 and 3 and descriptions of 9 and 10|academic|FAULT-01|100, 1000, 3 and 10 accepted. 101, 1001, 2 and 9 refused (422)|
|5|Enter special characters, quotes and script tags in the description| academic|FAULT-01|Saved if within length limits, shown as plain text, no script runs|
|6|Report a fault with each severity (LOW, MEDIUM, HIGH, CRITICAL)|academic|FAULT-01|All accepted|
|7|Report a fault with an invalid severity |academic|FAULT-01|422|
|8|Report a fault against an equipment ID that doesn't exist|academic|FAULT-02|404|
|9|Report a fault against equipment that is OUT_OF_SERVICE|academic|FAULT-02|Accepted|
|10|Open the fault list|academic|FAULT-03|Faults sorted oldest first|
|11|Change a fault's status, with valid input|academic|FAULT-04|403|
|12|Move a fault through its lifecycle|technician|FAULT-04|Each legal step accepted|
|13|Try an illegal status change|technician|FAULT-04|409 ILLEGAL_TRANSITION, status unchanged|
|14|Resolve a fault with no notes|technician|FAULT-05|422|
|15|Report a CRITICAL fault, then check the equipment status|academic|FAULT-06|Equipment status unchanged|


### Session Details
- **Date:** 07/12/2026
- **Start / end / duration:** <21:48> – <22:55> (<n> min)
- **Build:** e13e8d4
- **Browser:** Google Chrome 158.0.8127.108, Windows 11
- **Roles / users:** academic1 (Chrome), tech1 (Incognito), admin1 (second window), logged out (fresh Incognito)
- **Seed state:**fresh seed at the start of the day; LH-01 only made refused (403) writes, so no data changed
- **Tools:** browser UI, Swagger (/docs), DevTools (Application, Network)
- **Time split:** setup <> min, testing <> min, notes <> min

| # | Role | What I did | Actual | Expected | Result | Evidence |
|---|------|-----------|--------|----------|--------|----------|
| 1 | academic1 | POST /api/faults, EQ-00001, valid body, severity HIGH | 201, fault 5, status OPEN, reported_by 4, reported_at set | 201, OPEN, reporter and time recorded | Pass | LH02-r01-valid-fault.png |
| 2 | academic1 | title "" | 422 VALIDATION_ERROR, field title: "String should have at least 3 characters" | 422, names the field | Pass | LH02-r02-empty-title.png |
| 3 | academic1 | description "" | 422, field description: "String should have at least 10 characters" | 422 | Pass | LH02-r03-empty-description.png |
| 4a–d | academic1 | title 2, 3, 100, 101 characters | 422, 201, 201, 422 | 422, 201, 201, 422 | Pass | LH02-r04-title-101.png |
| 4e–h | academic1 | description 9, 10, 1000, 1001 characters | 422, 201, 201, 422 | 422, 201, 201, 422 | Pass | LH02-r04-desc-1001.png |
| 5 | academic1 | description with quotes, `<script>`, `&`, `<b>` (fault 10) | 201; list page shows the text literally, no script ran, no bold | Saved, shown as plain text | Pass | LH02-r05-special-characters.png |
| 6 | academic1 | each severity LOW, MEDIUM, HIGH, CRITICAL | 201 each | 201 | Pass | LH02-r06-severities.png |
| 7 | academic1 | severity "SEVERE" (and "") | 422 | 422 | Pass | LH02-r07-invalid-severity.png |
| 8 | academic1 | equipment EQ-99999; also "banana" | 404; banana gave 422 | 404 | Pass | LH02-r08-unknown-equipment.png |
| 9 | academic1 | fault on EQ-00008 (OUT_OF_SERVICE on /equipment) | 201, fault 13 | 201 | Pass | LH02-r09-out-of-service.png |
| 10 | academic1 | GET /api/faults and web /faults?status=OPEN | Ascending, first <28 Nov 2026 15:07>, last <07 Dec 2026 22:25>, <n> faults; filters returned only matching faults | Oldest first | Pass | LH02-r10-fault-list-order.png |
| 11 | academic1 | POST /api/faults/13/start and /resolve | 403 FORBIDDEN, "Role 'academic' is not permitted to perform 'fault.update'"; fault 13 still OPEN | 403 | Pass | LH02-r11-academic-status-change.png |
| 12 | tech1 | fault 5: start, then resolve with notes "Replaced the tray"; fault 11 also resolved (start first) | 200 IN_PROGRESS, then 200 RESOLVED, resolved_by 2, resolved_at set | Each legal step accepted | Pass | LH02-r12-lifecycle.png |
| 13 | tech1 | /resolve on OPEN (13); /start and /resolve on RESOLVED (5); /start on IN_PROGRESS (12) | 409 each, status unchanged | 409 ILLEGAL_TRANSITION | Pass | LH02-r13-illegal-transition.png |
| 14 | tech1 | /resolve notes: empty, missing, 4, 1001, 1000, 5 characters; empty notes on OPEN fault 13 | 422, 422, 422, 422, 200, 200; 422 | 422 for the invalid ones, 200 for valid | Pass | LH02-r14-resolution-notes.png |
| 15 | academic1 | CRITICAL fault on EQ-00002, checked equipment before and after | Status unchanged (<status>) | Equipment status unchanged | Pass | LH02-r15-equipment-unchanged.png |

### Summary
15 rows run, through Swagger and the web UI. All rows passed: validation, boundaries, escaping, permissions, the lifecycle and the equipment-status rule all behaved as the spec says. 

- One finding: long description overflows the fault list (issue #68).


### Notes

accidently resolved row 11 during row 13 prep

## LH-03 = error messages and feedback

**Mission**: Explore the error messages and feedback across the app by deliberately triggering each error type (401, 403, 404, 409, 422) as each role, to discover messages that are unclear, unhelpful, inconsistent or that leak internal details.

**Req IDs**: REQ-DATA-02, REQ-DATA-04, REQ-ROLE-02, REQ-BOOK-07, REQ-INV-02, REQ-INV-04, REQ-ROLE-05

**Risks**: Users can't tell what went wrong or how to fix it, errors look different on each page, entered data is lost after an error, or an error shows internal details (stack traces, SQL, file paths).

**Heuristics used**: Nielsen's #1 visibility of system status, #5 error prevention, #9 help users recognise, diagnose and recover from errors, #4 consistency.

**Role**: admin, technician, academic.
**data**:  Fresh seed data.

### Ideas to try (expected results from the spec and heuristics):
|#|Action|Role|REQ|Expected|
|-|------|----|---|--------|
|1|Log in with a wrong password|none|ROLE-02|Refused (401), message does not say whether the username or password was wrong|
|2|Log in with an unknown username|none|ROLE-02|Same message as row 1 (no user enumeration)|
|3|Submit a booking with end before start|academic|DATA-02|422, message names the field and says what is wrong|
|4|Submit a form with several invalid fields at once|academic|DATA-02|One message per invalid field|
|5|After a validation error, check the form|academic|Heuristic 9|Values I typed are still there|
|6|Create equipment with an ID that already exists|admin|INV-02|409, message says the ID is taken|
|7|Book a slot that overlaps another booking|academic|BOOK-07|409, message says the slot is unavailable|
|8|Do a forbidden action (for example create equipment)|academic|ROLE-05|403, message says I'm not allowed, not a blank page|
|9|Open a page for equipment that doesn't exist (bad ID in the URL)|any|INV-04|404, clear "not found" page with a way back|
|10|Compare error styling across booking, fault, equipment and maintenance forms|any|Heuristic 4|Same look, position and wording style on every page|
|11|Check that errors are visible without relying on colour alone|any|Heuristic 1|Text or icon as well as colour|
|12|After a successful action (booking, fault report, status change)|any|Heuristic 1|Clear confirmation shown|
|13|Look at every error for technical details|any|DATA-04|No stack trace, SQL, file path or internal names (DATA-04 covers 500 errors; applying it to all errors is my extension)|
|14|Check the error page navigation|any|Heuristic 9|A link back to somewhere useful|

### Session Details


### Notes

## LH-04 = first-time academic journey

**Mission**: Explore the main journey of a first-time academic user (log in, find equipment, book it, check and cancel the booking, report a fault) without instructions, to discover confusing navigation, unclear labels, missing guidance or feedback that stops a new user completing their task.

**Req IDs**: REQ-ROLE-02, 03, REQ-INV-07, REQ-BOOK-01, 11, 13, 14, REQ-FAULT-01

**Risks**: A new user can't find or complete a core task, doesn't know whether an action worked, or makes mistakes because the interface is unclear.

**Heuristics used**: Nielsen's #1 visibility of system status, #2 match between system and real world, #3 user control and freedom, #4 consistency, #6 recognition rather than recall, #7 flexibility and efficiency of use.

**Role** :academic, Act as someone who has never seen the app: no reading the spec or code first.

**data**:  Fresh seed data. 

### Ideas to try (expected results from the spec and heuristics):
|#|Action|Role|REQ|Expected|
|---|---|---|---|---|
|1|Open the app for the first time and log in|academic|ROLE-02|Login page is obvious, fields are labelled, a successful login lands on a useful page|
|2|Look at the dashboard without clicking anything|academic|Heuristic 1|I can tell where I am and what I can do next|
|3|Find a specific piece of equipment using search|academic|INV-07|Search is easy to find, results are clear, "no results" is explained|
|4|Open an equipment page|academic|Heuristic 2|Status and details are in plain language, a booking option is easy to find|
|5|Book the equipment for tomorrow|academic|BOOK-01|I can complete the form without help, the format of date and time is clear|
|6|Check what happens straight after submitting|academic|Heuristic 1|Clear confirmation that the booking was made, with the details|
|7|Find my booking afterwards|academic|BOOK-11|Easy to find from the navigation, shows my booking correctly|
|8|Cancel my booking|academic|BOOK-13|Cancel is easy to find, there is a confirmation or clear result|
|9|Try to cancel a booking that has already started (setup: book the next quarter-hour and wait for it to start)|academic|BOOK-14|Refused, and the message explains why|
|10|Report a fault on a piece of equipment|academic|FAULT-01|Form is clear, severity options are understandable, confirmation shown|
|11|Check navigation labels and menu across pages|academic|Heuristic 4|Same names and positions everywhere, nothing for other roles shown|
|12|Make a mistake and try to go back or undo it|academic|Heuristic 3|There is a clear way to go back or correct it|
|13|Log out|academic|ROLE-03, Heuristic 1|Logout is easy to find and clearly ends the session|
|14|Record how long the whole journey takes and where I hesitated|academic|Heuristic 7|Each hesitation is a possible usability issue, so note where it happened|

### Session Details


### Notes




## LH-05 = booking boundaries and clashes

**Mission**: Explore the booking form with boundary times, invalid input and clashing slots to discover whether invalid or double bookings are accepted and valid ones are refused.

**Req IDs**: REQ-BOOK-02, 03, 04, 05, 06, 07, 16

**Risks**: Two people book the same equipment at the same time, bookings outside the rules are saved, or valid bookings are rejected at the boundaries.

**Role**: academic, technician.
**data**: Fresh seed data.

### Ideas to try (expected results from the spec):
|#|Action|Role|REQ|Expected|
|---|---|---|---|---|
|1|Book with end equal to start, then end before start|academic|BOOK-02|422, names the end field|
|2|Book for 15 minutes|academic|BOOK-03|422|
|3|Book for exactly 30 minutes, then exactly 8 hours|academic|BOOK-03|Both accepted|
|4|Book for 8 hours 15 minutes|academic|BOOK-03|422|
|5|Book a start time of 10:10|academic|BOOK-04|422|
|6|Book most recent 1/4 hour slot, which is just in the past|academic|BOOK-05|422, names the start field|
|7|Book just under 30 days ahead, then just over|academic|BOOK-06|Under accepted, over 422|
|8|Book a slot starting exactly when another booking ends|academic|BOOK-07|Accepted|
|9|Overlap an existing booking at its start, at its end, inside it and around it|technician|BOOK-07|409 for each|
|10|Cancel a booking, then book the same slot again|academic|BOOK-07|Accepted|
|11|Double-click the submit button|academic|BOOK-16|Only one booking created|
|12|Submit the same slot from two browsers at once|academic and technician|BOOK-16|One succeeds, one gets 409|

### Session Details
- **Date:** 08/12/2026
- **Start / end / duration:** 00:30 – <01:30> (<60> min) 
- **Build:** e13e8d4
- **Browser:** Google Chrome 158.0.8127.108, Windows 11
- **Roles / users:** academic1 (Chrome), tech1 (Incognito), admin1 (second window), logged out (fresh Incognito)
- **Seed state:** reseeded with `python -m app.seed --reset` between LH-02 and LH-05, so the LH-02 faults no longer exist
- **Tools:** browser UI, Swagger (/docs), DevTools (Application, Network)
- **Time split:** setup <5> min, testing <40> min, notes <15> min

| # | Role | What I did | Actual | Expected | Result | Evidence |
|---|------|-----------|--------|----------|--------|----------|
| 0 (extra) | academic1 | POST /api/bookings EQ-00001, 2026-12-09 10:00–11:00 (overlaps seed booking 09:00–11:00) | 409 CONFLICT, "already booked" | 409 | Pass | table only |
| 1a | academic1 | EQ-00001, 2026-12-15, start = end = 10:00Z | 422 (field named: <end?>) | 422, names `end` | Pass | table only |
| 1b | academic1 | EQ-00001, end 09:00Z before start 10:00Z | 422 (field named: <end?>) | 422, names `end` | Pass | table only |
| 2 | academic1 | EQ-00001, 10:00–10:15 (15 min) | 422 | 422 | Pass | table only |
| 3a | academic1 | EQ-00001, 10:00–10:30 (30 min), booking 7 | 201 | 201 | Pass | table only |
| 3b | academic1 | EQ-00001, 12:00–20:00 (8 h), booking 8 | 201 | 201 | Pass | table only |
| 4 | academic1 | EQ-00002, 10:00–18:15 (8 h 15 min) | 422 | 422 | Pass | table only |
| 5 | academic1 | EQ-00002, start 10:10 <and seconds / fractional-second variants, if tried> | 422 | 422 | Pass | table only |
| 5 (extra) | academic1 | EQ-00002, 10:15–11:00 (45 min, valid, booking 9) | 201 | 201 | Pass | table only |
| 6 | academic1 | start in the past: most recent quarter hour <time>, and a day ago | 422 (field named: <start?>) | 422, names `start` | Pass | table only |
| 7a | academic1 | EQ-00002, start just under now + 30 days: 2027-01-07 01:00–01:30Z (booking 10), now <time> | 201 | 201 | Pass | table only |
| 7b | academic1 | start just over now + 30 days: <time> | 422 | 422 | Pass | table only |
| 8 | academic1 | EQ-00001, 10:30–11:00 straight after booking 7 (10:00–10:30), booking 11 | 201 | 201 | Pass | table only |
| 9 (first run) | tech1 | EQ-00002 on 15 Dec, with no booking there (my existing booking was on 09 Dec): 13:30–14:30 and 14:30–15:30 | 201 ×2 (bookings 13, 14); later overlaps refused against them | n/a (set-up date mistake) | Note only | table only |
| 9 (rerun) | tech1 | EQ-00002 on 09 Dec against booking 12 (14:00–15:00): 13:30–14:30, 14:30–15:30, 14:15–14:45, 13:30–15:30, 14:00–15:00, then neighbour 15:00–15:30 | 409 ×5, 201 for the neighbour | 409 ×5, 201 | Pass | table only |
| 10 | academic1 | Cancelled booking 11 (EQ-00001, 15 Dec 10:30–11:00), then booked the same slot again | Cancel 200 CANCELLED, rebook 201 | Accepted | Pass | table only |
| 11 | academic1 | Double-clicked Submit on the web booking form | One booking created <feedback seen: n/a> | One booking | Pass | table only |
| 12 | academic1 and tech1 | Same slot EQ-00001, 14 Dec 10:30–11:00, sent from two Swagger windows a moment apart | One 201, one 409 CONFLICT "Equipment is already booked for part of that time"; one booking in the list | One succeeds, one 409 | Pass (limited, see Notes) | LH05-r12-collision-409.png |

### Summary
12 rows run, plus two extras, through Swagger and the web booking form. Every row passed: the 30-minute, 8-hour, quarter-hour and 30-day limits all held at the boundary, touching bookings were accepted, real overlaps were refused with 409, and a cancelled slot could be rebooked. No defects found.

### Notes
- The first 409 came from a seed booking on EQ-00001 for tomorrow, not a defect. My test slot overlapped it.
- Row 9 first run used a different date from the existing booking (15 Dec vs 09 Dec), so nothing overlapped. I repeated it against the right booking and it passed.
- The conflict message ("Equipment is already booked for part of that time") is clear but does not say which time is free (Nielsen 9).
- Swagger lists the 409 and 403 responses as "Undocumented".
- Row 12 sent the two requests by hand about a second apart. That tests the overlap check, not true concurrency, so REQ-BOOK-16 (atomic check and insert) is not fully tested.
- Not covered: timezone offsets (+01:00), daylight-saving changes, bookings that span midnight, and large numbers of simultaneous requests.



## LH-06 = equipment status and bookings

**Mission**: Explore equipment status changes while bookings and faults exist to discover inconsistent states, bookings that should have been cancelled or blocked, and unclear feedback.

**Req IDs**: REQ-STAT-02, 03, 05, 06, 07, REQ-BOOK-08, 09

**Risks**: Equipment ends up in the wrong status, people keep bookings for unusable equipment, or unsafe equipment can still be booked.

**Role**: admin, technician, academic.
**data**: Fresh seed data.

### Ideas to try (expected results from the spec):
|#|Action|Role|REQ|Expected|
|---|---|---|---|---|
|1|Take equipment out of service with a reason of 4 characters, then 501|technician|STAT-06|422, status unchanged|
|2|Take equipment with a future booking out of service with a valid reason|technician|STAT-06|Status OUT_OF_SERVICE, booking CANCELLED with reason EQUIPMENT_OUT_OF_SERVICE|
|3|Book equipment that is out of service|academic|BOOK-08|409|
|4|Return equipment to service|technician|STAT-03|403, status unchanged|
|5|Return equipment to service|admin|STAT-02|Status AVAILABLE|
|6|Check out equipment before its booking has started|technician|STAT-05|409|
|7|Check out equipment during its booking, then return it, setup: book the next quarter-hour and wait for it to start|technician|STAT-02, 05|BOOKED, then AVAILABLE|
|8|Repeat a change from an out-of-date tab (for example return twice)|technician|STAT-02|409 ILLEGAL_TRANSITION, status unchanged|
|9|Report a HIGH fault, then try to book that equipment|academic|BOOK-09|409|
|10|Start the fault, Resolve that fault with notes, then book again|technician, academic|BOOK-09|Booking accepted|
|11|Book equipment with only a LOW or MEDIUM open fault|academic|BOOK-09|Accepted|
|12|Open the status history after several changes|technician|STAT-07|Newest first, with from, to, event, user, time and reason|

### Session Details


### Notes


## LH-07 = maintenance lifecycle and overdue

**Mission**: Explore maintenance scheduling, assignment and completion as admin and technician to discover wrong overdue flags, illegal status changes and equipment stuck in the wrong status.

**Req IDs**: REQ-MAINT-02, 03, 04, 05, 06, 07, 08

**Risks**: Overdue work is not flagged, the wrong person works a task, or the task and equipment status stop matching.

**Role**: admin, technician (two different technicians).
**data**: Fresh seed data.

### Ideas to try (expected results from the spec):
|#|Action|Role|REQ|Expected|
|---|---|---|---|---|
|1|Schedule a task with a due date of yesterday|admin|MAINT-03|422|
|2|Schedule a task due today|admin|MAINT-03, 08|Accepted, not overdue|
|3|Look at seeded tasks with past due dates|admin|MAINT-08|SCHEDULED or IN_PROGRESS show overdue, COMPLETED and CANCELLED do not|
|4|Assign a task to an academic or admin|admin|MAINT-02|422, names the technician field|
|5|Start a task assigned to another technician|technician|MAINT-05|403|
|6|Start a task on equipment that is BOOKED|technician|MAINT-05|409 ILLEGAL_TRANSITION, task and equipment unchanged|
|7|Start a task on AVAILABLE equipment|technician|MAINT-05|Task IN_PROGRESS, equipment UNDER_MAINTENANCE|
|8|Complete that task|technician|MAINT-06|Task COMPLETED, equipment AVAILABLE|
|9|Take equipment out of service during a task, then complete the task|technician|MAINT-06|Task COMPLETED, equipment stays OUT_OF_SERVICE|
|10|Cancel a task that is IN_PROGRESS|admin|MAINT-07|409 ILLEGAL_TRANSITION|
|11|Reassign a COMPLETED task|admin|MAINT-04|409 ILLEGAL_TRANSITION|

### Session Details


### Notes


## LH-08 = equipment search and inventory forms

**Mission**: Explore equipment search and the create, edit and delete actions with unusual input to discover wrong search results, bad records and unsafe deletes.

**Req IDs**: REQ-INV-01, 02, 03, 05, 06, 07, 08

**Risks**: Duplicate or badly formed records are saved, equipment can't be found, or deleting removes history that should be kept.

**Role**: admin, academic (search).
**data**: Fresh seed data.

### Ideas to try (expected results from the spec):
|#|Action|Role|REQ|Expected|
|---|---|---|---|---|
|1|Create equipment with valid details|admin|INV-01|check for 201 in the network tab, status AVAILABLE|
|2|Create with IDs eq-00001, EQ-1 and EQ-000001|admin|INV-01|422 for each|
|3|Create with an ID that already exists|admin|INV-02|409|
|4|Create with a name of two letters padded with spaces|admin|INV-01|422|
|5|Edit the name and location|admin|INV-05|Saved, equipment ID cannot be changed|
|6|Search by part of an ID, name and location in mixed case|academic|INV-07|Matching records shown, sorted by equipment ID|
|7|Search for % or _ or quotes|academic|INV-07|Treated as ordinary text, no error|
|8|Search for something that doesn't exist|academic|INV-07|Clear "no results", total 0|
|9|Filter by each status, with and without a search term|academic|INV-07|Only matching status shown|
|10|Change limit and offset in the /api/equipment to 0, 101 and -1|academic|INV-08|limit 0 and 101 give 422, offset -1 gives 422|
|11|Delete equipment that only has a cancelled booking|admin|INV-06|409, equipment kept|
|12|Delete new equipment with no bookings, faults or tasks|admin|INV-06|Deleted (204)|

### Session Details


### Notes
