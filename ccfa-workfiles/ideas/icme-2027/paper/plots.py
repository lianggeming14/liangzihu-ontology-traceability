"""Rebuild the paper plots and the separate CAD example with Matplotlib."""
import gzip
import json
import os
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
os.environ["MPLCONFIGDIR"] = str(ROOT / ".runtime" / "icme-plot-cache")
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, Patch
import numpy as np

PLATFORM = ROOT / "ontology-platform"
CSV = PLATFORM / "docs/fish/ontology-review/data/details"
INK, GREEN, RUST, GRID = "#163345", "#006960", "#b63e13", "#d4dde2"
mpl.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"],
    "font.size": 8, "font.weight": "bold", "axes.labelweight": "bold",
    "axes.labelsize": 8.5, "text.color": INK, "axes.labelcolor": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": INK,
    "axes.linewidth": .6, "pdf.fonttype": 42, "path.simplify": False,
    "axes.spines.right": False, "axes.spines.top": False,
    "legend.frameon": False, "lines.solid_capstyle": "round",
})


def save(fig, name):
    fig.savefig(HERE / name, metadata={"Creator": None, "Producer": None,
                                     "CreationDate": None, "ModDate": None})
    plt.close(fig)


def rows(table):
    for f in sorted((CSV / ("csv_" + table)).glob("*.json.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as stream:
            for row in json.load(stream)["instances"]:
                yield {p["field"]: p["value"] for p in row["properties"]}


# Keep the separately published CAD example in its original typeface.
PAPER_TYPE = {"font.family": "Arial", "font.weight": "normal"}


def check_arial():
    for weight in ("normal", "bold"):
        face = font_manager.FontProperties(family="Arial", weight=weight)
        font_manager.findfont(face, fallback_to_default=False)


@mpl.rc_context(PAPER_TYPE)
def water():
    """Plot the two curves and derive all four reuse decisions from the offline replay."""
    check_arial()
    page = (HERE / "demo.html").read_text(encoding="utf8")
    data = json.loads(page.split('id="evidence">')[1].split('</script>')[0])
    hour = 8
    groups = {"P02": ("C03", "C13"), "P03": ("C05", "C14")}
    hours = range(14)
    samples = {p: [(float(v), ident) for ident, v, _ in data["water"]["2025-09-15"+p]]
               for p in groups}
    assert all(len(seq) == len(hours) for seq in samples.values())
    for c in ("C13", "C14"):
        share = data["sales"]["SALE000001"]["groups"][c]
        assert share["kg"] == "92.410" and c in groups[share["pond"]]
    assert samples["P02"][hour][1] != samples["P03"][hour][1]

    def bindings(sale, cohort):
        share = data["sales"][f"SALE{sale:06}"]["groups"][cohort]
        pond = share["pond"]
        assert cohort in groups[pond]
        assert share["at"] == "2025-09-15T14:00" and samples[pond][hour][0] == 6.01
        series = data["water"][share["at"][:10]+pond]
        panel = tuple((ident, row) for ident, _, row in series), hour
        dates = share["start"], share["end"], share["at"]
        trace = sale, share["harvest"], cohort, share["stay"]
        return pond, panel, dates, trace

    _, panel, dates, trace = bindings(1, "C13")
    matrix = []
    for sale, cohort in [(2, "C13"), (1, "C03"), (1, "C14"), (1, "C05")]:
        pond, prior_panel, prior_dates, prior_trace = bindings(sale, cohort)
        assert prior_trace != trace
        entry = {"2025-06-15": "15 Jun", "2025-01-10": "10 Jan"}[prior_dates[0]]
        matrix.append((f"S{sale}", cohort, pond, entry, prior_panel == panel, prior_dates == dates))
    assert [row[-2:] for row in matrix] == [
        (True, True), (True, False), (False, True), (False, False)]

    width, height = 249, 191
    fig = plt.figure(figsize=(width/72, height/72))
    ax = fig.add_axes([30/width, 99/height, 216/width, 79/height])
    ax.set(xlim=(-.25, 13.25), ylim=(4.92, 7.67), xticks=[0, 2, 4, 6, 8, 10, 12, 13],
           yticks=[5, 5.5, 6, 6.5, 7, 7.5])
    ax.set_xticklabels([f"{int(x):02d}" for x in ax.get_xticks()])
    ax.tick_params(length=2, width=.55, pad=1.7)
    ax.set_xlabel("Hour on 15 Sep 2025 (UTC+8)", labelpad=1.8)
    ax.set_ylabel("Dissolved oxygen (mg/L)", labelpad=3.6, fontsize=8)
    ax.grid(axis="y", color=GRID, lw=.4)
    ax.set_axisbelow(True)
    for x in [6, hour]:
        ax.axvline(x, color="#849aa2", lw=.6, ls=(0, (2, 2)))
    for (pond, cohorts), col, line, mark in zip(groups.items(), [GREEN, RUST],
                                               ["-", "--"], ["o", "^"]):
        ax.plot(hours, [samples[pond][h][0] for h in hours], line, c=col, lw=1.15,
                marker=mark, ms=3.3, mec=col, mew=.8, mfc="white",
                label=pond+"  ("+", ".join(cohorts)+")")
    white = dict(fc="white", ec="none", pad=.15)
    for p, y, col in [("P02", 6.89, GREEN), ("P03", 6.53, RUST)]:
        ax.text(4.54, y, f"{p}  {samples[p][6][0]:.2f}", color=col, ha="right", va="center",
                weight="bold", bbox=white)
    ax.text(4.54, 7.25, "06:00", ha="right", va="center", weight="bold")
    ax.plot([4.78, 6], [6.89, 5.70], color=INK, lw=.6)
    ax.scatter([hour], [6.01], s=23, facecolor="white", edgecolor=INK, lw=1, zorder=5)
    ax.plot([hour, 8.72, 9.33], [6.01, 5.72, 5.72], color=INK, lw=.6)
    ax.text(9.48, 5.72, "08:00   6.01", va="center", weight="bold", bbox=white)
    for p, y, col in [("P02", 5.41, GREEN), ("P03", 5.1, RUST)]:
        ax.text(9.48, y, samples[p][hour][1], color=col, va="center", fontsize=7.7, bbox=white)
    fig.legend(loc="upper center", bbox_to_anchor=(.535, 1.022), ncol=2, handlelength=2.5)

    # The two highlighted columns encode independent decisions at the same hour.
    grid = fig.add_axes([0, 0, 1, 71/height])
    grid.axis("off")
    grid.set(xlim=(0, width), ylim=(0, 71))
    edges = [0, 31, 72, 105, 153, 201, width]

    def field(x1, x2, y, text, bg, fg=INK, size=8):
        grid.add_patch(Rectangle((x1, y), x2-x1, 11.7, fc=bg, ec="none"))
        weight = "bold" if bg in (INK, "#E8EFF2") or fg in (GREEN, RUST) else "normal"
        grid.text((x1+x2)/2, y+5.75, text, ha="center", va="center", color=fg,
                  fontsize=size, weight=weight)

    field(0, edges[4], 59, "Previous selection", INK, "white", 8.4)
    field(edges[4], width, 59, "Switch to S1 / C13", INK, "white", 8.4)
    for j, title in enumerate(["Sale", "Cohort", "Pond", "Entry date", "Water", "Dates"]):
        field(edges[j], edges[j+1], 47.3, title, "#E8EFF2")
    for i, record in enumerate(matrix):
        for j, value in enumerate(record):
            if j < 4:
                text, bg, fg = value, ("white" if i % 2 == 0 else "#F3F7F8"), INK
            elif value:
                text, bg, fg = "Keep", "#E3F3EF", GREEN
            else:
                text, bg, fg = "Update", "#FCECE6", RUST
            field(edges[j], edges[j+1], 47.3-11.7*(i+1), text, bg, fg)
    grid.plot([edges[4]]*2, [.5, 59], lw=.65, c="#A2B7BF")
    grid.plot([edges[4]]*2, [61, 68.7], lw=.65, c="white")
    for i in range(1, 4):
        grid.plot([edges[4], width], [47.3-11.7*i]*2, lw=.55, c="white")
    grid.plot([0, width], [.5, .5], lw=.65, c=INK)
    save(fig, "water.pdf")


@mpl.rc_context(PAPER_TYPE)
def entry():
    """Plot the complete pond day above the two registered intervals in Fig. 4."""
    check_arial()
    data = json.loads((HERE.parent / "entry_days.json").read_bytes())
    d, = [r for r in data["days"] if (r["pond"], r["day"]) == ("P03", "2025-06-15")]
    stays = {s["cohort"]: s["hours"] for s in d["stays"]}
    xs = range(24)
    assert stays["C06"] == list(xs) and stays["C14"] == list(range(11, 24))
    assert len(d["oxygen"]) == 24 and all(5 < y < 8 for y in d["oxygen"])
    fig = plt.figure(figsize=(249/72, 111/72))
    ax = fig.add_axes([.108, .371, .87, .474])
    fig.text(.006, .912, "Dissolved oxygen (mg/L)", fontsize=8.6, weight="bold")
    fig.text(.976, .912, "P03   /   15 Jun 2025", fontsize=8.6, ha="right", weight="bold")
    ax.set(xlim=(-.5, 23.5), ylim=(4.9,8.1), yticks=[5,6,7,8], xticks=[])
    ax.tick_params(axis="y", length=2, pad=2.1, labelsize=7.8)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, lw=.42)
    ax.plot(xs, d["oxygen"], color=INK, lw=1.22, marker="o",
            mfc="white", ms=3.2, mew=.86)
    start = min(stays["C14"])
    ax.axvline(start, color=RUST, lw=.88, ls=(0, (2, 1.5)))
    ax.scatter([start],[d["oxygen"][start]], color=RUST, s=14, zorder=4)
    hours = fig.add_axes([.108, .128, .87, .218])
    ticks = [0,4,8,11,15,19,23]
    hours.set(xlim=(-.5, 23.5), ylim=(0,2), yticks=[1.5,.5], xticks=ticks)
    hours.set_yticklabels(["C06","C14"], weight="bold")
    hours.set_xticklabels([f"{t:02d}" for t in ticks])
    hours.tick_params(length=0, pad=2, labelsize=8)
    hours.get_xticklabels()[ticks.index(start)].set_color(RUST)
    for side in hours.spines.values():
        side.set_visible(False)
    for j,name in enumerate(["C14", "C06"]):
        for h in xs:
            hours.add_patch(Rectangle((h-.458,j+.105),.916,.79,
                                      fc=GREEN if h in stays[name] else GRID, ec="none"))
    save(fig, "entry.pdf")


def spatial():
    data = json.loads((PLATFORM / "datasets/cad-gis/map.json").read_text(encoding="utf-8"))
    by_id = {f["iri"]: f for f in data["features"]}
    faces = data["quality"]["conflict_faces"]
    def types(f):
        return sorted(by_id[i]["class_key"] for i in f["object_iris"])
    target, = [f for f in faces if types(f) == ["pond", "pond"]]
    assert len(faces) == 7 and round(target["area_m2"], 2) == 9639.69
    # Equirectangular projection for display only. Areas come from the CAD audit.
    x0, y0, x1, y1 = data["bounds"]
    factor = np.array([np.cos(np.deg2rad((y0 + y1) / 2)), 1])
    def coords(record):
        g = record["geometry"]
        points = g["coordinates"][0] if g["type"] == "Polygon" else g["coordinates"]
        return (np.asarray(points) - [x0, y0]) * factor
    target_xy = coords(next(f for f in data["display_features"] if f["id"] == target["id"]))
    center = (target_xy.min(0) + target_xy.max(0)) / 2
    extent = np.ptp(target_xy, axis=0).max() * .76
    colors = {"field": ("#d6e7ce", "#628164"), "pond": ("#73b5d6", "#195875"),
              "road": ("#997454", "#997454"), "canal": ("#09777b", "#09777b")}
    fig = plt.figure(figsize=(6.95, 2.2))
    for pos, label in [(.012, "(a) Candidate geometries"), (.306, "(b) Two pond records"),
                       (.627, "(c) Overlap by object type")]:
        fig.text(pos, .947, label, fontsize=9.3, va="center")
    for zoom, box in enumerate([[.008, .135, .266, .745], [.299, .216, .286, .663]]):
        ax = fig.add_axes(box)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_facecolor("white")
        for kind, (fill, stroke) in colors.items():
            for rec in data["features"]:
                if rec["class_key"] != kind:
                    continue
                xy = coords(rec)
                if rec["geometry"]["type"] == "Polygon":
                    ax.fill(*xy.T, fc=fill, ec=stroke, lw=.33 if not zoom else .6)
                else:
                    ax.plot(*xy.T, lw=.43 if not zoom else .9, color=stroke)
        if zoom:
            ax.set_xlim(center[0]-1.3*extent, center[0]+1.3*extent)
            ax.set_ylim(center[1]-extent, center[1]+extent)
            ax.fill(*target_xy.T, fc="#73b5d6", ec=INK, lw=1.6, zorder=4)
            ax.plot(*target_xy.T, color="white", lw=.85, ls=(0, (3, 2)), zorder=5)
            ax.text(*center, "Pond A / Pond B", ha="center", va="center",
                    color=INK, rotation=40, zorder=6, fontsize=8)
        else:
            ax.set_xlim(0, (x1-x0)*factor[0])
            ax.set_ylim(0, y1-y0)
            ax.add_patch(Rectangle(center-[1.3*extent, extent], 2.6*extent, 2*extent,
                                   ec=RUST, fc="none", lw=1.25, zorder=8))
    handles = [Patch(fc=c[0], ec=c[1]) if i<2 else Line2D([],[], lw=1.4, color=c[1])
               for i,c in enumerate(colors.values())]
    fig.legend(handles, [s.title() for s in colors], bbox_to_anchor=(.15,.001),
               loc="lower center", ncol=4, columnspacing=.65, handlelength=.9,
               handletextpad=.3, fontsize=7.5)
    fig.text(.441, .143, f"Shared area   {target['area_m2']:,.2f} m²", ha="center", color="#195875")
    fig.text(.441, .05, "Approximate positions from CAD", ha="center", fontsize=7.5)
    ax = fig.add_axes([.755, .22, .225, .619])
    kinds = [("pond", "pond"), ("canal", "pond"), ("canal", "field"), ("field", "field")]
    ax.set(xscale="log", xlim=(1e-8, 1e5), ylim=(-.5,3.5), yticks=[3,2,1,0])
    ax.set_yticklabels(["Pond / pond", "Pond / canal", "Field / canal", "Field / field"])
    ax.set_xticks([1e-7, 1e-4, 1e-1, 1e2, 1e5], ["1e−7","1e−4","0.1","100","1e5"])
    ax.tick_params(length=0, pad=3)
    ax.set_xlabel("Overlap area (m², log scale)", labelpad=3)
    ax.grid(axis="x", lw=.5, color=GRID)
    for f in faces:
        y = 3-kinds.index(tuple(types(f)))
        if y == 0 and 1e-5 < f["area_m2"] < .001:
            y += .11 if f["area_m2"] > 1e-4 else -.11
        col = RUST if f==target else INK
        ax.scatter([f["area_m2"]], [y], s=22, edgecolors=col, linewidths=.9, zorder=4,
                   facecolors=col if f["above_numerical_tolerance"] else "white")
    ax.axvline(data["quality"]["area_tolerance_m2"], color="#73838a", ls="--", lw=.6)
    save(fig, "spatial.pdf")


if __name__ == "__main__":
    water()
    entry()
    spatial()
