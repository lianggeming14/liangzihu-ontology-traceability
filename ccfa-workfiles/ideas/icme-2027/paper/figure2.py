"""Render the two record lookups and aligned pond-day series in Figure 2.

Run with Python 3.10+ and ReportLab. Only the published offline views and
entry_days.json are needed. No service, model, screenshot or image input.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import re

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 510, 108
INK, GREEN, RUST = "#193544", "#006E66", "#B5431D"
RULE, MUTED, LIGHT = "#C5D3D6", "#435C67", "#F1F6F7"
WHITE, PALE = "#FFFFFF", "#E2F2EF"


def data():
    """Verify that both lookups in the table end at the plotted pond."""
    demo = (HERE / "demo.html").read_text(encoding="utf8")
    sales = json.loads(demo.split('id="evidence">')[1].split("</script>")[0])["sales"]
    sale, cohort = "SALE000001", "C14"
    share = sales[sale]["groups"][cohort]
    pond = share["pond"]

    page = (HERE.parent / "evidence.html").read_text(encoding="utf8")
    section = page.split('<section id="K07">')[1].split("</section>")[0]
    seed = re.search(r"K07\s*·\s*种子\s+(\d+)", section)[1]
    calls = re.sub(r"<[^>]+>", " ", section.split("本次实际工具调用")[1])
    lookup = re.search(
        r"index:sale\s+(\w+).*?sales#\d+\s+(\w+).*?(cohorts#\d+)\s+(\w+).*?ponds:(\w+)",
        calls, re.S)
    if not lookup or lookup.groups() != ("S024", "C005", "cohorts#6", pond, pond):
        raise ValueError("Check the archived sale and pond references")
    left = [("Sale", sale), ("Harvest", share["harvest"]),
            ("Cohort", cohort), ("Stay", share["stay"])]
    right = [("Task / seed", "K07 / " + seed), ("Sale", lookup[1]),
             ("Cohort", lookup[2]), ("Source", lookup[3])]

    report = json.loads((HERE.parent / "entry_days.json").read_bytes())
    day, = [v for v in report["days"] if v["pond"] == pond and v["day"] == share["start"]]
    hours = {s["cohort"]: s["hours"] for s in day["stays"]}
    if (pond != "P03" or day["day"] != "2025-06-15" or
            len(day["oxygen"]) != 24 or not all(5 <= v <= 8 for v in day["oxygen"]) or
            hours["C06"] != list(range(24)) or hours[cohort] != list(range(11, 24))):
        raise ValueError("Check the Figure 2 entry-day series against the manuscript")
    return left, right, day, hours


def fonts():
    # Store only embedded glyph subsets, never distribute standalone font files.
    choices = [
        (Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts", "arial.ttf", "arialbd.ttf"),
        (Path("/System/Library/Fonts/Supplemental"), "Arial.ttf", "Arial Bold.ttf"),
        (Path("/usr/share/fonts/truetype/liberation2"),
         "LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ]
    for folder, regular, bold in choices:
        if (folder/regular).is_file() and (folder/bold).is_file():
            pdfmetrics.registerFont(TTFont("Regular", str(folder/regular)))
            pdfmetrics.registerFont(TTFont("Bold", str(folder/bold)))
            return
    raise RuntimeError("Install Arial, Liberation Sans or DejaVu Sans")


def draw():
    left, right, day, hours = data()
    fonts()
    pdf = Canvas(str(HERE / "figure2.pdf"), pagesize=(WIDTH, HEIGHT),
                 initialFontName="Regular", initialFontSize=8, invariant=1)
    pdf.setAuthor("")
    pdf.setTitle("")
    pdf.setCreator("")

    def label(x, y, text, size=8.3, color=INK, bold=False, align="left"):
        pdf.setFillColor(HexColor(color))
        pdf.setFont("Bold" if bold else "Regular", size)
        draw_text = {"left": pdf.drawString, "right": pdf.drawRightString,
                     "center": pdf.drawCentredString}[align]
        draw_text(x, HEIGHT - y - size*.34, text)

    def fill(x, y, width, height, color):
        pdf.setFillColor(HexColor(color))
        pdf.rect(x, HEIGHT-y-height, width, height, fill=1, stroke=0)

    def line(x1, y1, x2, y2, color=RULE, width=.5):
        pdf.setLineWidth(width)
        pdf.setStrokeColor(HexColor(color))
        pdf.line(x1, HEIGHT-y1, x2, HEIGHT-y2)

    # Each source has its own column. Only the target pond is shared.
    mid, edge, start = 114, 228, 238
    fill(0, 0, edge, 16, INK)
    fill(0, 16, edge, 64, WHITE)
    fill(0, 48, edge, 16, PALE)
    for i, (name, rows) in enumerate([("Sales replay", left), ("Agent archive", right)]):
        x = i*mid
        label(x+mid/2, 8, name, 9, WHITE, True, "center")
        for j, (key, value) in enumerate(rows):
            y = 24+16*j
            label(x+6, y, key, 8.1, MUTED)
            label(x+mid-6, y, value, 8.35, GREEN if j == 2 else INK, True, "right")
    for x in (.3, mid, edge-.3):
        line(x, 16, x, 80)
    line(mid, 3.2, mid, 12.8, RULE)
    for y in (32, 48, 64, 80):
        line(0, y, edge, y)
    for x in (mid/2, mid*1.5):
        line(x, 80, x, 94, GREEN, 1)
        line(x, 94, mid, 94, GREEN, 1)
        pdf.setFillColor(HexColor(GREEN))
        pdf.circle(x, HEIGHT-80, 1.7, stroke=0, fill=1)
    fill(mid-29, 86, 58, 16, GREEN)
    label(mid, 94, "Pond " + day["pond"], 9, WHITE, True, "center")

    # All 24 points and both occupancy strips use the same x coordinates.
    fill(start, 0, WIDTH-start, 16, INK)
    label(start+7, 8, "Dissolved oxygen (mg/L)", 8.8, WHITE, True)
    stamp = datetime.fromisoformat(day["day"])
    label(WIDTH-7, 8, f"{stamp.day} June {stamp.year}   ·   UTC+8", 8.3, WHITE, True, "right")
    x0, step = 268, 10.2
    x = lambda i: x0+i*step
    y = lambda v: 65-14*(v-5)
    for value in (5, 6, 7, 8):
        label(x0-10, y(value), str(value), 7.8, MUTED, False, "right")
        line(x0-step/2, y(value), x(23)+step/2, y(value))
    start_hour = min(hours["C14"])
    pdf.setDash(1.8, 1.5)
    line(x(start_hour), 19, x(start_hour), 69, RUST, .85)
    pdf.setDash()
    curve = day["oxygen"]
    pdf.setLineJoin(1)
    for i in range(1, 24):
        line(x(i-1), y(curve[i-1]), x(i), y(curve[i]), INK, 1.22)
    for i, value in enumerate(curve):
        focus = i == start_hour
        pdf.setFillColor(HexColor(RUST if focus else WHITE))
        pdf.setStrokeColor(HexColor(RUST if focus else INK))
        pdf.setLineWidth(.95)
        pdf.circle(x(i), HEIGHT-y(value), 2.15 if focus else 1.48, stroke=1, fill=1)
    for j, key in enumerate(("C06", "C14")):
        center = 76 + 11*j
        label(x0-9, center, key, 8, INK, True, "right")
        for i in range(24):
            fill(x(i)-4.58, center-4, 9.16, 8, GREEN if i in hours[key] else "#D9E2E6")
    for i in (0, 4, 8, 11, 15, 19, 23):
        label(x(i), 100, f"{i:02}", 8, RUST if i == start_hour else INK, True, "center")
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    draw()
