"""Build a module's Test Results report (Word) from a JSON file.

Usage:
    python make_test_results.py results.json out.docx

Needs python-docx: ``pip install python-docx`` in a virtual
environment.

The layout follows the team's Track Controller HW test results report:
title block, contents, 1 Introduction (purpose, environment, how the
tests were run), 2 Summary (verdict and counts per test item), 3
Results by test item (one table per item: ID, result, evidence,
tester, date), 4 Defects, 5 Requirements status, 6 Risk status, 7
Evidence (screenshots), 8 Approvals.

Results are PASS, FAIL, BLOCKED or NOT RUN. The summary counts and the
requirements status are computed from the cases; the JSON gives each
case the requirements it traces to. See results-template.json for
every field. A case with "superseded_by" (a failure fixed and passed
on retest) still counts as FAIL in the summary but not against its
requirements.
"""
import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ACCENT = RGBColor(0x1F, 0x3A, 0x5F)
GREY = RGBColor(0x44, 0x44, 0x44)
HEADER_FILL = "D9E2EC"
FILL = {"PASS": "C6EFCE", "FAIL": "FFC7CE", "BLOCKED": "FFEB9C",
        "NOT RUN": "E7E6E6", "INCOMPLETE": "FFEB9C", "N/A": "E7E6E6"}
RESULTS = ("PASS", "FAIL", "BLOCKED", "NOT RUN")
USABLE = 8.5 - 1.6


def setup(doc: Document, header_text: str) -> None:
    """Configure the page layout and header for the report."""
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for side in ("left_margin", "right_margin", "top_margin",
                 "bottom_margin"):
        setattr(sec, side, Inches(0.8))
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.paragraph_format.space_after = Pt(4)
    for name, size in (("Heading 1", 15), ("Heading 2", 12.5)):
        style = doc.styles[name]
        style.font.name, style.font.size = "Calibri", Pt(size)
        style.font.bold, style.font.color.rgb = True, ACCENT
        fonts = style.element.rPr.find(qn("w:rFonts"))
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme",
                     "w:cstheme"):
            if fonts is not None and fonts.get(qn(attr)) is not None:
                del fonts.attrib[qn(attr)]
        style.paragraph_format.space_before = Pt(12)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.keep_with_next = True
    head = sec.header.paragraphs[0]
    run = head.add_run(header_text)
    run.font.size, run.font.color.rgb = Pt(8), GREY
    foot = sec.footer.paragraphs[0]
    foot.alignment = 2
    label = foot.add_run("Page ")
    label.font.size = Pt(8)
    field = foot.add_run()
    field.font.size = Pt(8)
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        field._r.append(el)


def shade(cell, fill: str) -> None:
    """Fill a table cell with the specified color."""
    props = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    props.append(shd)


def table(doc, header, rows, widths, size=9.0, result_col=None,
          bold_last=False):
    """A grid table with a shaded header row repeated on each page."""
    tbl = doc.add_table(rows=1 + len(rows), cols=len(header))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    for r, values in enumerate([header] + rows):
        for c, value in enumerate(values):
            cell = tbl.cell(r, c)
            cell.width = Inches(widths[c])
            par = cell.paragraphs[0]
            par.paragraph_format.space_after = Pt(0)
            run = par.add_run(str(value))
            run.font.size = Pt(size)
            if r == 0:
                run.bold = True
                shade(cell, HEADER_FILL)
            elif c == result_col and str(value) in FILL:
                run.bold = True
                shade(cell, FILL[str(value)])
            if bold_last and r == len(rows):
                run.bold = True
    for i, row in enumerate(tbl.rows):
        props = row._tr.get_or_add_trPr()
        no_split = OxmlElement("w:cantSplit")
        no_split.set(qn("w:val"), "true")
        props.append(no_split)
        if i == 0:
            repeat = OxmlElement("w:tblHeader")
            repeat.set(qn("w:val"), "true")
            props.append(repeat)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return tbl


def labelled(doc, label: str, value: str) -> None:
    """Add a paragraph with a bold label and its value."""
    par = doc.add_paragraph()
    par.paragraph_format.space_after = Pt(1)
    par.add_run(label + ": ").bold = True
    par.add_run(value)


def bullets(doc, items) -> None:
    """Add the supplied items as a bulleted list."""
    for item in items:
        par = doc.add_paragraph(style="List Bullet")
        par.paragraph_format.space_after = Pt(2)
        par.add_run(item)


def requirement_status(spec):
    """Each requirement: PASS, FAIL or INCOMPLETE, from its cases."""
    cases = {}
    for item in spec["items"]:
        for case in item["cases"]:
            for req in case.get("requirements", []):
                cases.setdefault(req, []).append(case)
    rows = []
    for req in spec["requirements"]:
        traced = cases.get(req["id"], [])
        # A failure fixed and passed on its retest is reported in its
        # own row and in the defects, not against the requirement.
        live = [c for c in traced if not c.get("superseded_by")]
        open_cases = [c for c in live if c["result"] != "PASS"]
        not_passed = [f"{c['id']} {c['result'].lower()}"
                      for c in open_cases]
        not_passed += [f"{c['id']} fail, retest {c['superseded_by']} "
                       "passed" for c in traced if c.get("superseded_by")]
        if not traced:
            status = "N/A"
        elif any(c["result"] == "FAIL" for c in open_cases):
            status = "FAIL"
        elif open_cases:
            status = "INCOMPLETE"
        else:
            status = "PASS"
        rows.append([req["id"], req["feature"], status,
                     "; ".join(not_passed) or "None"])
    return rows


def build(spec: dict, out: Path, base: Path) -> None:
    """Build and save the report from its specification."""
    doc = Document()
    setup(doc, f"{spec['project_short']} — Test Results: {spec['module']}")

    title = doc.add_paragraph()
    run = title.add_run("Test Results")
    run.bold, run.font.size, run.font.color.rgb = True, Pt(24), ACCENT
    sub = doc.add_paragraph()
    run = sub.add_run(spec["module"] + " — " + spec["module_subtitle"])
    run.font.size, run.font.color.rgb = Pt(14), GREY
    for label, key in (("Document Version", "version"), ("Date", "date"),
                       ("Prepared By", "prepared_by"),
                       ("Project Name", "project"),
                       ("Test Plan", "test_plan")):
        labelled(doc, label, spec[key])

    sections = ["1. Introduction", "    1.1 Purpose",
                "    1.2 Test Environment", "    1.3 How the Tests Were Run",
                "2. Summary", "3. Results by Test Item"]
    sections += [f"    3.{i} {item['title']}"
                 for i, item in enumerate(spec["items"], 1)]
    sections += ["4. Defects and Observations", "5. Requirements Status",
                 "6. Risk Status", "7. Evidence", "8. Approvals"]
    doc.add_heading("Table of Contents", level=1)
    for line in sections:
        par = doc.add_paragraph(line)
        par.paragraph_format.space_after = Pt(0)

    doc.add_heading("1. Introduction", level=1)
    doc.add_heading("1.1. Purpose", level=2)
    doc.add_paragraph(spec["purpose"])
    doc.add_heading("1.2. Test Environment", level=2)
    table(doc, ["Item", "Value"], spec["environment"], [1.3, USABLE - 1.3])
    doc.add_heading("1.3. How the Tests Were Run", level=2)
    bullets(doc, spec["how_run"])

    doc.add_heading("2. Summary", level=1)
    counts, total = [], {r: 0 for r in RESULTS}
    for item in spec["items"]:
        row = {r: 0 for r in RESULTS}
        for case in item["cases"]:
            row[case["result"]] += 1
            total[case["result"]] += 1
        counts.append([item["title"]] + [row[r] for r in RESULTS]
                      + [len(item["cases"])])
    cases_total = sum(total.values())
    passed = total["PASS"] == cases_total
    verdict = "Passed." if passed else "Not passed."
    par = doc.add_paragraph()
    par.add_run(verdict + " ").bold = True
    par.add_run(spec["verdict"])
    counts.append(["Total"] + [total[r] for r in RESULTS] + [cases_total])
    table(doc, ["Test item", "Pass", "Fail", "Blocked", "Not run", "Cases"],
          counts, [USABLE - 3.0, 0.6, 0.6, 0.65, 0.65, 0.5],
          bold_last=True)
    par = doc.add_paragraph()
    par.add_run("Automated totals. ").bold = True
    par.add_run(spec["automated_totals"])

    doc.add_heading("3. Results by Test Item", level=1)
    doc.add_paragraph(spec["results_intro"])
    for i, item in enumerate(spec["items"], 1):
        doc.add_heading(f"3.{i}. {item['title']} ({item['plan_ref']})",
                        level=2)
        rows = [[c["id"], c["result"], c["evidence"], c["tester"],
                 c["date"]] for c in item["cases"]]
        table(doc, ["ID", "Result", "Evidence / observation", "Tester",
                    "Date"], rows, [0.85, 0.8, USABLE - 3.4, 1.0, 0.75],
              result_col=1)

    doc.add_heading("4. Defects and Observations", level=1)
    doc.add_paragraph(spec["defects_intro"])
    table(doc, ["#", "Severity", "Description", "Cases", "Owner"],
          [[d["id"], d["severity"], d["description"], d["cases"],
            d["owner"]] for d in spec["defects"]],
          [0.4, 0.8, USABLE - 3.0, 0.8, 1.0])

    doc.add_heading("5. Requirements Status", level=1)
    doc.add_paragraph(
        "A requirement passes when every case traced to it passes; FAIL "
        "means at least one traced case failed; INCOMPLETE means none "
        "failed but at least one was blocked or not run.")
    table(doc, ["Requirement", "Feature", "Status", "Cases not passed"],
          requirement_status(spec), [1.1, USABLE - 3.2, 0.9, 1.2],
          result_col=2)

    doc.add_heading("6. Risk Status", level=1)
    table(doc, ["#", "Risk", "Status", "After this run"],
          [[r["id"], r["risk"], r["status"], r["note"]]
           for r in spec["risks"]],
          [0.4, 2.0, 0.8, USABLE - 3.2])

    doc.add_heading("7. Evidence", level=1)
    doc.add_paragraph(spec["evidence_intro"])
    for n, fig in enumerate(spec["figures"], 1):
        pic = doc.add_paragraph()
        pic.alignment = 1
        pic.paragraph_format.keep_with_next = True
        pic.add_run().add_picture(str(base / fig["path"]),
                                  width=Inches(fig.get("width", 5.0)))
        cap = doc.add_paragraph(f"Figure {n} — {fig['caption']}")
        cap.alignment = 1
        cap.runs[0].italic = True
        cap.runs[0].font.size = Pt(9)

    if not spec["figures"]:
        doc.add_paragraph("[Insert each screenshot here, centred, with a "
                          "caption under it: Figure 1 — case ID: what it "
                          "shows.]").runs[0].italic = True

    doc.add_heading("8. Approvals", level=1)
    table(doc, ["Name", "Role", "Date"],
          [[a["name"], a["role"], a["date"]] for a in spec["approvals"]],
          [2.0, USABLE - 3.2, 1.2])

    doc.core_properties.title = f"Test Results: {spec['module']}"
    doc.core_properties.author = spec["prepared_by"]
    doc.save(out)


def main() -> None:
    """Load the report specification and generate the document."""
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    spec = json.loads(src.read_text(encoding="utf-8"))
    for item in spec["items"]:
        for case in item["cases"]:
            if case["result"] not in RESULTS:
                raise SystemExit(f"{case['id']}: result must be one of "
                                 f"{RESULTS}, not {case['result']!r}")
    build(spec, out, src.parent)
    n = sum(len(i["cases"]) for i in spec["items"])
    print(f"{out}: {n} cases, {len(spec['figures'])} figures")


if __name__ == "__main__":
    main()
