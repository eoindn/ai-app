# Q2 traceability: requirement → tests

Generated from the test docstrings by `pytest --collect-only` (do not edit by hand).
114 tests; 36 requirement / SPEC references.

| Requirement | Tests |
|---|---|
| REQ-BOOK-01 | IT-BK-01, IT-BK-02, IT-BK-03, IT-BK-04, IT-BK-05, IT-BK-06, IT-BK-07, IT-BV-23, IT-BV-24 |
| REQ-BOOK-02 | IT-BV-01, IT-BV-02 |
| REQ-BOOK-03 | IT-BV-03, IT-BV-04, IT-BV-05, IT-BV-06 |
| REQ-BOOK-04 | IT-BV-07, IT-BV-08, IT-BV-09, IT-BV-10 |
| REQ-BOOK-05 | IT-BV-11, IT-BV-12 |
| REQ-BOOK-06 | IT-BV-13, IT-BV-14 |
| REQ-BOOK-07 | IT-BK-01, IT-BK-02, IT-BK-03, IT-BK-04, IT-BK-05, IT-BK-06, IT-BK-07, IT-BK-08, IT-BK-09, IT-BK-10, IT-BK-11, IT-RP-01, IT-RP-02, IT-RP-03, IT-RP-04, IT-RP-05, IT-RP-06 |
| REQ-BOOK-08 | IT-BR-01, IT-BR-02, IT-BR-03, IT-BR-04, IT-WF-08 |
| REQ-BOOK-09 | IT-BR-05, IT-BR-06, IT-BR-07, IT-BR-08, IT-BR-09, IT-BR-10, IT-BR-11, IT-BR-12, IT-BR-13, IT-BR-14, IT-BR-15, IT-BR-16, IT-BR-17 |
| REQ-BOOK-10 | IT-BV-26 |
| REQ-BOOK-11 | IT-AC-09, IT-AC-10, IT-AC-11, IT-AC-12 |
| REQ-BOOK-12 | IT-AC-14, IT-AC-15, IT-AC-16, IT-AC-17, IT-AC-18 |
| REQ-BOOK-13 | IT-AC-19, IT-AC-20, IT-AC-21, IT-AC-22, IT-AC-23, IT-AC-28, IT-BR-22 |
| REQ-BOOK-14 | IT-BR-19, IT-BR-20, IT-BR-21, IT-BR-23 |
| REQ-BOOK-15 | IT-AC-24, IT-AC-25, IT-AC-26, IT-AC-27 |
| REQ-BOOK-16 | IT-CC-01, IT-CC-02, IT-CC-03 |
| REQ-DATA-01 | IT-WF-14 |
| REQ-DATA-02 | IT-BV-22 |
| REQ-DATA-03 | IT-BV-23, IT-BV-24, IT-BV-25 |
| REQ-DATA-04 | IT-WF-07 |
| REQ-DATA-05 | IT-WF-07 |
| REQ-FAULT-06 | IT-BR-18 |
| REQ-MAINT-05 | IT-WF-09, IT-WF-10, IT-WF-12 |
| REQ-MAINT-06 | IT-WF-09, IT-WF-11 |
| REQ-REP-01 | IT-WF-13 |
| REQ-ROLE-01 | IT-AC-01, IT-AC-02, IT-AC-03, IT-AC-04, IT-AC-05 |
| REQ-ROLE-03 | IT-AC-06, IT-AC-07, IT-AC-08 |
| REQ-ROLE-05 | IT-AC-19, IT-AC-20, IT-AC-21, IT-AC-22 |
| REQ-STAT-05 | IT-WF-01, IT-WF-02, IT-WF-03, IT-WF-04, IT-WF-05, IT-WF-15, IT-WF-16 |
| REQ-STAT-06 | IT-WF-06 |
| REQ-STAT-07 | IT-WF-01 |
| SPEC §1.2 | IT-BV-20, IT-BV-21 |
| SPEC §1.3 | IT-AC-28, IT-BV-27 |
| SPEC §3.1 | IT-WF-08, IT-WF-11 |
| SPEC §6.3 | IT-BV-15, IT-BV-16, IT-BV-17, IT-BV-18, IT-BV-19 |
| SPEC §6.7 | IT-AC-13 |

Tests with no requirement in their docstring: none

## Test → requirements

| Test | File | Requirements |
|---|---|---|
| IT-AC-01 | test_booking_access.py | REQ-ROLE-01 |
| IT-AC-02 | test_booking_access.py | REQ-ROLE-01 |
| IT-AC-03 | test_booking_access.py | REQ-ROLE-01 |
| IT-AC-04 | test_booking_access.py | REQ-ROLE-01 |
| IT-AC-05 | test_booking_access.py | REQ-ROLE-01 |
| IT-AC-06 | test_booking_access.py | REQ-ROLE-03 |
| IT-AC-07 | test_booking_access.py | REQ-ROLE-03 |
| IT-AC-08 | test_booking_access.py | REQ-ROLE-03 |
| IT-AC-09 | test_booking_access.py | REQ-BOOK-11 |
| IT-AC-10 | test_booking_access.py | REQ-BOOK-11 |
| IT-AC-11 | test_booking_access.py | REQ-BOOK-11 |
| IT-AC-12 | test_booking_access.py | REQ-BOOK-11 |
| IT-AC-13 | test_booking_access.py | SPEC §6.7 |
| IT-AC-14 | test_booking_access.py | REQ-BOOK-12 |
| IT-AC-15 | test_booking_access.py | REQ-BOOK-12 |
| IT-AC-16 | test_booking_access.py | REQ-BOOK-12 |
| IT-AC-17 | test_booking_access.py | REQ-BOOK-12 |
| IT-AC-18 | test_booking_access.py | REQ-BOOK-12 |
| IT-AC-19 | test_booking_access.py | REQ-BOOK-13, REQ-ROLE-05 |
| IT-AC-20 | test_booking_access.py | REQ-BOOK-13, REQ-ROLE-05 |
| IT-AC-21 | test_booking_access.py | REQ-BOOK-13, REQ-ROLE-05 |
| IT-AC-22 | test_booking_access.py | REQ-BOOK-13, REQ-ROLE-05 |
| IT-AC-28 | test_booking_access.py | REQ-BOOK-13, SPEC §1.3 |
| IT-AC-23 | test_booking_access.py | REQ-BOOK-13 |
| IT-AC-24 | test_booking_access.py | REQ-BOOK-15 |
| IT-AC-25 | test_booking_access.py | REQ-BOOK-15 |
| IT-AC-26 | test_booking_access.py | REQ-BOOK-15 |
| IT-AC-27 | test_booking_access.py | REQ-BOOK-15 |
| IT-CC-01 | test_booking_concurrency.py | REQ-BOOK-16 |
| IT-CC-02 | test_booking_concurrency.py | REQ-BOOK-16 |
| IT-CC-03 | test_booking_concurrency.py | REQ-BOOK-16 |
| IT-BK-01 | test_booking_conflicts.py | REQ-BOOK-01, REQ-BOOK-07 |
| IT-BK-02 | test_booking_conflicts.py | REQ-BOOK-01, REQ-BOOK-07 |
| IT-BK-03 | test_booking_conflicts.py | REQ-BOOK-01, REQ-BOOK-07 |
| IT-BK-04 | test_booking_conflicts.py | REQ-BOOK-01, REQ-BOOK-07 |
| IT-BK-05 | test_booking_conflicts.py | REQ-BOOK-01, REQ-BOOK-07 |
| IT-BK-06 | test_booking_conflicts.py | REQ-BOOK-01, REQ-BOOK-07 |
| IT-BK-07 | test_booking_conflicts.py | REQ-BOOK-01, REQ-BOOK-07 |
| IT-BK-08 | test_booking_conflicts.py | REQ-BOOK-07 |
| IT-BK-09 | test_booking_conflicts.py | REQ-BOOK-07 |
| IT-BK-10 | test_booking_conflicts.py | REQ-BOOK-07 |
| IT-BK-11 | test_booking_conflicts.py | REQ-BOOK-07 |
| IT-RP-01 | test_booking_repository.py | REQ-BOOK-07 |
| IT-RP-02 | test_booking_repository.py | REQ-BOOK-07 |
| IT-RP-03 | test_booking_repository.py | REQ-BOOK-07 |
| IT-RP-04 | test_booking_repository.py | REQ-BOOK-07 |
| IT-RP-05 | test_booking_repository.py | REQ-BOOK-07 |
| IT-RP-06 | test_booking_repository.py | REQ-BOOK-07 |
| IT-BR-01 | test_booking_rules.py | REQ-BOOK-08 |
| IT-BR-02 | test_booking_rules.py | REQ-BOOK-08 |
| IT-BR-03 | test_booking_rules.py | REQ-BOOK-08 |
| IT-BR-04 | test_booking_rules.py | REQ-BOOK-08 |
| IT-BR-05 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-06 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-07 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-08 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-09 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-10 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-11 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-12 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-13 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-14 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-15 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-16 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-17 | test_booking_rules.py | REQ-BOOK-09 |
| IT-BR-18 | test_booking_rules.py | REQ-FAULT-06 |
| IT-BR-19 | test_booking_rules.py | REQ-BOOK-14 |
| IT-BR-20 | test_booking_rules.py | REQ-BOOK-14 |
| IT-BR-21 | test_booking_rules.py | REQ-BOOK-14 |
| IT-BR-22 | test_booking_rules.py | REQ-BOOK-13 |
| IT-BR-23 | test_booking_rules.py | REQ-BOOK-14 |
| IT-BV-01 | test_booking_validation.py | REQ-BOOK-02 |
| IT-BV-02 | test_booking_validation.py | REQ-BOOK-02 |
| IT-BV-03 | test_booking_validation.py | REQ-BOOK-03 |
| IT-BV-04 | test_booking_validation.py | REQ-BOOK-03 |
| IT-BV-05 | test_booking_validation.py | REQ-BOOK-03 |
| IT-BV-06 | test_booking_validation.py | REQ-BOOK-03 |
| IT-BV-07 | test_booking_validation.py | REQ-BOOK-04 |
| IT-BV-08 | test_booking_validation.py | REQ-BOOK-04 |
| IT-BV-09 | test_booking_validation.py | REQ-BOOK-04 |
| IT-BV-10 | test_booking_validation.py | REQ-BOOK-04 |
| IT-BV-11 | test_booking_validation.py | REQ-BOOK-05 |
| IT-BV-12 | test_booking_validation.py | REQ-BOOK-05 |
| IT-BV-13 | test_booking_validation.py | REQ-BOOK-06 |
| IT-BV-14 | test_booking_validation.py | REQ-BOOK-06 |
| IT-BV-15 | test_booking_validation.py | SPEC §6.3 |
| IT-BV-16 | test_booking_validation.py | SPEC §6.3 |
| IT-BV-17 | test_booking_validation.py | SPEC §6.3 |
| IT-BV-18 | test_booking_validation.py | SPEC §6.3 |
| IT-BV-19 | test_booking_validation.py | SPEC §6.3 |
| IT-BV-20 | test_booking_validation.py | SPEC §1.2 |
| IT-BV-21 | test_booking_validation.py | SPEC §1.2 |
| IT-BV-22 | test_booking_validation.py | REQ-DATA-02 |
| IT-BV-23 | test_booking_validation.py | REQ-BOOK-01, REQ-DATA-03 |
| IT-BV-24 | test_booking_validation.py | REQ-BOOK-01, REQ-DATA-03 |
| IT-BV-25 | test_booking_validation.py | REQ-DATA-03 |
| IT-BV-26 | test_booking_validation.py | REQ-BOOK-10 |
| IT-BV-27 | test_booking_validation.py | SPEC §1.3 |
| IT-WF-01 | test_equipment_workflows.py | REQ-STAT-05, REQ-STAT-07 |
| IT-WF-02 | test_equipment_workflows.py | REQ-STAT-05 |
| IT-WF-03 | test_equipment_workflows.py | REQ-STAT-05 |
| IT-WF-04 | test_equipment_workflows.py | REQ-STAT-05 |
| IT-WF-05 | test_equipment_workflows.py | REQ-STAT-05 |
| IT-WF-15 | test_equipment_workflows.py | REQ-STAT-05 |
| IT-WF-16 | test_equipment_workflows.py | REQ-STAT-05 |
| IT-WF-06 | test_equipment_workflows.py | REQ-STAT-06 |
| IT-WF-07 | test_equipment_workflows.py | REQ-DATA-04, REQ-DATA-05 |
| IT-WF-08 | test_equipment_workflows.py | REQ-BOOK-08, SPEC §3.1 |
| IT-WF-09 | test_equipment_workflows.py | REQ-MAINT-05, REQ-MAINT-06 |
| IT-WF-10 | test_equipment_workflows.py | REQ-MAINT-05 |
| IT-WF-11 | test_equipment_workflows.py | REQ-MAINT-06, SPEC §3.1 |
| IT-WF-12 | test_equipment_workflows.py | REQ-MAINT-05 |
| IT-WF-13 | test_equipment_workflows.py | REQ-REP-01 |
| IT-WF-14 | test_equipment_workflows.py | REQ-DATA-01 |
