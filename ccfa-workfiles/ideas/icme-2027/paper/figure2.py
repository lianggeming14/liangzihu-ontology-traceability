"""Render Figure 2 from the selected sale, source series and component keys.

The switch matrix and its marked cell are computed from the offline replay.
The two photographs illustrate the setting only. No identifiers or readings
are extracted from them. The four audit stages remain native PDF graphics.
"""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path

import fitz
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


HERE = Path(__file__).resolve().parent
CONTEXT = 84
WIDTH, HEIGHT = 510 + CONTEXT, 166
INK, GREEN, RUST = "#193544", "#006E66", "#B5431D"
RULE, MUTED, LIGHT = "#C5D3D6", "#435C67", "#F1F6F7"
WHITE, PALE = "#FFFFFF", "#E2F2EF"


WARM, COOL, TINT = "#FBE9DD", "#CDEAE5", "#E4ECEF"


def data():
    demo = (HERE/"demo.html").read_text(encoding="utf8")
    ledger = json.loads(demo.split('id="evidence">')[1].split("</script>")[0])
    rows = []
    for sale, record in ledger["sales"].items():
        for cohort, g in record["groups"].items():
            key = g["at"][:10]+g["pond"]
            obs = ledger["water"][key]
            if key == "2025-09-15P02":
                trace = sale, g["harvest"], cohort, g["stay"]
                panel = tuple((i, n) for i, _, n in obs), 8
                rows.append(((g["start"], g["end"], g["at"]), trace, panel))
    rows.sort(key=lambda row: (row[0], row[1][2], row[1][0]))
    series = [float(v) for _, v, _ in ledger["water"]["2025-09-15P02"]]
    old, new = rows[0], rows[4]
    same = [[None if i == j else a[0] == b[0] for j,b in enumerate(rows)]
            for i,a in enumerate(rows)]
    if not (len(rows) == 6 and len({r[2] for r in rows}) == 1 and
            len(series) == 14 and series[8] == 6.01 and
            all(5 <= v <= 7.5 for v in series) and
            old[1][:3] == ("SALE000001", "HAR000003", "C03") and
            new[1][:3] == ("SALE000001", "HAR000013", "C13") and
            [a[0][0] for a in rows] == ["2025-01-10"]*4+["2025-06-15"]*2 and
            old[0][1:] == new[0][1:] and old[1] != new[1] and
            sum(v is False for row in same for v in row) == 16):
        raise ValueError("Verify the source, destination and the two entry groups")
    return same, series


def fonts():
    # Store only embedded glyph subsets, never distribute standalone font files.
    choices = [
        (Path(os.environ.get("ARIAL_DIR", ".")), "arial.ttf", "arialbd.ttf"),
        (Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts", "arial.ttf", "arialbd.ttf"),
        (Path("/System/Library/Fonts/Supplemental"), "Arial.ttf", "Arial Bold.ttf"),
        (Path("/usr/share/fonts/truetype/msttcorefonts"), "Arial.ttf", "Arial_Bold.ttf"),
    ]
    for folder, regular, bold in choices:
        if (folder/regular).is_file() and (folder/bold).is_file():
            pdfmetrics.registerFont(TTFont("Regular", str(folder/regular)))
            pdfmetrics.registerFont(TTFont("Bold", str(folder/bold)))
            return
    raise RuntimeError("Install Arial or point ARIAL_DIR to arial.ttf and arialbd.ttf")


def field_photos(paths):
    """Use supplied photographs or the two print resources in the last PDF."""
    if paths:
        # Optimize a separate PDF at the column's print size before layout.
        # Both first and subsequent builds use the same embedded dimensions.
        source = BytesIO()
        page = Canvas(source, pagesize=(77, HEIGHT), invariant=1)
        for path, top in zip(paths, (25, 98)):
            photo = ImageReader(str(path))
            w, h = photo.getSize()
            page.drawImage(photo, 0, HEIGHT-top-77*h/w, width=77, height=77*h/w)
        page.save()
        doc = fitz.open(stream=source.getvalue(), filetype="pdf")
    else:
        doc = fitz.open(HERE / "figure2.pdf")
    with doc:
        if paths:
            doc.rewrite_images(dpi_threshold=650, dpi_target=375, quality=93)
        panels = sorted(doc[0].get_image_info(xrefs=True), key=lambda im: im["bbox"][1])
        if len(panels) != 2:
            raise ValueError("Supply --photos POND ANALYZERS for the initial build")
        return [ImageReader(BytesIO(doc.extract_image(im["xref"])["image"])) for im in panels]


def draw(photos=None):
    same, series = data()
    fonts()
    resources = field_photos(photos)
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

    def centered(x,y,txt,size=8,color=INK,bold=False):
        label(x,y,txt,size,color,bold,"center")

    def polygon(points, color):
        path = pdf.beginPath()
        path.moveTo(points[0][0],HEIGHT-points[0][1])
        for x,y in points[1:]:
            path.lineTo(x,HEIGHT-y)
        path.close()
        pdf.setFillColor(HexColor(color))
        pdf.drawPath(path,stroke=0,fill=1)

    def down(x,y1,y2):
        line(x,y1,x,y2-2,MUTED,.8)
        polygon([(x-2.1,y2-3.4),(x+2.1,y2-3.4),(x,y2)],MUTED)

    def chip(x,y,w,txt,bg=LIGHT,fg=INK):
        fill(x-w/2,y-7.1,w,14.2,bg)
        centered(x,y,txt,8.2,fg,True)

    def decision(x,y,keep):
        if keep:
            line(x-3.2,y,x-1,y+2.2,GREEN,1.45)
            line(x-1,y+2.2,x+3.4,y-2.5,GREEN,1.45)
        else:
            line(x-2.4,y-2.4,x+2.4,y+2.4,RUST,1.4)
            line(x-2.4,y+2.4,x+2.4,y-2.4,RUST,1.4)

    # A separate, unnumbered context column keeps photographs outside the data flow.
    fill(0, 0, 77, 19, TINT)
    centered(38.5, 9.5, "Farm setting", 9.1, INK, True)
    for photo, top, name in zip(resources, (25, 98), ("Ponds", "Water analyzers")):
        w, h = photo.getSize()
        height = 77 * h / w
        pdf.drawImage(photo, 0, HEIGHT-top-height, width=77, height=height)
        centered(38.5, top+height+7.8, name, 8.3, MUTED)
    pdf.translate(CONTEXT, 0)
    # Follow a switch across four stages. Vertical rules separate the units.
    pdf.setLineJoin(1)
    sections = [(0,116,"Bind evidence"),(116,242,"Compare keys"),
                (242,373,"Test a reuse rule"),(373,510,"Replay the pair")]
    for k,(left,right,title) in enumerate(sections):
        polygon([(left,0),(right-5,0),(right,9.5),(right-5,19),
                 (left,19),(left+(5 if k else 0),9.5)], INK if k%2==0 else "#285465")
        centered((left+right)/2,9.5,str(k+1)+"   "+title,9.1,WHITE,True)
        if left:
            line(left,25,left,164)
    # Two allocation paths lead to the same pond and different stays.
    chip(57,34,58,"Sale S1",TINT)
    for x in (28,86):
        line(57,41,57,47,MUTED,.8)
        line(x,47,57,47,MUTED,.8)
        down(x,47,55)
    for x,c,h,start,col,bg in [(28,"C03","3","10 Jan",RUST,WARM),
                               (86,"C13","13","15 Jun",GREEN,PALE)]:
        fill(x-25,55,50,47,bg)
        centered(x,63,"Catch "+h,7.9,MUTED)
        centered(x,78,c,9.4,col,True)
        centered(x,93,start,8.3,col,True)
        line(x,102,x,109,MUTED,.8)
        line(x,109,57,109,MUTED,.8)
    down(57,109,116)
    chip(57,123,95,"P02  ·  15 Sep",TINT)
    down(57,130,141)
    chip(57,148,95,"14 samples",INK,WHITE)

    # Individual curve points come directly from the chosen ledger series.
    centered(179,32,"C03  to  C13    /    08:00",8.4,INK,True)
    xx = lambda i: 128+i*7.86
    yy = lambda v: 80-15.5*(v-5)
    for v in (5,6,7):
        line(xx(0),yy(v),xx(13),yy(v),TINT,.6)
    for i in range(1,14):
        line(xx(i-1),yy(series[i-1]),xx(i),yy(series[i]),GREEN,1.2)
    pdf.setDash(1.7,1.2)
    line(xx(8),45,xx(8),81,MUTED,.7)
    pdf.setDash()
    for i,v in enumerate(series):
        pdf.setFillColor(HexColor(INK if i==8 else WHITE))
        pdf.setStrokeColor(HexColor(INK if i==8 else GREEN))
        pdf.setLineWidth(.85)
        pdf.circle(xx(i),HEIGHT-yy(v),2.55 if i==8 else 1.38,stroke=1,fill=1)
    label(129,47,"6.01 mg/L",8.15,INK,True)
    line(169,48,xx(8)-2,yy(series[8])-2,INK,.6)
    for i in (0,8,13):
        centered(xx(i),86,f"{i:02}",7.3,MUTED)
    for j,(what,status) in enumerate([("Water panel","Keep"),("Dates","Refresh"),
                                       ("Trace bar","Refresh")]):
        y = 106+20*j
        line(125,y-10,233,y-10)
        label(127,y,what,8.1)
        label(231,y,status,8.1,GREEN if not j else RUST,True,"right")
    line(125,156,233,156)

    # Rows and columns both run over the six local shares, grouped by entry.
    centered(307.5,32,"One panel, six shares",8.5,INK,True)
    x0,y0,step = 279,53,12
    for i in range(6):
        for j in range(6):
            x,y = x0+step*j,y0+step*i
            valid=same[i][j]
            if valid is None:
                fill(x+.5,y+.5,11,11,LIGHT)
                line(x+3,y+3,x+9,y+9,RULE,.85)
            else:
                fill(x+.5,y+.5,11,11,COOL if valid else WARM)
                decision(x+6,y+6,valid)
    for i,n,name in ((0,4,"Jan"),(4,2,"Jun")):
        centered(x0+(i+n/2)*step,45,name,7.9,INK,True)
        label(274,y0+(i+n/2)*step,name,7.9,INK,True,"right")
    for j in (0,4,6):
        line(x0+j*step,y0,x0+j*step,y0+6*step,MUTED,.55)
        line(x0,y0+j*step,x0+6*step,y0+j*step,MUTED,.55)
    pdf.setLineWidth(1.5)
    pdf.setStrokeColor(HexColor(INK))
    pdf.rect(x0+4*step,HEIGHT-y0-step,step,step,stroke=1,fill=0)
    for y,valid,txt in [(138,True,"14   Keep both"),(153,False,"16   Update dates")]:
        decision(264,y,valid)
        label(274,y,txt,8.15,GREEN if valid else RUST,True)

    # One highlighted source/target pair. Only the entry date changes.
    centered(442,32,"Target   S1 / C13",8.6,INK,True)
    for top,copied,entry,ok in [(45,"Copy panel","15 Jun",True),
                                 (106,"Copy panel + dates","10 Jan",False)]:
        bg,col=(PALE,GREEN) if ok else (WARM,RUST)
        fill(382,top,126,51,bg)
        label(388,top+9,copied,8.3,INK,True)
        label(388,top+25,"08:00",8,MUTED)
        label(502,top+25,"6.01 mg/L",8.3,INK,True,"right")
        label(388,top+41,"Entry",8,MUTED)
        label(486,top+41,entry,8.4,col,True,"right")
        decision(498,top+41,ok)
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos", nargs=2, type=Path, metavar=("POND", "ANALYZERS"))
    draw(parser.parse_args().photos)
