"""Turn a Train Controller test plan (Markdown) into results JSON.

Usage: python train_controller_results.py sw|hw <repo root> <out.json>

Cases, results, evidence, tester and date come from the plan's
tables, which were filled from the 2026-12-10 runs. What the plan says
in its own words (environment, how run, defects, risks) is set below.
"""
import json
import os
import re
import sys
from pathlib import Path

which, repo, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
plan_path = repo / f"documents/test_plan_train_controller_{which}.md"
plan = plan_path.read_text(encoding="utf-8").splitlines()
req_md = (repo / "Train-Ctrl_HW/REQUIREMENTS.md").read_text(encoding="utf-8")

REQ = re.compile(r"^(\d+\.\d+|FUNC-\d+(?:\.\d)?|M\d+|ST-\d+|NFR-[\d/]+|"
                 r"INTF-[\d.]+|D\d{3}|DSN-\d+)$")


def plain(text: str) -> str:
    """Strip Markdown formatting from table cell text."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("**", "").replace("`", "").strip()


def cells(row: str) -> list[str]:
    """Split a Markdown table row into its cells."""
    parts, cur, code = [], "", False
    for ch in row.strip().strip("|"):
        if ch == "`":
            code = not code
        if ch == "|" and not code:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    parts.append(cur.strip())
    return parts


def classify_result(
    verdict: str,
    actual: str,
    failure: str,
    case_id: str,
) -> str:
    """Map a test plan verdict to a report status."""
    if verdict == "Pass" or verdict.startswith("Pass (no new"):
        return "PASS"
    if verdict == "Fail":
        return "FAIL"
    if verdict.startswith("Pass (last record)"):
        return "NOT RUN"
    if verdict == "Fail (open)":
        return "BLOCKED" if "decision" in actual + failure else "NOT RUN"
    raise SystemExit(f"{case_id}: unknown result {verdict!r}")


# ---------------------------------------------------------------- cases
items, section, last_reqs = [], None, []
for line in plan:
    m = re.match(r"###? (\d+(?:\.\d+)?)\.? (.*)", line)
    if m:
        number, title = m.group(1), plain(m.group(2))
        title = re.sub(r"\s*\((demonstration|records)[^)]*\)", "", title)
        title = re.sub(r"\s*\(`?main\.py --check`?\)", "", title)
        title = re.sub(r"\s*\(`?Train-Ctrl_HW/tests/.*\)$", "", title)
        section = {"title": title, "plan_ref": f"plan §{number}",
                   "cases": []}
        continue
    if not line.startswith(f"| TC-{which.upper()}-"):
        continue
    c = cells(line)
    if len(c) != 9:
        raise SystemExit(f"bad row: {line[:60]}")
    case_id = plain(c[0]).replace(" S", "")
    reqs = []
    for token in c[1].split(","):
        word = plain(token).split(" ")[0]
        if plain(token) == "Same":
            reqs = list(last_reqs)
            break
        if re.match(r"ST-\d+/\d+$", word):
            first, second = word[3:].split("/")
            reqs += [f"ST-{first}", f"ST-{second}"]
        elif REQ.match(word):
            reqs.append(word)
    if plain(c[1]).startswith("10 ms") or plain(c[1]).startswith("NFR ("):
        reqs.append("NFR-002")
    last_reqs = reqs
    verdict, actual, failure = plain(c[5]), plain(c[4]), plain(c[6])
    result = classify_result(verdict, actual, failure, case_id)
    evidence = actual
    if failure and failure != "None" and failure.rstrip(".") not in actual:
        evidence += f" Failure: {failure}"
    if items == [] or items[-1] is not section:
        items.append(section)
    section["cases"].append({
        "id": case_id, "result": result, "evidence": evidence,
        "tester": plain(c[7]), "date": plain(c[8]), "requirements": reqs})

# ------------------------------------------------------- requirements
features = {}
for row in re.findall(r"^\| (FUNC-[\d.]+|[A-Z]+-[\d./ ]+[^|]*?) \| "
                      r"([^|]*) \| ([^|]+) \|", req_md, re.M):
    srs, rubric, text = row
    for sid in re.split(r"\s*/\s*", srs.strip()):
        sid = sid.strip()
        if re.match(r"\d", sid):
            sid = srs.split("-")[0] + "-" + sid
        features.setdefault(sid, plain(text))
    r = re.match(r"(\d+\.\d+)", rubric.strip())
    if r:
        features.setdefault(r.group(1), plain(text))
for m in re.finditer(r"^\| (M\d+) \| \*\*(.+?)\*\*", req_md, re.M):
    features[m.group(1)] = plain(m.group(2)).rstrip(".")
features.update({
    "NFR-003/004": "Validate input; reject without changing state",
    "NFR-002": "Each tick within its budget (10 ms at 10x)",
    "INTF-010": "HW and SW interfaces equivalent",
    "D021": "HW variant: the PC relays each tick to the Pi and checks "
            "its agent hash (truth D021)",
    "ST-02": "Group system test: dispatch on the Green Line",
    "ST-03": "Group system test: dispatch on the Red Line (HW variants)",
    "ST-09": "Group system test: passenger emergency brake",
    "ST-10": "Group system test: train failure",
    "ST-14": "Group system test: invalid input",
    "4.10": "Stop when authority is exhausted, or a failure is detected",
    "4.9": "Announce stations; stop correctly at each station",
})
traced = {r for i in items for c in i["cases"] for r in c["requirements"]}
used = sorted(traced,
              key=lambda r: (
                  0 if re.match(r"\d", r) else
                  1 if r.startswith("FUNC") else
                  2 if r.startswith("M") else
                  3 if r.startswith(("NFR", "INTF", "D0")) else 4,
                  [int(x) for x in re.findall(r"\d+", r)]))
missing = [r for r in used if r not in features]
if missing:
    raise SystemExit(f"no feature text for {missing}")
requirements = [{"id": r, "feature": features[r]} for r in used]

# ------------------------------------------------------- module facts
ENV_COMMON = [
    ["Date run", "2026-12-10, 13:30–17:00 local time (EST)"],
    ["Machine", "JT, Microsoft Windows 11 Home build 26300, Intel Core "
                "i7-1165G7, 16 GB"],
    ["Toolchain", "Python 3.14.3, PySide6 6.11.2, pytest 9.2.0, flake8 "
                  "7.4.1 (Train-Ctrl_HW/.venv); meets the toolchain "
                  "convention (Python 3.10+, PySide6 6.11+)"],
    ["Display", "Qt offscreen platform (QT_QPA_PLATFORM=offscreen) with "
                "QT_QPA_FONTDIR=C:\\Windows\\Fonts"],
]
evidence_dir = repo / f"documents/test-evidence/train-controller-{which}"
shots = sorted(p for p in evidence_dir.glob("*.png"))
caption = {
    "01-signed-out": "sign-in view; the train is waiting for its gains",
    "02-gains-popup": "the engineer's Control gains pop-up",
    "03-negative-kp-refused": "Kp −5 refused: \"Kp and Ki cannot be "
                              "negative.\"",
    "04-gains-set": "gains set (Kp 400000, Ki 8000); console handed to "
                    "the driver",
    "05-driving": "Manual, target 30 mph, accelerating at 480 kW",
    "06-service-brake": "service brake applied, speed falling",
    "07-ebrake": "emergency brake on; release refused while moving",
    "08-doors": "right doors open at a stand away from a station",
    "09-fail-brake": "brake failure detected; emergency brake on",
    "09-fail-engine": "engine failure detected; emergency brake on",
    "09-fail-signal_pickup": "signal pickup failure detected; commanded "
                             "speed and authority shown as --",
    "10-automatic": "Automatic, following the commanded 40 mph",
    "11-scrum-147-right-door": "SCRUM-147: right doors opened on "
                               "DORMONT's block with the platform on "
                               "the left",
}
CONSOLE = "SW" if which == "sw" else "HW"
figures = [{"path": os.path.relpath(p, out.resolve().parent)
            .replace(os.sep, "/"),
            "caption": f"{CONSOLE} console — "
            f"{caption.get(p.stem, p.stem)} ({p.name})", "width": 5.2}
           for p in shots]

if which == "sw":
    spec = {
        "module": "Train Controller (Software)",
        "module_subtitle": "Train Controller SW Module",
        "prepared_by": "Jonathan Tsang (Train Controller SW owner)",
        "test_plan": "test_plan_train_controller_sw.md v1.0 (2026-12-10)",
        "purpose": (
            "This report records the execution of the Train Controller SW "
            "Test Plan v1.0 against the module on hw_pi_test: what was "
            "run, how, the result of every test case with who ran it and "
            "when, the defects found and the requirements they affect. "
            "It is the WP3 executed test plan deliverable for the "
            "module."),
        "environment": ENV_COMMON + [
            ["Source", "Branch hw_pi_test @ 206d10e (automated runs and "
                       "console cases); SCRUM-147 case @ 3ad5cf4, which "
                       "changes only the Train Model test plan"],
            ["Hardware", "None needed: the SW module runs on the PC"],
        ],
        "how_run": [
            "Console cases (§5.1): documents/test-evidence/"
            "train-controller-sw/sw_console_cases.py started the real "
            "test bench (main.py --test) offscreen, spawned G-1, R-2 and "
            "G-3, and drove R-2 on the SW console through the console's "
            "own actions (sign in, set gains, dial, brakes, doors, "
            "lights), injected failures from the bench, read what the "
            "console showed and saved a screenshot. 35 of 36 cases; "
            "SCRUM-147 by sw_scrum147_case.py.",
            "Self-check (§5.2): from Train-Ctrl_HW, python main.py "
            "--check. Each section of check.py is a case; the run "
            "reports every broken rule.",
            "Unit cases (§5.3): python -m pytest on "
            "tests/test_engine_detection.py, test_harness_driven.py and "
            "test_window_scaling.py; RosterTest in "
            "common/harness/tests/test_harness_edges.py. JUnit XML "
            "mapped to each case by file and class.",
            "Integration (§5.4): from the repository root, python -m "
            "pytest common/harness/tests/test_harness_train_loop.py with "
            "TRACK_OVERFLOW_ROUND_TRIP=1, test_harness_red_loop.py and "
            "the seven-module case of test_harness_hw_system.py.",
            "A person should repeat the console cases on the live "
            "window before acceptance.",
        ],
        "verdict": (
            "One case failed: TC-SW-36, the open defect SCRUM-147 (doors "
            "open on the non-platform side on a station block). Its "
            "retest TC-SW-65 is blocked until the door rule is decided. "
            "TC-SW-63 is the 12-10 test fault, fixed and passed on "
            "retest (TC-SW-64). Every other safety case passed."),
        "automated_totals": (
            "Unit: 73 passed, 97 subtests, 0 failed; RosterTest 7 "
            "passed. Self-check: 0 QML warnings, 0 behaviour problems. "
            "Integration: train loop 29 passed (round trips on); red "
            "loop and seven-module run 3 passed. Console script: 35 of "
            "36 as expected, 1 failed (SCRUM-147)."),
        "results_intro": (
            "Result per case of the plan, with the tester and date. "
            "Evidence names what was observed; figures are in §7. "
            "Colours: green pass, red fail, amber blocked, grey not run."),
        "defects_intro": (
            "Entered in Jira (project SCRUM). Severity: Critical (unsafe, "
            "no work-around), Major (wrong behaviour of a requirement), "
            "Minor (work-around or test fault), Cosmetic."),
        "defects": [
            {"id": "D1", "severity": "Major",
             "description": "SCRUM-147: on a station block before "
             "arrival, the driver can open the doors on the side away "
             "from the platform at a stand. Rule M6 allows either side "
             "away from the stop; the fix changes M6 and needs the "
             "owners' decision.",
             "cases": "TC-SW-36, TC-SW-65",
             "owner": "Jonathan Tsang / Ivan Zheng"},
            {"id": "D2", "severity": "Minor (test)",
             "description": "After 34ff758 (one HW train on either "
             "line) the red-loop and seven-module tests still asserted "
             "Green SW / Red HW. Fixed in 601712a; passed on retest.",
             "cases": "TC-SW-63, TC-SW-64",
             "owner": "Jonathan Tsang"},
        ],
        "risks": [
            {"id": "R1", "risk": "A driver opens doors away from the "
             "platform on a station block", "status": "Open",
             "note": "Confirmed by TC-SW-36 (SCRUM-147); fix waits on the "
             "M6 decision."},
            {"id": "R2", "risk": "Where a train stops depends on the "
             "wayside's commands", "status": "Open",
             "note": "The controller's part passed (TC-SW-37, TC-SW-56, "
             "TC-SW-57); stops are shown at system level."},
            {"id": "R3", "risk": "Tests drift from the rules they check",
             "status": "Mitigated",
             "note": "Seen on 12-10 (D2); the tests now check routing "
             "through the roster, not by line."},
        ],
        "approvals": [
            {"name": "Jonathan Tsang",
             "role": "Train Controller SW owner, tester",
             "date": "2026-12-10"},
            {"name": "Landis Strohecker", "role": "QA lead, reviewer",
             "date": "Pending"},
        ],
        "evidence_intro": (
            "Screenshots of the SW console taken by the scripted run, "
            "offscreen at 800 × 500. Raw artifacts (JUnit XML, logs, "
            "scripts) are kept with the run; the scripts are in "
            "documents/test-evidence/train-controller-sw/."),
    }
else:
    spec = {
        "module": "Train Controller (Hardware)",
        "module_subtitle": "Train Controller HW Module (Raspberry Pi 5)",
        "prepared_by": "Ivan Zheng (Train Controller HW owner); executed "
                       "in Jonathan Tsang's session",
        "test_plan": "test_plan_train_controller_hw.md v1.0 (2026-12-10)",
        "purpose": (
            "This report records the execution of the Train Controller HW "
            "Test Plan v1.0: the Pi bundle and handshake, the link, the "
            "HW console, the system with the Pi agents simulated, and the "
            "dated real-Pi records, with who ran each case and when. It "
            "is the WP3 executed test plan deliverable for the module."),
        "environment": ENV_COMMON + [
            ["Source", "Branch hw_pi_test @ 2b3c58d (bundle, link, "
                       "system); console cases @ 206d10e, same "
                       "controller code. Pi agent hash d01bd06e…"],
            ["Hardware", "No Raspberry Pi attached on 2026-12-10: Pi "
                         "cases used the Pi agent as a local process. "
                         "Real-Pi results are from the 2026-11-04 and "
                         "2026-11-15 records (Raspberry Pi 5, Raspberry "
                         "Pi OS Debian 13, USB-C to the PC)."],
        ],
        "how_run": [
            "Bundle and handshake (§5.1): python -m "
            "common.hw_link.provision --module train-controller-hw; "
            "hello_check.py sent the current host's HELLO to the agent "
            "from the new bundle and from the bundle shared on 12-10.",
            "Link tests: python -m pytest common/hw_link/tests, and the "
            "same on f0629fe (before this month's Train Controller "
            "commits) to tell new failures from old ones.",
            "HW console cases (§5.2): hw_console_cases.py started the "
            "real bench offscreen and drove G-1 on the HW console, as for "
            "SW; SCRUM-147 by hw_scrum147_case.py. On the bench the HW "
            "console's core runs on the PC.",
            "System (§5.3): test_harness_hw_system.py three times; "
            "python -m common.harness.measure --system --test-pi process "
            "--seconds 30 at --speed 1 and 10.",
            "Real Pi (§5.4, §5.5): taken from documents/pi_hw_results/"
            "results.md (e3077ae) and bench/pi_hw_results/"
            "10x-final-report.md (6e110f9). The §5.5 runs are to be made "
            "on the real Pi with the rebuilt bundle.",
        ],
        "verdict": (
            "One case failed this run: TC-HW-34, the open defect "
            "SCRUM-147, as on SW. TC-HW-38 missed 10x on this laptop "
            "(6.68x) with the Pi simulated; the real-Pi record reached "
            "10.00x (TC-HW-39). TC-HW-40 and TC-HW-45 are earlier "
            "failures, superseded and fixed. Four real-Pi cases are not "
            "yet run on this build, and the stale bundle is not yet "
            "replaced on the Pi."),
        "automated_totals": (
            "Link tests: 261 passed, 16 failed, 4 skipped; all 16 also "
            "fail before this month's commits (18 there) and need the "
            "Pi's Linux. HW system tests: 3 of 3 passed in each of 3 "
            "runs. Measure: 1.00x at 1x, 0 slipped; 6.68x at 10x. "
            "Console script: 35 of 36 as expected, 1 failed "
            "(SCRUM-147)."),
        "results_intro": (
            "Result per case of the plan, with the tester and date. "
            "Rows from the real-Pi records name the record. Colours: "
            "green pass, red fail, amber blocked, grey not run."),
        "defects_intro": (
            "Entered in Jira (project SCRUM). Severity: Critical (unsafe, "
            "no work-around), Major (wrong behaviour of a requirement), "
            "Minor (work-around, environment or test fault), Cosmetic."),
        "defects": [
            {"id": "D1", "severity": "Major",
             "description": "SCRUM-147: on a station block before "
             "arrival, the driver can open the doors on the side away "
             "from the platform at a stand. The fix changes rule M6 and "
             "needs the owners' decision.",
             "cases": "TC-HW-34, TC-HW-48",
             "owner": "Ivan Zheng / Jonathan Tsang"},
            {"id": "D2", "severity": "Major",
             "description": "The train-pi.tar.gz shared on 12-10 was "
             "built from 564f6fe and is refused at HELLO by the current "
             "host. A rebuilt bundle is accepted; it must be installed "
             "on the Pi before the demo.",
             "cases": "TC-HW-03, TC-HW-47", "owner": "Ivan Zheng"},
            {"id": "D3", "severity": "Minor (environment)",
             "description": "At 10x with the Pi agents simulated, this "
             "laptop reached 6.68x; the whole system on one host misses "
             "the 10 ms slot. Re-run on the demo PC.",
             "cases": "TC-HW-38", "owner": "Ivan Zheng"},
            {"id": "D4", "severity": "Minor (test)",
             "description": "16 Pi agent tests cannot pass on Windows "
             "(file replace over an open file, systemctl, POSIX paths). "
             "They are for the Pi; not new.",
             "cases": "TC-HW-08", "owner": "Harness owner"},
            {"id": "D5", "severity": "Minor (test)",
             "description": "After 34ff758 the red-loop and "
             "seven-module tests asserted the old routing. Fixed in "
             "601712a; passed on retest.",
             "cases": "TC-HW-45, TC-HW-46", "owner": "Jonathan Tsang"},
        ],
        "risks": [
            {"id": "R1", "risk": "The Pi runs a bundle from another build",
             "status": "Open",
             "note": "Confirmed: the 12-10 bundle is refused (TC-HW-03). "
             "Rebuild and install before the demo (TC-HW-47)."},
            {"id": "R2", "risk": "The system misses 10x at the demo",
             "status": "Open",
             "note": "6.68x on this laptop simulated; 10.00x recorded "
             "with the real Train Pi (TC-HW-39). Measure on the demo PC "
             "(TC-HW-44)."},
            {"id": "R3", "risk": "Doors open away from the platform",
             "status": "Open", "note": "Confirmed by TC-HW-34 "
             "(SCRUM-147)."},
            {"id": "R4", "risk": "The Pi link drops during a run",
             "status": "Mitigated", "note": "Loss and reboot "
             "recovered in 3 of 3 runs (TC-HW-36)."},
        ],
        "approvals": [
            {"name": "Ivan Zheng",
             "role": "Train Controller HW owner, tester of record",
             "date": "Pending"},
            {"name": "Landis Strohecker", "role": "QA lead, reviewer",
             "date": "Pending"},
        ],
        "evidence_intro": (
            "Screenshots of the HW console taken by the scripted run, "
            "offscreen at 800 × 500. The 1x and 10x measurements are in "
            "measure-2026-12-10.txt; scripts in documents/test-evidence/"
            "train-controller-hw/."),
    }

SUPERSEDED = {"TC-SW-63": "TC-SW-64", "TC-HW-45": "TC-HW-46",
              "TC-HW-40": "TC-HW-39"}
for item in items:
    for case in item["cases"]:
        if case["id"] in SUPERSEDED:
            case["superseded_by"] = SUPERSEDED[case["id"]]

spec.update({
    "version": "1.0", "date": "2026-12-10",
    "project": "ECE1140 Train Management System — Team 3 “Track "
               "Overflow”",
    "project_short": "ECE1140 Train Management System",
    "items": items, "requirements": requirements, "figures": figures,
})
out.write_text(json.dumps(spec, indent=1, ensure_ascii=False),
               encoding="utf-8")
print(out, sum(len(i["cases"]) for i in items), "cases,",
      len(requirements), "requirements")
