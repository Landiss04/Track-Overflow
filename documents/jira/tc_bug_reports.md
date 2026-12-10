# Train Controller bug reports

27 reports for Jira CSV import (`tc_bug_reports.csv`). Format of the team's 12-09 batch (SCRUM-176 to 227): Task, `BUG:Train-Ctrl_HW`, labels bug/form/form-4. Dates are the recorded ones.

## Jonathan Tsang (17)

| Summary | Status | Priority | Reported | Resolved |
|---|---|---|---|---|
| Bench Send re-latched a released emergency brake | Done | Medium | 2026-10-07 | 2026-10-07 |
| An input set with one bad value was half applied | Done | Medium | 2026-10-07 | 2026-10-07 |
| A second press of a door or light tile did nothing | Done | Low | 2026-10-07 | 2026-10-07 |
| Train pickers rebuilt every UI tick | Done | Low | 2026-10-07 | 2026-10-07 |
| Signal lamps did not always fit | Done | Low | 2026-10-07 | 2026-10-07 |
| Operator bar shifted when the gains were set | Done | Low | 2026-10-16 | 2026-10-16 |
| The controller's own e-brake, echoed back, re-latched after a release | Done | High | 2026-10-20 | 2026-10-21 |
| Light tiles locked after a bench light edit | Done | Low | 2026-10-21 | 2026-10-21 |
| Seven texts cut off | Done | Low | 2026-10-21 | 2026-10-21 |
| Gains hand-over signed a driver in unasked | Done | Medium | 2026-10-24 | 2026-10-24 |
| Under the harness every service brake read as a brake failure | Done | High | 2026-10-24 | 2026-10-24 |
| Integrated, a brake failure never resolved | Done | High | 2026-10-24 | 2026-10-24 |
| Header pills push Set time off the bench | To Do | Low | 2026-10-24 | — |
| Manual target stuck at a commanded-speed dip | Done | Medium | 2026-11-11 | 2026-11-11 |
| A grade step inside the engine test passed a dead engine | Done | High | 2026-11-11 | 2026-11-11 |
| Set gains on the HW train wrote the gains twice | Done | Medium | 2026-11-12 | 2026-11-12 |
| Bench raised on the second spawn onto a console | Done | Medium | 2026-12-09 | 2026-12-09 |

## Ivan Zheng (10)

| Summary | Status | Priority | Reported | Resolved |
|---|---|---|---|---|
| Test window layout broken | Done | Low | 2026-10-04 | 2026-10-04 |
| The driver's engine try could resolve a dead engine on a down-grade | Done | High | 2026-11-01 | 2026-11-01 |
| Released with a brake failure latched, nothing stopped the train | Done | Highest | 2026-11-01 | 2026-11-01 |
| Brake failure not detected under an engine failure's stop | Done | High | 2026-11-01 | 2026-11-01 |
| A repaired engine was not found until the e-brake was cycled | Done | Medium | 2026-11-01 | 2026-11-01 |
| An engine that failed at a stand was never found | Done | High | 2026-11-01 | 2026-11-01 |
| Closing the bench printed null-controller errors | Done | Low | 2026-11-01 | 2026-11-01 |
| Brake and power chattered every tick at a target of 0 | Done | Medium | 2026-11-01 | 2026-11-01 |
| Pi link lost data in 20 KiB replies on Windows | Done | High | 2026-11-04 | 2026-11-04 |
| Pi cold boot echoed the first HELLO back | Done | Medium | 2026-11-04 | 2026-11-04 |

## Left out: already in Jira

SCRUM-87 (e-brake pulled at random/on failures, 8cc9d19), 88, 93, 147, 148, 177 (F2), 185 (F23), 187 (F37), 188 (F25), 200 (valid stop as pickup failure), 203 (engine failure on a grade). Not module bugs per BUGS.md: check.py faults, the numbers drawer.
