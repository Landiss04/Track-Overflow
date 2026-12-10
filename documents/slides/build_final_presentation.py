"""Build the final presentation: cost analysis (9.4) and retrospective (10.x).

Run from the repository root:
    python documents/slides/build_final_presentation.py

Cost figures come from documents/project-costing.md; hours from the JIRA
export in documents/jira/; bugs from Kevin's integration reviews
(documents/central-harness-windows-gui-2026-10-28.md and
documents/module-owner-review.md), traced to their fixing commits.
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
JIRA_BUGS: dict[str, tuple[date, date | None]] = {
    "SCRUM-81": (date(2026, 10, 3), date(2026, 10, 6)),
    "SCRUM-82": (date(2026, 10, 3), None),
    "SCRUM-87": (date(2026, 10, 5), date(2026, 10, 9)),
    "SCRUM-88": (date(2026, 10, 5), date(2026, 10, 9)),
    "SCRUM-93": (date(2026, 10, 6), date(2026, 10, 9)),
    **{f"SCRUM-{n}": (date(2026, 11, 10), None) for n in range(129, 151)},
    "SCRUM-151": (date(2026, 12, 4), date(2026, 12, 4)),
}


def d(month: int, day: int) -> date:
    return date(2026, month, day)


# Bugs from Kevin's integration reviews: the Windows GUI walkthrough (F-numbers,
# filed Oct 29) and the module owner review (filed Oct 24, answers to Nov 2).
# (ID, module, reported, fixed or None). Fix dates are the fixing commit's.
INTEGRATION_BUGS: list[tuple[str, str, date, date | None]] = [
    ("F1/F38", "Track Ctrl SW", d(10, 29), d(10, 30)),
    ("F2", "Train Ctrl", d(10, 29), d(10, 30)),
    ("F20", "CTC", d(10, 29), d(10, 30)),
    ("F21", "CTC", d(10, 29), d(10, 30)),
    ("F22", "CTC", d(10, 29), d(10, 30)),
    ("F31", "CTC", d(10, 29), d(10, 30)),
    ("F32", "CTC", d(10, 29), d(10, 30)),
    ("F32b", "CTC", d(10, 29), d(10, 30)),
    ("Block picker", "CTC", d(10, 29), d(10, 30)),
    ("Switch 9 label", "CTC", d(10, 29), d(10, 30)),
    ("F23", "Train Ctrl", d(10, 29), d(10, 31)),
    ("F37", "Train Ctrl", d(10, 29), d(10, 31)),
    ("F25", "Train Ctrl", d(10, 29), d(11, 1)),
    ("F35", "Harness", d(10, 29), d(11, 10)),
    ("F4", "Harness", d(10, 29), d(11, 11)),
    ("F7", "Harness", d(10, 29), d(11, 11)),
    ("F11", "Track Ctrl SW", d(10, 29), d(11, 11)),
    ("F3", "CTC", d(10, 29), d(12, 4)),
    ("F5", "Harness", d(10, 29), None),
    ("F6", "Harness", d(10, 29), None),
    ("F8", "Track Ctrl SW", d(10, 29), None),
    ("F9", "Track Ctrl SW", d(10, 29), None),
    ("F10", "Track Ctrl SW", d(10, 29), None),
    ("F12", "Track Ctrl SW", d(10, 29), None),
    ("F13/F14", "Track Ctrl SW", d(10, 29), None),
    ("F15", "Track Ctrl HW", d(10, 29), d(12, 8)),  # after the last week
    ("F17", "Track Ctrl HW", d(10, 29), None),
    ("F18", "Track Ctrl HW", d(10, 29), None),
    ("F29", "Track Model", d(10, 29), None),
    ("F30", "CTC", d(10, 29), None),
    ("F33", "CTC", d(10, 29), None),
    ("F34", "CTC", d(10, 29), None),
    ("F36", "Harness", d(10, 29), None),
    ("LAYOUT-1", "CTC", d(10, 24), d(10, 25)),
    ("CTC-1", "CTC", d(10, 24), d(10, 28)),
    ("SW-1", "Track Ctrl SW", d(10, 24), d(10, 27)),
    ("TM-1", "Track Model", d(10, 24), d(10, 27)),
    ("TM-2", "Track Model", d(10, 24), d(10, 27)),
    ("TM-3", "Track Model", d(10, 24), d(10, 27)),
    ("CTC-3", "CTC", d(10, 24), d(10, 28)),
    ("CTC-2", "CTC", d(10, 24), d(11, 11)),
    ("INPUT-1", "Track Ctrl", d(10, 24), None),
    ("Pickup trips on a valid stop", "Train Ctrl", d(10, 26), d(10, 28)),
    ("Passenger brake release", "Train Model", d(10, 27), d(10, 28)),
    ("Beacon of the next block", "Train Model", d(10, 28), d(10, 28)),
    ("Crossings when not ready", "Track Ctrl SW", d(10, 27), d(10, 28)),
    ("SW vital speed clamp", "Track Ctrl SW", d(10, 28), d(10, 28)),
    ("Engine failure on grades", "Train Ctrl", d(10, 27), d(11, 3)),
    ("test_hw_language", "Track Ctrl SW", d(10, 27), None),
    ("TC-1", "Train Ctrl SW", d(10, 30), d(11, 11)),
    ("Output view resets", "Harness", d(11, 1), d(11, 1)),
    ("Non-string op crash", "Harness", d(11, 1), d(11, 1)),
    ("Maintenance switches cleared", "CTC", d(11, 2), d(11, 2)),
]
# Sunday to Saturday; Thanksgiving week (Nov 22-28) left out.
WEEK_STARTS = [d(10, 18), d(10, 25), d(11, 1), d(11, 8), d(11, 15),
               d(11, 29)]
# (ID, module, status, summary, what happened)
BUG_SAMPLE = [
    ("SW-1", "Track Controller SW", "Fixed Oct 27",
     "The generated authority rule stopped trains for good",
     "It held the block a train was about to enter, so Green trains "
     "stopped at block 64. One added term fixed it."),
    ("F37", "Train Controller", "Fixed Oct 31",
     "A signal pickup failure could never be cleared",
     "It latched until a test bench cleared it, and the harness has no "
     "bench. It now clears when the signal returns."),
    ("F35", "Harness", "Fixed Nov 10",
     "10\u00d7 ran at about 5\u00d7",
     "Ticks took 31.7 ms against a 10 ms budget. Cheaper PLC scans, "
     "redraws and tick pacing, Nov 3\u201310."),
    ("TM-2", "Track Model", "Fixed Oct 27",
     "Trains saw a light only on entering a block",
     "And it was the light for the opposite direction. Every tick now "
     "sends the light ahead facing the train."),
    ("INPUT-1", "Track Controller", "Open",
     "A block missing from the report counts as clear",
     "Unsafe if a report drops a block. A fix is on a feature branch "
     "but was never merged."),
    ("TC-1", "Train Controller SW", "Fixed Nov 11",
     "A Green train ran 10 mph over the limit",
     "34.9 mph in a 24.9 mph block after leaving the yard. Fixed by the "
     "engine-failure rework."),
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
    """(label, reported, fixed, open at week end) for each week."""
    weeks = []
    for start in WEEK_STARTS:
        end = start + timedelta(days=6)
        reported = sum(start <= r <= end for _, _, r, _ in INTEGRATION_BUGS)
        fixed = sum(f is not None and start <= f <= end
                    for _, _, _, f in INTEGRATION_BUGS)
        still_open = sum(r <= end and (f is None or f > end)
                         for _, _, r, f in INTEGRATION_BUGS)
        end_text = (str(end.day) if end.month == start.month
                    else f"{end:%b} {end.day}")
        label = f"{start:%b} {start.day}\u2013{end_text}"
        weeks.append((label, reported, fixed, still_open))
    return weeks


def slide_bugs(deck: Deck) -> None:
    weeks = bug_weeks()
    slide = deck._chrome("Bugs per week through integration", "10.1 Bugs")
    data = CategoryChartData()
    data.categories = [w[0] for w in weeks]
    data.add_series("Reported", [w[1] for w in weeks])
    data.add_series("Fixed", [w[2] for w in weeks])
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

    total = len(INTEGRATION_BUGS)
    fixed = sum(f is not None for _, _, _, f in INTEGRATION_BUGS)
    left = MARGIN + chart_w + Inches(0.4)
    width = SLIDE_W - MARGIN - left
    stat(deck, slide, left, BODY_TOP, width, Inches(1.75), str(total),
         f"Bugs from Kevin's integration reviews, {fixed} fixed", size=36)
    stat(deck, slide, left, BODY_TOP + Inches(2.0), width, Inches(1.75),
         str(total - fixed), "Still open, or no fix found yet", size=36)
    deck._text(slide, MARGIN, BODY_TOP + Inches(5.4), BODY_W, Inches(0.4),
               "Weeks run Sunday to Saturday; Thanksgiving week left out. "
               "Fix dates are the fixing commits'.", size=12, color=MUTED)
    jira_closed = sum(r is not None for _, r in JIRA_BUGS.values())
    notes(slide, "Sources: Kevin's Windows GUI walkthrough (filed Oct 29) "
          "and the module owner review (filed Oct 24, answered through "
          "Nov 2). Most bugs were found and fixed in the last week of "
          "October, during integration. On Dec 9 Kevin and Ivan confirmed "
          "the CTC window size and engine-failure fixes, and that the "
          "engine-failure rework also fixed TC-1; three Green trains "
          "(CTC-2) now run in the scheduled tests. JIRA holds a "
          f"separate {len(JIRA_BUGS)} bug reports ({jira_closed} closed), "
          "most from the Nov 9 integration run; TC-1 and test_hw_language "
          "appear in both.")


def slide_bug_sample(deck: Deck) -> None:
    slide = deck._chrome("A sample of what integration found", "10.1 Bugs")
    gap = Inches(0.3)
    cols = 3
    width = (BODY_W - gap * (cols - 1)) / cols
    height = Inches(2.4)
    pad = Inches(0.2)
    for i, (key, module, status, summary, body) in enumerate(BUG_SAMPLE):
        left = MARGIN + (i % cols) * (width + gap)
        top = BODY_TOP + (i // cols) * (height + gap)
        card(deck, slide, left, top, width, height)
        deck._text(slide, left + pad, top + Inches(0.12), width - 2 * pad,
                   Inches(0.35), f"{key} \u00b7 {module} \u00b7 {status}",
                   size=12, color=MUTED)
        deck._text(slide, left + pad, top + Inches(0.45), width - 2 * pad,
                   Inches(0.75), summary, size=17, color=NAVY, bold=True)
        deck._text(slide, left + pad, top + Inches(1.25), width - 2 * pad,
                   height - Inches(1.35), body, size=14)
    notes(slide, "Five fixed and one still open, across modules. SW-1 and "
          "TM-2 are from the module owner review; F37 and F35 from the "
          "Windows GUI walkthrough.")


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
