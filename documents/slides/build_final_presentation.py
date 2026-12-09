"""Build the final presentation: cost analysis (9.4) and retrospective (10.x).

Run from the repository root:
    python documents/slides/build_final_presentation.py

Cost figures come from documents/project-costing.md; hours and bugs from the
JIRA exports in documents/jira/.
"""

from __future__ import annotations

from datetime import date, timedelta

from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from build_decks import (FONT, INK, LIGHT, MARGIN, MUTED, NAVY, OUT, PAPER,
                         PLANNED, SLIDE_W, WHITE, Deck)

SKY = RGBColor(0x6B, 0x9B, 0xC8)
BODY_TOP = Inches(1.25)
BODY_W = SLIDE_W - 2 * MARGIN

# JIRA Original Estimate and Time Spent, hours per iteration, 2026-12-09.
ITERATIONS = ["Iteration 1", "Iteration 2", "Iteration 3", "WP3"]
HOURS: dict[str, tuple[list[int], list[int]]] = {
    "Landis Strohecker": ([15, 45, 40, 35], [15, 45, 40, 35]),
    "Harry Tye": ([15, 45, 40, 35], [15, 45, 40, 35]),
    "Braden Bosilovich": ([15, 45, 35, 40], [15, 45, 35, 40]),
    "Deni Ephraim": ([15, 45, 35, 40], [15, 45, 35, 40]),
    "Jonathan Tsang": ([15, 45, 40, 35], [15, 45, 40, 35]),
    "Ivan Zheng": ([15, 45, 40, 35], [15, 45, 40, 35]),
    "Kevin Schillinger": ([15, 60, 45, 30], [20, 50, 45, 30]),
}
SW_HOURS = sum(sum(actual) for _, actual in HOURS.values())
SW_RATE = 125
# JIRA bug reports, exported 2026-12-09: key -> (created, resolved).
BUG_REPORTS: dict[str, tuple[date, date | None]] = {
    "SCRUM-81": (date(2026, 10, 3), date(2026, 10, 6)),
    "SCRUM-82": (date(2026, 10, 3), None),
    "SCRUM-87": (date(2026, 10, 5), date(2026, 10, 9)),
    "SCRUM-88": (date(2026, 10, 5), date(2026, 10, 9)),
    "SCRUM-93": (date(2026, 10, 6), date(2026, 10, 9)),
    **{f"SCRUM-{n}": (date(2026, 11, 10), None) for n in range(129, 151)},
    "SCRUM-151": (date(2026, 12, 4), date(2026, 12, 4)),
}
# Last four weeks of development: Saturday to Friday, the last ending demo day.
WEEK_ENDS = [date(2026, 11, 20), date(2026, 11, 27), date(2026, 12, 4),
             date(2026, 12, 10)]
WINDOW_START = date(2026, 11, 13)
# (key, module, Jira priority, summary, what happened)
BUG_SAMPLE = [
    ("SCRUM-129", "Harness", "Highest",
     "Route requests never reach a Track Controller",
     "The harness dropped the CTC's route requests. Red 15 sat against "
     "the CTC's request for 14,644 s."),
    ("SCRUM-137", "Track Controller HW", "Highest",
     "Red 15 can never be set for 16 to 1",
     "The PLC rule only saw a train already on block 1. R1 waited on 16 "
     "for 14,447 s with R2\u2013R10 behind it."),
    ("SCRUM-139", "CTC Office", "Highest",
     "A train that overruns onto a points block is lost",
     "R3 rolled onto block 17 and the CTC dropped it, so Red stopped for "
     "the rest of the run."),
    ("SCRUM-147", "Train Controller", "High",
     "Doors open at any stand on a station block",
     "19 unscheduled door openings in one run. The controller cannot see "
     "the schedule, so the fix needs the CTC."),
    ("SCRUM-150", "Track Model", "Low",
     "A full train boards in one tick",
     "222 passengers boarded G1 at PIONEER in a single simulation step."),
    ("SCRUM-151", "Train Model", "Medium",
     "Windows extend below the work area at 720 \u00d7 450",
     "Frames were 481 px tall on a 402 px work area. Fixed Dec 4 by "
     "letting the window shrink to fit."),
]

MATERIALS = [
    ("Track controller", "11", "$5,000", 55_000),
    ("Train controller", "20", "$5,000", 100_000),
    ("Windows PC (CTC workstation)", "1", "$3,000", 3_000),
    ("Track circuit", "226", "$2,000", 452_000),
    ("Railway crossing gate & lights", "4", "$10,000", 40_000),
    ("Cable", "65,948 ft", "$10/ft", 659_480),
]
LABOR = [
    ("Installation", "257 devices \u00d7 20 hr = 5,140 hr", "$75/hr",
     385_500),
    ("Cable installation", "65,948 ft", "$18/ft", 1_187_064),
    ("Software engineering", f"{SW_HOURS:,} hr logged in JIRA",
     f"${SW_RATE}/hr", SW_HOURS * SW_RATE),
]
OVERHEAD_RATE = 2.0
PRICE_COGS_RATIO = 0.30


def money(value: float) -> str:
    return f"${value:,.0f}"


def card(deck: Deck, slide, left, top, width, height, fill=PAPER):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.adjustments[0] = 0.06
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = LIGHT
    return shape


def stat(deck: Deck, slide, left, top, width, height, value, label,
         size=36):
    card(deck, slide, left, top, width, height)
    pad = Inches(0.2)
    deck._text(slide, left + pad, top + Inches(0.15), width - 2 * pad,
               Inches(0.8), value, size=size, color=NAVY, bold=True)
    deck._text(slide, left + pad, top + Inches(0.95), width - 2 * pad,
               height - Inches(1.05), label, size=14, color=MUTED)


def polish_table(slide, numeric_cols=(), bold_rows=()):
    table = next(s for s in slide.shapes if s.has_table).table
    for r, row in enumerate(table.rows):
        for c, cell in enumerate(row.cells):
            for para in cell.text_frame.paragraphs:
                if c in numeric_cols:
                    para.alignment = PP_ALIGN.RIGHT
                if r in bold_rows:
                    for run in para.runs:
                        run.font.bold = True
    return table


def notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def style_chart(chart):
    chart.has_title = False
    chart.font.name = FONT
    chart.font.size = Pt(14)
    chart.font.color.rgb = INK


# -- 9.4 Cost analysis ---------------------------------------------------

def slide_scope(deck: Deck) -> None:
    slide = deck._chrome("What we priced: the deployed Green and Red lines",
                         "9.4 Cost analysis")
    stats = [
        ("11", "Wayside controllers\n6 SW (Green), 5 HW (Red)"),
        ("20", "Train controllers\n10 trains per line"),
        ("226", "Track circuits\none per block"),
        ("4", "Railway crossings\ngates and lights"),
        ("65,948", "Feet of cable\nequal to track length"),
    ]
    gap = Inches(0.3)
    width = (BODY_W - gap * (len(stats) - 1)) / len(stats)
    for i, (value, label) in enumerate(stats):
        stat(deck, slide, MARGIN + i * (width + gap), BODY_TOP, width,
             Inches(1.9), value, label)
    deck._text(slide, MARGIN, BODY_TOP + Inches(2.4), BODY_W, Inches(2.6), [
        "\u2022  Blue Line excluded: it is a test fixture, not an operating "
        "line (decision D023)",
        "\u2022  One Windows PC runs the CTC Office",
        "\u2022  No redundant voting hardware: diversity comes from separate "
        "SW and HW controllers",
    ], size=20)
    notes(slide, "Counts come from the track layout files and the "
          "deployment design. Fleet size of 20 is a team assumption; the "
          "SRS only requires two or more trains per line.")


def slide_materials(deck: Deck) -> None:
    total = sum(m[3] for m in MATERIALS)
    rows = [[n, q, u, money(t)] for n, q, u, t in MATERIALS]
    rows.append(["Materials subtotal", "", "", money(total)])
    slide = deck.table("Materials: $1.31M, half of it cable",
                       ["Item", "Quantity", "Unit cost", "Total"], rows,
                       [5.6, 2.3, 2.2, 2.33], section="9.4 Cost analysis",
                       size=18)
    polish_table(slide, numeric_cols=(1, 2, 3), bold_rows=(len(rows),))
    deck._text(slide, MARGIN, Inches(4.7), BODY_W, Inches(0.8),
               f"Cable is {659_480 / total:.0%} of materials cost.",
               size=18, color=MUTED)
    notes(slide, "Cable footage is modelled as equal to deployed track "
          "length: 14,552.6 m Green plus 5,548.2 m Red.")


def slide_labor(deck: Deck) -> None:
    materials = sum(m[3] for m in MATERIALS)
    labor = sum(l[3] for l in LABOR)
    rows = [[n, b, r, money(t)] for n, b, r, t in LABOR]
    rows.append(["Labor subtotal", "", "", money(labor)])
    rows.append(["Overhead", "200% \u00d7 materials", "",
                 money(OVERHEAD_RATE * materials)])
    slide = deck.table("Labor and overhead",
                       ["Item", "Basis", "Rate", "Total"], rows,
                       [3.6, 4.6, 1.9, 2.33], section="9.4 Cost analysis",
                       size=18)
    polish_table(slide, numeric_cols=(2, 3), bold_rows=(4, 5))
    deck._text(slide, MARGIN, Inches(3.95), BODY_W, Inches(1.4), [
        "All three labor rates are fully burdened, so overhead is applied "
        "to materials only.",
        "Installation covers 11 track controllers, 20 train controllers "
        "and 226 track circuits.",
    ], size=18, color=MUTED)
    notes(slide, "Software engineering is priced at the hours the team "
          "logged in JIRA; slide 10.0 breaks them down by member.")


def slide_cogs(deck: Deck) -> None:
    materials = sum(m[3] for m in MATERIALS)
    labor = sum(l[3] for l in LABOR)
    overhead = OVERHEAD_RATE * materials
    cogs = materials + labor + overhead
    price = cogs / PRICE_COGS_RATIO
    slide = deck._chrome(f"Cost of goods ${cogs / 1e6:.2f}M; offer price "
                         f"${price / 1e6:.2f}M", "9.4 Cost analysis")
    col_w = Inches(5.6)
    stat(deck, slide, MARGIN, BODY_TOP, col_w, Inches(1.9), money(cogs),
         "Cost of goods sold\n= 3 \u00d7 materials + labor", size=40)
    stat(deck, slide, MARGIN, BODY_TOP + Inches(2.2), col_w, Inches(1.9),
         money(price), "Offer price\n= COGS \u00f7 0.30 (30% COGS target)",
         size=40)
    deck._text(slide, MARGIN, BODY_TOP + Inches(4.4), col_w, Inches(1.0),
               f"Margin: {1 - PRICE_COGS_RATIO:.0%} of price, "
               f"${(price - cogs) / 1e6:.1f}M.", size=18, color=MUTED)

    data = CategoryChartData()
    data.categories = ["Materials", "Labor", "Overhead"]
    data.add_series("Share of COGS", [materials, labor, overhead])
    left = MARGIN + col_w + Inches(0.5)
    graphic = slide.shapes.add_chart(
        XL_CHART_TYPE.DOUGHNUT, left, BODY_TOP, SLIDE_W - MARGIN - left,
        Inches(5.6), data)
    chart = graphic.chart
    style_chart(chart)
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(16)
    plot = chart.plots[0]
    plot.has_data_labels = True
    labels = plot.data_labels
    labels.show_value = False
    labels.show_percentage = True
    labels.number_format = "0%"
    labels.number_format_is_linked = False
    labels.font.size = Pt(18)
    labels.font.bold = True
    labels.font.color.rgb = WHITE
    for point, color in zip(plot.series[0].points, (NAVY, SKY, PLANNED)):
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = color
    notes(slide, f"Materials {money(materials)}, labor {money(labor)}, "
          f"overhead {money(overhead)}. Overhead is the largest share "
          "because 200% is applied to materials.")


def slide_drivers(deck: Deck) -> None:
    burden = 1 + OVERHEAD_RATE
    items = [
        ("CTC workstation", 3_000 * burden),
        ("Railway crossings", 40_000 * burden),
        ("Software engineering", SW_HOURS * SW_RATE),
        ("Track controllers", 55_000 * burden),
        ("Train controllers", 100_000 * burden),
        ("Installation labor", 385_500),
        ("Cable installation", 1_187_064),
        ("Track circuits", 452_000 * burden),
        ("Cable", 659_480 * burden),
    ]
    # Bar charts draw the first category at the bottom.
    items.sort(key=lambda item: item[1])
    cogs = sum(v for _, v in items)
    slide = deck._chrome("Cable drives over half the cost",
                         "9.4 Cost analysis")
    data = CategoryChartData()
    data.categories = [n for n, _ in items]
    data.add_series("COGS", [v for _, v in items])
    chart_w = Inches(7.9)
    graphic = slide.shapes.add_chart(
        XL_CHART_TYPE.BAR_CLUSTERED, MARGIN, BODY_TOP, chart_w,
        Inches(5.7), data)
    chart = graphic.chart
    style_chart(chart)
    chart.has_legend = False
    chart.value_axis.visible = False
    chart.value_axis.has_major_gridlines = False
    chart.category_axis.tick_labels.font.size = Pt(14)
    chart.category_axis.format.line.fill.background()
    plot = chart.plots[0]
    plot.gap_width = 50
    plot.has_data_labels = True
    labels = plot.data_labels
    labels.number_format = '"$"#,##0,"K"'
    labels.number_format_is_linked = False
    labels.position = XL_LABEL_POSITION.OUTSIDE_END
    labels.font.size = Pt(14)
    for point, (name, _) in zip(plot.series[0].points, items):
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = (
            PLANNED if name.startswith("Cable") else NAVY)

    cable = 659_480 * burden + 1_187_064
    circuits = 452_000 * burden
    left = MARGIN + chart_w + Inches(0.4)
    width = SLIDE_W - MARGIN - left
    stat(deck, slide, left, BODY_TOP, width, Inches(1.75),
         f"{cable / cogs:.0%}", f"Cable and its installation, "
         f"${cable / 1e6:.2f}M", size=36)
    stat(deck, slide, left, BODY_TOP + Inches(2.0), width, Inches(1.75),
         f"{circuits / cogs:.0%}", f"Track circuits, "
         f"${circuits / 1e6:.2f}M", size=36)
    deck._text(slide, left, BODY_TOP + Inches(4.0), width, Inches(1.6),
               "Materials shown with their 200% overhead, so the bars sum "
               "to COGS.", size=14, color=MUTED)
    notes(slide, f"Before overhead, cable and its installation are "
          f"{(659_480 + 1_187_064) / cogs:.0%} of COGS; with the materials "
          f"overhead they are {cable / cogs:.0%}. Either way they are the "
          "largest driver, because the line is about 20 km long.")


def slide_risks(deck: Deck) -> None:
    materials = sum(m[3] for m in MATERIALS)
    labor = sum(l[3] for l in LABOR)
    alt_cogs = (1 + OVERHEAD_RATE) * (materials + labor)
    per_train = (1 + OVERHEAD_RATE) * 5_000 + 20 * 75
    risks = [
        ("Fleet size is assumed",
         f"20 trains. Each added train adds {money(per_train)} to COGS and "
         f"{money(per_train / PRICE_COGS_RATIO)} to price."),
        ("Cable = track length",
         "Real conduit routes around roads and structures, so it runs "
         "longer. Cable is our largest cost."),
        ("Overhead base is assumed",
         f"If 200% applies to labor too, COGS rises to "
         f"${alt_cogs / 1e6:.2f}M and price to "
         f"${alt_cogs / PRICE_COGS_RATIO / 1e6:.1f}M."),
        ("Student hours, pro rates",
         f"{SW_HOURS} logged course hours billed at ${SW_RATE}/hr assumes "
         "they equal a professional team's hours."),
        ("No spares",
         "Exactly the controllers needed to run; none held for field "
         "replacement."),
        ("Switches are unpriced",
         "The 13 switch machines have no cost line of their own."),
    ]
    slide = deck._chrome("Where the estimate could be wrong",
                         "9.4 Cost analysis")
    gap = Inches(0.3)
    cols, rows = 3, 2
    width = (BODY_W - gap * (cols - 1)) / cols
    height = Inches(2.65)
    pad = Inches(0.2)
    for i, (head, body) in enumerate(risks):
        left = MARGIN + (i % cols) * (width + gap)
        top = BODY_TOP + (i // cols) * (height + gap)
        card(deck, slide, left, top, width, height)
        deck._text(slide, left + pad, top + Inches(0.15), width - 2 * pad,
                   Inches(0.5), head, size=20, color=NAVY, bold=True)
        deck._text(slide, left + pad, top + Inches(0.8), width - 2 * pad,
                   height - Inches(0.95), body, size=16)
    notes(slide, "The overhead alternative applies 200% to materials and "
          "labor alike. Rates were given as fully burdened, so we did not.")


# -- 10.x Retrospective --------------------------------------------------

def diff(value: int) -> str:
    return f"{value:+,}" if value else "0"


def slide_hours(deck: Deck) -> None:
    rows = []
    for name, (est, act) in HOURS.items():
        rows.append([name, f"{sum(est):,}", f"{sum(act):,}",
                     diff(sum(act) - sum(est))])
    total_est = sum(sum(e) for e, _ in HOURS.values())
    total_act = sum(sum(a) for _, a in HOURS.values())
    rows.append(["Team total", f"{total_est:,}", f"{total_act:,}",
                 diff(total_act - total_est)])
    slide = deck.table(
        f"Estimated {total_est:,} hours, worked {total_act:,}",
                       ["Team member", "Estimated (hr)", "Actual (hr)",
                        "Difference"], rows, [3.61, 2.94, 2.94, 2.94],
                       section="10.0 Hours", size=16)
    polish_table(slide, numeric_cols=(1, 2, 3), bold_rows=(len(rows),))
    deck._text(slide, MARGIN, Inches(5.1), BODY_W, Inches(1.2), [
        "Estimated: JIRA Original Estimate. Actual: JIRA Time Spent. "
        "Summed over Iterations 1\u20133 and WP3.",
        f"The cost analysis bills these {total_act} hr at ${SW_RATE}/hr: "
        f"{money(total_act * SW_RATE)} of software engineering.",
    ], size=16, color=MUTED)
    by_iteration = "; ".join(
        f"{it} {sum(e[i] for e, _ in HOURS.values())} est / "
        f"{sum(a[i] for _, a in HOURS.values())} actual"
        for i, it in enumerate(ITERATIONS))
    notes(slide, f"Team hours by iteration: {by_iteration}. Kevin "
          "front-loaded Iteration 1 (+5) and came in under on Iteration 2 "
          "(-10).")


def bug_weeks() -> list[tuple[str, int, int, int]]:
    """(label, opened, closed, open at week end) for each week."""
    weeks = []
    start = WINDOW_START
    for end in WEEK_ENDS:
        opened = sum(start < c <= end for c, _ in BUG_REPORTS.values())
        closed = sum(r is not None and start < r <= end
                     for _, r in BUG_REPORTS.values())
        still_open = sum(c <= end and (r is None or r > end)
                         for c, r in BUG_REPORTS.values())
        first = start + timedelta(days=1)
        label = f"{first:%b} {first.day} \u2013 {end:%b} {end.day}"
        weeks.append((label, opened, closed, still_open))
        start = end
    return weeks


def slide_bugs(deck: Deck) -> None:
    weeks = bug_weeks()
    slide = deck._chrome("Bug count per week, last four weeks",
                         "10.1 Bugs")
    data = CategoryChartData()
    data.categories = [w[0] for w in weeks]
    data.add_series("Opened", [w[1] for w in weeks])
    data.add_series("Closed", [w[2] for w in weeks])
    data.add_series("Open at week end", [w[3] for w in weeks])
    chart_w = Inches(7.9)
    graphic = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, MARGIN, BODY_TOP, chart_w,
        Inches(5.3), data)
    chart = graphic.chart
    style_chart(chart)
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.TOP
    chart.legend.include_in_layout = False
    chart.value_axis.has_major_gridlines = False
    chart.value_axis.visible = False
    chart.category_axis.tick_labels.font.size = Pt(14)
    plot = chart.plots[0]
    plot.gap_width = 60
    plot.has_data_labels = True
    plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    plot.data_labels.font.size = Pt(14)
    for series, color in zip(plot.series, (PLANNED, NAVY, SKY)):
        series.format.fill.solid()
        series.format.fill.fore_color.rgb = color

    total = len(BUG_REPORTS)
    done = sum(r is not None for _, r in BUG_REPORTS.values())
    batch = sum(c == date(2026, 11, 10) for c, _ in BUG_REPORTS.values())
    left = MARGIN + chart_w + Inches(0.4)
    width = SLIDE_W - MARGIN - left
    stat(deck, slide, left, BODY_TOP, width, Inches(1.75), str(total),
         f"Bug reports in JIRA, {done} closed", size=36)
    stat(deck, slide, left, BODY_TOP + Inches(2.0), width, Inches(1.75),
         str(batch), "Filed Nov 10 from one full-system integration run",
         size=36)
    deck._text(slide, MARGIN, BODY_TOP + Inches(5.4), BODY_W, Inches(0.4),
               "Source: JIRA, every issue labelled bug or titled Bug, "
               "exported Dec 9.", size=12, color=MUTED)
    notes(slide, "Weeks run Saturday to Friday; the last ends on demo day, "
          "Thursday Dec 10. The 22 integration findings were filed on "
          "Nov 10, the Tuesday before this window, so the open count "
          "starts at 23. Jira statuses lag the code: route requests "
          "(SCRUM-129) are wired through the harness in Release 1.0 on "
          "Nov 13, but the issue still says To Do.")


def slide_bug_sample(deck: Deck) -> None:
    slide = deck._chrome("A sample of the bugs we filed", "10.1 Bugs")
    gap = Inches(0.3)
    cols = 3
    width = (BODY_W - gap * (cols - 1)) / cols
    height = Inches(2.4)
    pad = Inches(0.2)
    for i, (key, module, priority, summary, body) in enumerate(BUG_SAMPLE):
        left = MARGIN + (i % cols) * (width + gap)
        top = BODY_TOP + (i // cols) * (height + gap)
        card(deck, slide, left, top, width, height)
        deck._text(slide, left + pad, top + Inches(0.12), width - 2 * pad,
                   Inches(0.35), f"{key} \u00b7 {module} \u00b7 {priority}",
                   size=12, color=MUTED)
        deck._text(slide, left + pad, top + Inches(0.45), width - 2 * pad,
                   Inches(0.75), summary, size=17, color=NAVY, bold=True)
        deck._text(slide, left + pad, top + Inches(1.25), width - 2 * pad,
                   height - Inches(1.35), body, size=14)
    notes(slide, "One bug per module, across priorities. Priority is the "
          "Jira priority.")


def slide_lesson(deck: Deck) -> None:
    slide = deck._chrome("Biggest lesson learned", "10.2 Lesson")
    deck._text(slide, MARGIN, BODY_TOP + Inches(0.1), BODY_W, Inches(1.4),
               "Integration is the project, not the last step.", size=36,
               color=NAVY, bold=True)
    points = [
        ("Interfaces drifted",
         "Modules built against their own idea of what neighbours send. "
         "141 proposed facts were filed to the truth store to settle it."),
        ("We added a harness",
         "The central harness (D005) maps each module's outputs to the "
         "next module's inputs, so a field change stops breaking "
         "neighbours."),
        ("Two builds, one contract",
         "SW and HW variants of two controllers had to behave identically "
         "under the same harness."),
    ]
    gap = Inches(0.3)
    width = (BODY_W - gap * 2) / 3
    top = BODY_TOP + Inches(1.7)
    height = Inches(2.9)
    pad = Inches(0.2)
    for i, (head, body) in enumerate(points):
        left = MARGIN + i * (width + gap)
        card(deck, slide, left, top, width, height)
        deck._text(slide, left + pad, top + Inches(0.2), width - 2 * pad,
                   Inches(0.6), head, size=20, color=NAVY, bold=True)
        deck._text(slide, left + pad, top + Inches(0.9), width - 2 * pad,
                   height - Inches(1.05), body, size=16)
    notes(slide, "Team to confirm this is the lesson we want to present.")


def slide_differently(deck: Deck) -> None:
    slide = deck._chrome("What we would do differently",
                         "10.3 Second time around")
    steps = [
        ("Integrate in week one",
         "Stand up the harness with stub modules in the first sprint and "
         "run the whole system end to end every week."),
        ("Freeze interfaces before screens",
         "Agree the signal list and units in the interface dictionary "
         "before building any module UI."),
        ("Track time as we go",
         "Log hours and defects in JIRA weekly, so the estimate can be "
         "corrected mid-project instead of at the end."),
    ]
    gap = Inches(0.3)
    width = (BODY_W - gap * 2) / 3
    height = Inches(4.3)
    pad = Inches(0.25)
    for i, (head, body) in enumerate(steps):
        left = MARGIN + i * (width + gap)
        card(deck, slide, left, BODY_TOP, width, height)
        badge = slide.shapes.add_shape(
            MSO_SHAPE.OVAL, left + pad, BODY_TOP + Inches(0.3),
            Inches(0.8), Inches(0.8))
        badge.fill.solid()
        badge.fill.fore_color.rgb = NAVY
        badge.line.fill.background()
        deck._text(slide, left + pad, BODY_TOP + Inches(0.3), Inches(0.8),
                   Inches(0.8), str(i + 1), size=28, color=WHITE, bold=True,
                   align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        deck._text(slide, left + pad, BODY_TOP + Inches(1.35),
                   width - 2 * pad, Inches(0.9), head, size=22, color=NAVY,
                   bold=True)
        deck._text(slide, left + pad, BODY_TOP + Inches(2.3),
                   width - 2 * pad, height - Inches(2.45), body, size=18)
    notes(slide, "Team to confirm these three.")


def build() -> None:
    deck = Deck("Track Overflow \u00b7 Final presentation \u00b7 "
                "2026-12-10")
    deck.title("Cost Analysis and Retrospective", "Track Overflow \u00b7 "
               "North Shore Extension train control system",
               "ECE 1140 \u00b7 Final presentation \u00b7 2026-12-10")
    slide_scope(deck)
    slide_materials(deck)
    slide_labor(deck)
    slide_cogs(deck)
    slide_drivers(deck)
    slide_risks(deck)
    slide_hours(deck)
    slide_bugs(deck)
    slide_bug_sample(deck)
    slide_lesson(deck)
    slide_differently(deck)
    deck.save(OUT / "final_cost_retrospective.pptx")


if __name__ == "__main__":
    build()
