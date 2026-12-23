"""Draw the allocation and citation example as a single vector PDF."""
from decimal import Decimal
import json
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from figure2 import fonts, INK, GREEN, RUST, RULE, MUTED, LIGHT, WHITE, PALE


HERE = Path(__file__).resolve().parent
W, H = 510, 160
HOT = "#FCEBE2"


def example():
    html = (HERE / "demo.html").read_text(encoding="utf8")
    data = json.loads(html.split('id="evidence">')[1].split("</script>")[0])
    sales = data["sales"]
    ids = ["SALE000001", "SALE000002"]
    shares = [sales[key]["groups"]["C13"] for key in ids]
    selected = shares[0]
    assert {s["harvest"] for s in shares} == {"HAR000013"}
    assert all(sum(Decimal(row[-1]) for row in s["parts"]) == Decimal(s["kg"])
               and len(s["parts"]) == 2 for s in shares)
    groups = sales[ids[0]]["groups"]
    day = selected["at"][:10]
    assert groups["C03"]["pond"] == selected["pond"] == "P02"
    assert groups["C03"]["start"] != selected["start"]
    assert groups["C14"]["pond"] == "P03" and groups["C14"]["kg"] == selected["kg"]
    series = data["water"][day + selected["pond"]]
    other = data["water"][day + groups["C14"]["pond"]]
    assert len(series) == len(other) == 14 and series != other
    assert other[8] == ["O3_257_08", "6.01", 23697]
    assert series[8] == ["O2_257_08", "6.01", 14937]
    return list(zip(ids, shares)), day, series, other[8]


def draw():
    invoices, day, series, wrong = example()
    share = invoices[0][1]
    fonts()
    pdf = Canvas(str(HERE/"figure3.pdf"), pagesize=(W, H), invariant=1,
                 initialFontName="Regular", initialFontSize=8)
    pdf.setTitle("")
    pdf.setAuthor("")
    pdf.setCreator("")
    pdf.setLineCap(1)
    pdf.setLineJoin(1)

    def text(x, y, value, size=8, color=INK, bold=False, align="left"):
        pdf.setFont("Bold" if bold else "Regular", size)
        pdf.setFillColor(HexColor(color))
        method = {"left":pdf.drawString, "mid":pdf.drawCentredString, "right":pdf.drawRightString}
        method[align](x, H-y-size*.345, value)

    def rect(x,y,w,h,color):
        pdf.setFillColor(HexColor(color))
        pdf.rect(x,H-y-h,w,h,fill=1,stroke=0)

    def link(points, color=RULE, width=.5, filled=False):
        pdf.setLineWidth(width)
        pdf.setStrokeColor(HexColor(color))
        pdf.setFillColor(HexColor(color))
        path = pdf.beginPath()
        path.moveTo(points[0][0], H-points[0][1])
        for x,y in points[1:]:
            path.lineTo(x,H-y)
        if filled:
            path.close()
        pdf.drawPath(path,fill=int(filled),stroke=int(not filled))

    def dot(x,y,r,color):
        pdf.setFillColor(HexColor(color))
        pdf.circle(x,H-y,r,stroke=0,fill=1)

    def result(x,y,ok):
        if ok:
            link([(x-2.3,y),(x-.55,y+1.76),(x+2.6,y-2.05)],GREEN,1.14)
        else:
            dot(x,y,4.15,RUST)
            for d in [-1,1]:
                link([(x-1.42,y+d*1.42),(x+1.42,y-d*1.42)],WHITE,.99)

    left, right = 212, 235
    def connector(y, color):
        dot(left,y,1.65,color)
        link([(left,y),(right-3,y)],color,1.12)
        link([(right-5.6,y-2.95),(right-.3,y),(right-5.6,y+2.95)],color,filled=True)

    # The highlighted invoice consists of two grade allocations.
    rect(0,0,left,14,INK)
    rect(0,14,left,24,PALE)
    rect(0,14,2.2,24,GREEN)
    for x,label,align in ((6,"(a)  Sale","left"),(77,"Allocation","left"),
                          (150,"Grade","mid"),(205,"kg","right")):
        text(x,7,label,8.3,WHITE,True,align)
    for j,(key,group) in enumerate(invoices):
        color = GREEN if j==0 else INK
        text(6,26+24*j,key,8.3,color,True)
        for i,(ident,_,grade,kg) in enumerate(group["parts"]):
            y = 20+j*24+i*12
            text(77,y,ident,8.1)
            text(150,y,grade,8,align="mid")
            text(205,y,kg,8.2,color,True,"right")
    for y in (26,38,50,62):
        link([(71 if y in (26,50) else 0,y),(left,y)])
    for x in (71,129,171):
        link([(x,14),(x,62)])

    # Each row is one controlled condition. Column order matches the caption.
    rect(0,68,left,14,INK)
    cols = [(98,"Trace"),(131,"Record"),(165,"Plot"),(196,"Dates")]
    text(6,75,"(b)  Change",8.3,WHITE,True)
    for x,label in cols:
        text(x,75,label,8.1,WHITE,True,"mid")
    cases = [("None",None),("C03 water",None),("C03 water + dates","Dates"),
             ("C03 harvest ID","Trace"),("C14 citation","Record"),("C14 curve","Plot")]
    for i,(change,failed) in enumerate(cases):
        y = 88.5+13*i
        focus = failed=="Record"
        rect(0,y-6.5,left,13,HOT if focus else (LIGHT if i%2 else WHITE))
        if focus:
            rect(0,y-6.5,2.2,13,RUST)
        text(6,y,change,8.1,RUST if focus else INK,focus)
        for x,name in cols:
            result(x,y,name!=failed)
    link([(81,82),(81,H-.3)])
    link([(0,H-.3),(left,H-.3)])

    # A single pond-day panel and the incorrect and expected citations at the cursor.
    rect(right,0,W-right,14,INK)
    text(right+7,7,share["harvest"],8.4,WHITE,True)
    text(W-7,7,"C13    /    P02     ·     "+day,8.4,WHITE,True,"right")
    rect(right,14,W-right,24,PALE)
    text(right+7,26,invoices[0][0],9,GREEN,True)
    text(W-8,25.5,share["kg"]+" kg",12,GREEN,True,"right")
    connector(26,GREEN)
    text(right+7,47,"Dissolved oxygen (mg/L)",8.2,INK,True)
    text(W-7,47,"08:00     "+series[8][1]+" mg/L",9,GREEN,True,"right")

    def X(i):
        return right+24+i*(W-right-34)/13
    def Y(v):
        return 113-18*(v-5)
    for value in (5,6,7,8):
        text(right+15,Y(value),str(value),7.5,MUTED,align="right")
        link([(X(0)-4,Y(value)),(X(13)+4,Y(value))],RULE,.45)
    points = [(X(i),Y(float(s[1]))) for i,s in enumerate(series)]
    link([*points,(X(13),Y(5)),(X(0),Y(5))],"#EAF6F3",filled=True)
    for value in (6,7):
        link([(X(0),Y(value)),(X(13),Y(value))],RULE,.35)
    pdf.setDash(1.4,2.0)
    link([(X(8),56),(X(8),115)],GREEN,.8)
    pdf.setDash()
    link(points,GREEN,1.48)
    for i,(x,y) in enumerate(points):
        if i==8:
            dot(x,y,4.2,WHITE)
            dot(x,y,3.25,GREEN)
        else:
            dot(x,y,2.05,GREEN)
            dot(x,y,1.08,WHITE)
        if i%2==0 or i==13:
            text(x,121,f"{i:02d}",7.8,GREEN if i==8 else MUTED,i==8,"mid")
    for i,(title,pond,obs,color,fill) in enumerate(
            [("Cited","P03",wrong,RUST,HOT), ("Expected","P02",series[8],GREEN,PALE)]):
        y=136.5+i*15.5
        rect(right,y-7.5,W-right,15,fill)
        result(right+9,y,i==1)
        text(right+18,y,title,8.1,color,True)
        text(right+89,y,pond,8.2,color,True,"mid")
        text(right+153,y,obs[0],8.3,color,True,"mid")
        text(W-7,y,f"Row {obs[2]:,}",8.1,color,False,"right")
    # Route the lower row to the conflicting observation.
    dot(left,140.5,1.65,RUST)
    link([(left,140.5),(223,140.5),(223,136.5),(right-3,136.5)],RUST,1.12)
    link([(right-5.6,133.55),(right-.3,136.5),(right-5.6,139.45)],RUST,filled=True)
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    draw()
