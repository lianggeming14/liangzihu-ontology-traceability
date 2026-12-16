"""Rebuild the single-page MetaSAM figure with native PDF drawing primitives.

Run python tools/draw_metasam.py with ReportLab, pypdf and the Arial and
Times New Roman TrueType families.  METASAM_FONTS can point to their folder.
The measurements are in a 1184 by 576 design grid, with the origin at top left.
No external image or raster rendering is needed to build the PDF.
"""
from math import cos, radians, sin
import os
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "pdf" / "MetaSAM.pdf"
W, H = 1184, 576
SCALE = 72 / 96
REG, BOLD, ROMAN, ITALIC = "Arial", "ArialBold", "TimesRoman", "TimesItalic"
INK, ORANGE, GREEN = "111927", "ed5d19", "1c7c49"
BLUE = ("e2efff", "d6e9ff")
YELLOW = ("fff2cf", "fff1cb", "fff0cc")
PEACH = ("ffe9d6", "ffd4b9")
SAGE = ("eaf6ea", "e0f2e1")
MINT = ("ecf8ec", "e9f5e9")
SILVER = ("f5f5f7", "f1f2f5")


def register_fonts():
    windir = Path(os.environ.get("WINDIR", "C:/Windows"))
    folder = Path(os.environ.get("METASAM_FONTS", windir / "Fonts"))
    for name, filename in [(REG, "arial.ttf"), (BOLD, "arialbd.ttf"),
                           (ROMAN, "times.ttf"), (ITALIC, "timesi.ttf")]:
        pdfmetrics.registerFont(TTFont(name, str(folder / filename), asciiReadable=False))


def rgb(hex_string):
    return HexColor("#" + hex_string)


def paint(c, path, fill, axis=None, edge=None, weight=1):
    """Clip a PDF axial shading to the vector contour, then stroke its edge."""
    c.saveState()
    if isinstance(fill, str):
        c.setFillColor(rgb(fill))
        c.drawPath(path, fill=1, stroke=0)
    elif fill:
        c.saveState()
        c.clipPath(path, fill=0, stroke=0)
        c.linearGradient(*axis, [rgb(col) for col in fill], extend=True)
        c.restoreState()
    if edge:
        c.setStrokeColor(rgb(edge))
        c.setLineWidth(weight)
        c.setLineJoin(1)
        c.drawPath(path, fill=0, stroke=1)
    c.restoreState()


def box(c, x, y, right, bottom, radius, fill, edge=None, weight=1):
    path = c.beginPath()
    if radius:
        path.roundRect(x, y, right - x, bottom - y, radius)
    else:
        path.rect(x, y, right - x, bottom - y)
    paint(c, path, fill, (x, y, x, bottom), edge, weight)


def polygon(c, points, color, axis=None, stroke=None, width=1):
    p = c.beginPath()
    p.moveTo(*points[0])
    for point in points[1:]:
        p.lineTo(*point)
    p.close()
    paint(c, p, color, axis, stroke, width)


def silhouette(c, start, curves, colors, y1, y2):
    p = c.beginPath()
    p.moveTo(*start)
    for curve in curves:
        p.curveTo(*curve)
    p.close()
    paint(c, p, colors, (0, y1, 0, y2))


def line(c, points, color=INK, width=1.5, dash=None, opacity=1):
    c.saveState()
    c.setStrokeColor(rgb(color))
    if opacity < 1:
        c.setStrokeAlpha(opacity)
    c.setLineCap(0)
    c.setLineJoin(0)
    c.setLineWidth(width)
    if dash:
        c.setDash(dash)
    p = c.beginPath()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    c.drawPath(p)
    c.restoreState()


def tip(c, x, y, color=INK, direction="right", length=9, half=4.5):
    dx, dy = {"right": (1, 0), "left": (-1, 0), "up": (0, -1)}[direction]
    bx, by = x - dx * length, y - dy * length
    polygon(c, [(x, y), (bx + dy * half, by - dx * half),
                (bx - dy * half, by + dx * half)], color)


def arrow(c, x1, x2, y, color=INK, dash=None):
    line(c, [(x1, y), (x2 - 8, y)], color, dash=dash)
    tip(c, x2, y, color)


def label(c, text, x, base, sx, sy, family=REG, color=INK, kern=(), stroke=0):
    """Position real text on a common baseline. Kern values are optical adjustments
    in design units before a specified character (zero-based index).
    """
    c.saveState()
    c.translate(x, base)
    c.scale(sx / sy, -1)
    c.setFillColor(rgb(color))
    run = c.beginText()
    run.setFont(family, sy)
    if stroke:
        c.setLineWidth(stroke)
        c.setLineJoin(1)
        c.setStrokeColor(rgb(color))
        run.setTextRenderMode(2)
    off, start = 0, 0
    for end, delta in kern:
        run.textOut(text[start:end])
        off += delta
        run.setTextOrigin(pdfmetrics.stringWidth(text[:end], family, sy) + off * sy / sx, 0)
        start = end
    run.textOut(text[start:])
    c.drawText(run)
    c.restoreState()


def framework(c):
    box(c, 0, 0, W, H, 0, "ffffff")
    box(c, 20.5, 31.5, 1171.5, 202.5, 12, ("ffffff", "f8fbff"), "bbc1cb")
    box(c, 20.5, 212, 1171.5, 396, 12, ("fffdfb", "fffaf6"), "f3dece")
    box(c, 20.5, 406, 1171.5, 570, 12, ("fdfefc", "f7fcf8"), "c7dfce")
    box(c, 499.5, 1.5, 692.5, 38.5, 6, ("f4f4f5", "e9eaee"), "a4a8b1")
    label(c, "MetaSAM", 532.96, 30, 28, 27.89, BOLD, "101726", stroke=.055)

    for num, top, cy, band, disk in [
        (1, 49.5, 66.5, ("e3eefc", "ddebfc"), ("285a94", "153863")),
        (2, 215, 231.5, ("fff0e4", "ffe9da"), ("ed6c25", "cb440b")),
        (3, 410, 426.5, ("e8f5e9", "e3f1e4"), ("608e5f", "3c653e")),
    ]:
        box(c, 29.5, top, 1163.5, top + 34, 6.7, band)
        p = c.beginPath()
        p.circle(50, cy, 15)
        paint(c, p, disk, (39.4, cy - 10.6, 60.6, cy + 10.6))
        label(c, str(num), 44.26, cy + 6.5, 20.62, 20.69, BOLD, "ffffff",
              stroke=.29 if num == 1 else .08)

    label(c, "Shared Frozen Backbone and Trainable Segmentation Path",
          76.03, 73, 17.205, 16.65, BOLD, "183d67",
          [(27, .81), (28, -1.84)], stroke=.052)
    label(c, "Episodic Meta-Training and Meta-Testing",
          75.91, 238, 16.81, 16.65, BOLD,
          kern=[(14, .91), (15, -2), (32, .92), (33, -2.23)], stroke=.042)
    label(c, "Fast Target-Domain Adaptation",
          76.99, 433, 16.81, 16.65, BOLD,
          kern=[(5, 1), (6, -2.3), (19, -.91)], stroke=.04)


def masks(c):
    # All three shapes have different outlines, including the two-lobed bases.
    silhouette(c, (933.25, 136.5), [
        (933.4, 133.6, 939.0, 132.9, 942.25, 130.4),
        (945.1, 128.2, 948.15, 122.2, 951.2, 121.9),
        (955.2, 121.3, 960.0, 123.0, 961.1, 126.0),
        (962.3, 129.4, 962.0, 134.6, 963.9, 136.4),
        (965.0, 137.5, 967.65, 137.3, 969.2, 139.2),
        (972.3, 142.6, 972.65, 145.1, 971.95, 150.8),
        (971.8, 152.6, 968.7, 155.1, 967.0, 157.3),
        (965.6, 158.5, 943.1, 158.55, 940.1, 158),
        (935.7, 157.2, 933.25, 152.75, 933.25, 148),
        (933.2, 144.2, 932.95, 139.8, 933.25, 136.5),
    ], ("8e929b", "888c95"), 122, 158)
    dark = ("5d6069", "565962")
    silhouette(c, (1073, 136), [
        (1073.3, 133.75, 1077.0, 130.1, 1080.9, 130.1),
        (1084.25, 129.9, 1088.25, 121.9, 1091, 121.85),
        (1094.45, 121.6, 1097.3, 121.25, 1100.45, 125.15),
        (1102.6, 127.8, 1101.5, 133.6, 1103.75, 136.05),
        (1105.25, 137.65, 1109.25, 136.55, 1112.1, 140.1),
        (1114.45, 142.5, 1114.1, 145.65, 1114.1, 149.25),
        (1114.1, 152.35, 1110.65, 157.15, 1107.0, 157),
        (1103.25, 157.45, 1100.05, 154.65, 1096.85, 154.8),
        (1093.9, 154.55, 1091.1, 154.85, 1088.7, 156.75),
        (1086.65, 158.35, 1083.3, 158.85, 1079.45, 158.1),
        (1074.3, 157.4, 1073.95, 152.8, 1074, 148),
        (1074.05, 145.3, 1072.65, 145.2, 1073.0, 143.0),
        (1073.2, 141.55, 1072.75, 137.9, 1073.0, 136),
    ], dark, 122, 158)
    silhouette(c, (1061.1, 493.6), [
        (1061.2, 488, 1063.9, 485.75, 1067.4, 485.45),
        (1071.8, 484.7, 1073.45, 483.9, 1076.1, 480.3),
        (1079, 476.25, 1086.0, 476.5, 1089.7, 480.65),
        (1092.5, 483.4, 1089.25, 485.5, 1093.15, 489.4),
        (1095.3, 492.6, 1100.8, 489.5, 1104.65, 492.9),
        (1107.2, 494.85, 1109.4, 499.2, 1108.9, 503.05),
        (1108.6, 508.3, 1104.5, 511.2, 1100.85, 511.25),
        (1096.8, 511.4, 1096.4, 508.6, 1091.2, 508.8),
        (1086.6, 508.9, 1082.3, 508.1, 1079.45, 510.55),
        (1076.35, 513.15, 1067.0, 513.4, 1064.75, 510.05),
        (1061.7, 506.5, 1064.45, 501.4, 1062.5, 499.1),
        (1060.7, 497.5, 1061.05, 496.35, 1061.1, 493.6),
    ], dark, 477, 513)


def frozen_emblem(c):
    cx, cy = 203, 157
    blue = "255e93"
    for degree in (30, 90, 150):
        dx, dy = 8.6 * cos(radians(degree)), 8.6 * sin(radians(degree))
        line(c, [(cx - dx, cy - dy), (cx + dx, cy + dy)], blue, 1.15)
    ring = []
    for i in range(0, 360, 30):
        radius = 4.95 if i % 60 == 0 else 3.28
        ring.append((cx + radius * sin(radians(i)), cy - radius * cos(radians(i))))
    polygon(c, ring, "639bd2", stroke=blue, width=1.42)
    p = c.beginPath()
    p.ellipse(201.07, 155.79, 3.86, 2.42)
    paint(c, p, blue)


def flame(c, dx):
    c.saveState()
    c.translate(dx, 0)
    silhouette(c, (573.28, 149.7), [
        (573.9, 155.7, 568.9, 157.35, 569.15, 162.95),
        (568.85, 165.4, 571.1, 167.18, 574, 167.18),
        (577.45, 167.2, 579.05, 164.9, 579.0, 161.4),
        (579.05, 157.75, 575.1, 153.1, 573.28, 149.7),
    ], ("ffa216", "f05a02"), 151, 166)
    silhouette(c, (574.35, 155.65), [
        (574.25, 159.15, 572.1, 160.9, 572.1, 163.7),
        (572.1, 165.35, 573.35, 167.3, 574.85, 167.35),
        (575.65, 166.25, 576.45, 164.25, 576.6, 162.25),
        (576.75, 159.85, 575.25, 157.6, 574.35, 155.65),
    ], ("ffe9a3", "fff7d4"), 156, 167)
    c.restoreState()


def pyramid(c):
    for x, y, width, dx, dy in [(427, 159.5, 57, 14, 17.5),
                                (432, 145.5, 44, 15, 16.5),
                                (437, 130.5, 34, 14, 15.5)]:
        end = x + width
        top = y - dy
        edge = "8cb7e1"
        polygon(c, [(x, y), (x + dx, top), (end + dx, top), (end, y)],
                ("d6edff", "9ec7f4"), (0, top, 0, y), edge, .86)
        polygon(c, [(end, y), (end + dx, top), (end + dx, top + 4.5),
                    (end, y + 4.5)], ("b3d5f9", "d1e9ff", "a0c9f4"),
                (0, top, 0, y + 4.5), edge, .92)
        box(c, x, y, end, y + 4.5, 0, ("aed2f6", "a2cbf6"), edge, .89)
    line(c, [(447, 125.7), (465, 110), (489, 110), (489, 128.5)],
         "96bfe3", 1.15, opacity=.36)
    line(c, [(465, 110), (465, 126), (489, 126)], "96bfe3", 1.05, opacity=.36)


def stack(c, positions, width, height, fill, edge):
    for x, y in positions:
        box(c, x, y, x + width, y + height, 0, fill, edge)


def backbone(c):
    box(c, 157.5, 99.5, 313.5, 170.5, 6.1,
        ("d4e8ff", "c7e1ff", "c9e1ff"), "36618f")
    box(c, 353.5, 101.5, 511.5, 170.5, 6, ("e9f3ff", "dcedff"), "789ac0")
    box(c, 551.8, 103.2, 677.6, 173.5, 6.2, YELLOW, "706047")
    box(c, 719.5, 103.2, 865.5, 173.5, 6.2, YELLOW, "706047")
    box(c, 905.5, 114.5, 1000, 166, 5.5, SILVER, "a4aab4")
    box(c, 1050, 114.5, 1134, 166, 5.5, SILVER, "a4aab4")

    for x1, x2, y in [(126, 157, 129), (313.5, 353, 129), (511.5, 552, 132),
                      (677.6, 719, 132), (865.5, 905, 132)]:
        arrow(c, x1, x2, y)
    line(c, [(1011, 140), (1042, 140)], dash=[5, 4])
    tip(c, 1001, 140, direction="left", length=8.5, half=4.25)
    tip(c, 1049, 140, length=8.5, half=4.25)

    label(c, "Input Image", 48, 132, 13.34, 13.52, stroke=.038)
    label(c, "Frozen SAM", 193.9, 123, 14.8, 15.38, color="182235")
    label(c, "Image Encoder", 184.85, 141, 14.81, 15.38, color="182235")
    frozen_emblem(c)
    box(c, 223, 149.9, 284.5, 167.3, 3, "e8f0ff")
    label(c, "FROZEN", 230.65, 163, 11.3, 11.34, BOLD, "2e4bb0")

    label(c, "Feature", 370.24, 130, 13.32, 13.73)
    label(c, "Pyramid", 368.63, 149, 13.36, 13.73)
    pyramid(c)
    label(c, "Adapter", 589.45, 125, 14.61, 15.4)
    label(c, "Modules", 587.47, 144, 14.63, 15.4)
    label(c, "Segmentation", 747.45, 125, 14.62, 15.4)
    label(c, "Decoder", 764.98, 144, 14.62, 15.4)
    for dx, left, right in [(0, 588, 662), (176.6, 765, 840)]:
        box(c, left, 151, right, 169, 3.5, "fed4b4")
        flame(c, dx)
        label(c, "TRAINABLE", (left + right) / 2 - 30.56, 164, 10.61, 11.32,
              BOLD, "9a3d1a")
    label(c, "Predicted Mask", 906.05, 107, 13.39, 13.65)
    label(c, "Ground Truth", 1052.78, 107, 13.34, 13.65, kern=[(8, -.57)])

    line(c, [(235, 192), (235, 178)], ORANGE, dash=[5, 4])
    tip(c, 235, 171.5, ORANGE, "up", 8.5, 4.25)
    line(c, [(236, 195), (295, 195)], ORANGE, dash=[5, 4])
    line(c, [(583, 195), (463, 195)], ORANGE, dash=[5, 4])
    line(c, [(582, 200), (582, 259)], ORANGE, dash=[5, 4])
    label(c, "Shared Initialization theta", 306.2, 199, 13.1, 13.52,
          REG, "df5d21", stroke=.105)


def loss_equation(c):
    box(c, 926, 262.5, 1155.7, 293.5, 5.5, PEACH, "f4bc96", 1.05)
    brown = "321c0e"
    label(c, "L", 937.15, 283, 15.85, 16.35, ITALIC, brown, stroke=.14)
    label(c, "total", 947.1, 286, 11.8, 12.65, ROMAN, brown, stroke=.14)
    label(c, "=", 976.1, 283.04, 15.8, 15.28, ROMAN, brown, stroke=.25)
    label(c, "L", 992.15, 283, 15.85, 16.35, ITALIC, brown, stroke=.14)
    label(c, "meta-train", 1002.25, 286, 11.76, 12.65, ROMAN, brown, stroke=.14)
    label(c, "+", 1058.09, 283, 15.85, 16.35, ROMAN, brown, stroke=.16)
    label(c, "λL", 1075.12, 283, 16.19, 16.25, ITALIC, brown, stroke=.132)
    label(c, "meta-test", 1095.2, 286, 11.76, 12.65, ROMAN, brown, stroke=.14)


def episodic_training(c):
    box(c, 49.85, 256.18, 214.6, 309.75, 6.25, ("ffe8e8", "fbe6e5"), "d49294")
    box(c, 49.85, 320.83, 214.6, 374.33, 6.25, MINT, "a2c4a6")
    label(c, "Meta-Train Domains", 72.67, 275, 13.3, 13.67, kern=[(6, -.52)])
    label(c, "Meta-Test Domains", 75.4, 340, 13.3, 13.67, kern=[(6, -1.48)])
    for y, width, fill, edge in [(282.5, 28, ("f8c8c8", "ecadac"), "c58c8d"),
                                 (346.5, 27.53, ("c9e8b7", "b6dfa4"), "8fb786")]:
        stack(c, [(96.5, y), (101.5, y + 2), (106.5, y + 4.1), (111.5, y + 6.42)],
              width, 17.37, fill, edge)

    for row in range(2):
        y = 262.3 + 65 * row
        box(c, 249.5, y, 366.5, y + 37, 5, BLUE, "5c80a6")
        label(c, "Feature Pyramid", 262.69, 285 + 65 * row, 12.31, 12.76, stroke=.042)
        y = 261.8 + 64.4 * row
        box(c, 400.7, y, 492.7, y + 40, 5.2, YELLOW, "776247")
        label(c, "Adapter", 422.77, 279 + 64 * row, 13.56, 14.62)
        label(c, "Modules", 421.06, 295 + 64 * row, 13.54, 14.62)
        y = 259.8 + 66 * row
        box(c, 527, y, 655, y + 42, 5.2, YELLOW, "776247")
        label(c, "Segmentation", 550.18, 277 + 66 * row, 13.3, 13.65)
        label(c, "Decoder", 566.17, 294 + 66 * row, 13.31, 13.65)
        y = 261.7 + 65.83 * row
        box(c, 686, y, 806, y + 39, 5.3, PEACH, "ce7c55", 1.11)

        ym = 281.5 + 65 * row
        arrow(c, 214.85, 250, ym)
        arrow(c, 366.65, 401, ym)
        arrow(c, 492.9, 527, ym - .5 * row)
        arrow(c, 655, 686, ym + row)

    label(c, "Meta-Train Loss", 698.47, 287, 13.3, 13.65, kern=[(6, -.58)])
    label(c, "Meta-Test Loss", 701.11, 353, 13.3, 13.65, kern=[(6, -1.5)])
    box(c, 855.5, 296.5, 967, 337.5, 5, PEACH, "a66045")
    label(c, "Outer-Loop", 874.47, 314, 13.5, 14.06, BOLD, stroke=.156)
    label(c, "Update", 888.12, 330, 13.53, 14.06, BOLD, stroke=.153)
    for y1, y2 in [(281.5, 310.5), (347.5, 324.5)]:
        line(c, [(806, y1), (827.5, y1), (827.5, y2), (847, y2)], ORANGE)
        tip(c, 855, y2, ORANGE)
    loss_equation(c)
    line(c, [(968, 318.5), (1009, 318.5)], ORANGE, dash=[5, 4])
    line(c, [(1013, 318.5), (1013, 301)], ORANGE, dash=[5, 4])
    tip(c, 1013, 294.75, ORANGE, "up", 8.5, 4.25)
    line(c, [(446.5, 383), (446.5, 375)], ORANGE, dash=[5, 4])
    tip(c, 446.5, 368.4, ORANGE, "up", 8.5, 4.25)
    line(c, [(446, 387.5), (685, 387.5)], ORANGE, dash=[5, 4])
    line(c, [(910, 387.5), (818, 387.5)], ORANGE, dash=[5, 4])
    line(c, [(911.5, 385), (911.5, 344)], ORANGE, dash=[5, 4])
    tip(c, 911.5, 338.1, ORANGE, "up")
    label(c, "Outer-Loop Update", 699.91, 391, 12, 12.76,
          REG, "dd581e", stroke=.142)


def target_adaptation(c):
    box(c, 53, 461.45, 203.5, 505, 5.9, ("fee8d9", "ffe4d3"), "cc9a7e")
    box(c, 248.5, 458.7, 394, 508.4, 5.8, SAGE, "7fa98a")
    box(c, 446, 464, 598.7, 498, 5.3, MINT, "90b99b")
    box(c, 641, 460, 800.25, 505, 5.6, SAGE, "86b295")
    box(c, 842.35, 461.35, 990.25, 505.65, 6, BLUE, "6384a6")
    box(c, 1033, 471.8, 1136.8, 519.8, 5, SILVER, "a4aab4")
    label(c, "Shared Initialization", 71.62, 480, 12.99, 13.48, stroke=.059)
    label(c, "theta", 112.58, 496, 12.97, 13.44, BOLD)
    label(c, "Support Set", 290.46, 474, 11.65, 12.67, stroke=.09)
    stack(c, [(300.5, 480.5), (307, 482.6), (313.5, 485), (319.85, 487.5)],
          28.8, 17, ("a5ddae", "70bd8a"), "68a57a")
    label(c, "K Lightweight Steps", 470.56, 485, 11.68, 12.67, stroke=.084)
    label(c, "Adapted Parameters", 667.51, 479, 11.6, 12.82, stroke=.084)
    label(c, "theta_tar", 697.69, 493, 11.62, 12.67, stroke=.101)
    label(c, "Target Prediction", 872.03, 486, 11.79, 12.69,
          kern=[(1, -1.13)], stroke=.087)
    label(c, "Target Prediction", 1032.88, 466, 13.3, 13.65, kern=[(1, -1.42)])

    arrow(c, 204, 248, 483.5, GREEN, [5, 4])
    for x1, x2 in [(394, 446), (599, 641), (800.6, 842), (990.6, 1032)]:
        arrow(c, x1, x2, 483.5, GREEN)
    dash = [5, 4]
    line(c, [(720.5, 505.5), (720.5, 523.5), (681, 523.5)], GREEN, dash=dash)
    line(c, [(520.5, 520.5), (520.5, 523.5), (566, 523.5)], GREEN, dash=dash)
    line(c, [(520.5, 516.5), (520.5, 503.5)], GREEN, dash=dash)
    tip(c, 520.5, 498.7, GREEN, "up", 8.3, 4.15)
    label(c, "Inner-Loop Update", 573.53, 527, 11.32, 11.14,
          REG, "217848", stroke=.102)

    line(c, [(1085.5, 521), (1085.5, 542.5)], GREEN, dash=dash)
    line(c, [(130, 542.5), (1080, 542.5)], GREEN, dash=dash)
    line(c, [(127.5, 541), (127.5, 510)], GREEN, dash=dash)
    tip(c, 127.5, 506.2, GREEN, "up", 8.4, 4.2)
    label(c, "Fast Target-Domain Adaptation", 497.25, 559, 13.32, 13.94,
          BOLD, "297a4e", [(6, -1.08), (19, -.7)])


def validate(path):
    pdf = PdfReader(path)
    assert len(pdf.pages) == 1
    page = pdf.pages[0]
    assert (page.mediabox.width, page.mediabox.height) == (W * SCALE, H * SCALE)
    assert len(page.images) == 0
    assert not page["/Resources"].get("/XObject")
    fonts = page["/Resources"]["/Font"].get_object()
    assert len(fonts) == 4
    for font in fonts.values():
        resource = font.get_object()
        assert "/FontFile2" in resource["/FontDescriptor"]
        assert "/ToUnicode" in resource
    text = " ".join(page.extract_text().split())
    for phrase in ("MetaSAM", "Shared Frozen Backbone", "Episodic Meta-Training",
                   "Shared Initialization theta", "K Lightweight Steps", "theta_tar",
                   "Inner-Loop Update", "λL", "meta-train", "meta-test"):
        assert phrase in text, (phrase, text)
    assert text.count("Fast Target-Domain Adaptation") == 2
    assert text.count("Target Prediction") == 2


def main():
    register_fonts()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(str(OUT), pagesize=(W * SCALE, H * SCALE), pageCompression=1,
               invariant=True, pdfVersion=(1, 4), initialFontName=REG)
    c.setTitle("MetaSAM")
    c.setAuthor("")
    c.setCreator("MetaSAM vector diagram")
    c.setSubject("Episodic meta-training, meta-testing and fast target-domain adaptation")
    c.translate(0, H * SCALE)
    c.scale(SCALE, -SCALE)
    framework(c)
    backbone(c)
    episodic_training(c)
    target_adaptation(c)
    masks(c)
    c.showPage()
    c.save()
    validate(OUT)
    print(f"Created {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
