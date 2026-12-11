# Test results reports (WP3 e and f)

The course asks for a test plan per IEEE 829 (WP3 e: the specific inputs and expected
outputs of each test, and a template for the outcome, who performed the test and
when) and for that plan executed (WP3 f). Each module keeps its **test plan** and,
next to it, a **Test Results** report: the plan's cases with their outcome, tester
and date. The report follows the layout of the Track Controller HW report.

| Module | Test plan | Test results |
|---|---|---|
| Train Controller SW | [test_plan_train_controller_sw.md](../test_plan_train_controller_sw.md) | [Train_Controller_SW_Test_Results.docx](Train_Controller_SW_Test_Results.docx) |
| Train Controller HW | [test_plan_train_controller_hw.md](../test_plan_train_controller_hw.md) | [Train_Controller_HW_Test_Results.docx](Train_Controller_HW_Test_Results.docx) |

## Make your module's report

Either fill in the Word template by hand, or fill in a JSON file and generate the
report; both give the same layout.

**By hand:** copy [Test_Results_Template.docx](Test_Results_Template.docx), replace
every `[bracketed]` text, add one row per case of your plan, and update the summary
counts and the requirements table to match your rows.

**Generated** (the summary counts and the requirements status are worked out for you):

1. Copy [results-template.json](results-template.json) to
   `documents/test-results/<module>-results.json`.
2. Fill it in. One entry in `items` per test item of your plan, one entry in
   `cases` per case:
   - `result` is `PASS`, `FAIL`, `BLOCKED` or `NOT RUN`.
   - `evidence` is what you saw, with numbers; for a failure add
     `Failure: <why> (<Jira key>)`.
   - `tester` and `date` say who ran the case and when.
   - `requirements` lists the requirement IDs the case traces to; each ID needs an
     entry in `requirements` with its text.
   - A failure that was fixed and passed on a retest keeps its row as `FAIL`, with
     `"superseded_by": "<retest ID>"`, so it does not count against its
     requirements.
   - `figures` lists screenshots: `{"path": "../test-evidence/<module>/x.png",
     "caption": "...", "width": 5.2}`, the path relative to the JSON file.
3. Generate, from the repository root (needs `python-docx` in a virtual
   environment: `python -m pip install python-docx`):

   ```powershell
   python documents\test-results\make_test_results.py documents\test-results\<module>-results.json documents\test-results\<Module>_Test_Results.docx
   ```

4. Open the result in Word and check it before submitting.

## How the Train Controller reports were made

`train_controller_results.py` reads the Train Controller test plans' tables (filled
from the 2026-12-10 runs) into `train-controller-sw-results.json` and
`train-controller-hw-results.json`; `make_test_results.py` then builds the reports:

```powershell
python documents\test-results\train_controller_results.py sw . documents\test-results\train-controller-sw-results.json
python documents\test-results\make_test_results.py documents\test-results\train-controller-sw-results.json documents\test-results\Train_Controller_SW_Test_Results.docx
```
