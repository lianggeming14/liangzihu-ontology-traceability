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


def water():
    # A sale can include multiple grades of the same harvest.
    groups = {"C13": "P02", "C14": "P03"}
    allocations = [r for r in rows("harvest_sale_allocations")
                   if r["sale_id"] == "SALE000001" and r["cohort_id"] in groups]
    harvests = {r["id"]: r for r in rows("harvests")}
    times = {harvests[r["harvest_id"]]["occurred_at"] for r in allocations}
    assert times == {"2025-09-15T14:00:00+08:00"}
    assert {(r["cohort_id"], r["pond_id"]) for r in allocations} == set(groups.items())
    cutoff = datetime.fromisoformat(times.pop())
    samples = {p: {} for p in groups.values()}
    for r in rows("water_observations"):
        p = r["pond_id"]
        if p not in samples or not r["observed_at"].startswith("2025-09-15"):
            continue
        t = datetime.fromisoformat(r["observed_at"])
        if t < cutoff:
            assert r["quality_flag"] == "generated_valid" and t.hour not in samples[p]
            assert datetime.fromisoformat(r["recorded_at"]) < cutoff
            samples[p][t.hour] = (float(r["do_mg_l"]), r["id"])
    hours = range(14)
    assert all(sorted(s) == list(hours) for s in samples.values())
    assert samples["P02"][8][0] == samples["P03"][8][0] == 6.01
    fig = plt.figure(figsize=(3.35, 1.98))
    ax = fig.add_axes([.158, .235, .829, .65])
    ax.set(xlim=(-.25, 13.25), ylim=(4.92, 7.67), xticks=[0, 2, 4, 6, 8, 10, 12, 13],
           yticks=[5, 5.5, 6, 6.5, 7, 7.5])
    ax.set_xticklabels([f"{int(x):02d}" for x in ax.get_xticks()])
    ax.tick_params(length=2, width=.55, pad=2)
    ax.set_xlabel("Hour on 15 Sep 2025 (UTC+8)", labelpad=2.5)
    ax.set_ylabel("Dissolved oxygen (mg/L)", labelpad=2)
    ax.grid(axis="y", color=GRID, lw=.4)
    ax.set_axisbelow(True)
    for x in [6, 8]:
        ax.axvline(x, color="#849aa2", lw=.6, ls=(0, (2, 2)))
    for (cohort, pond), col, line, mark in zip(groups.items(), [GREEN, RUST],
                                              ["-", "--"], ["o", "^"]):
        ax.plot(hours, [samples[pond][h][0] for h in hours], line, c=col, lw=1.25,
                marker=mark, ms=3.6, mec=col, mew=.8, mfc="white", label=cohort+" / "+pond)
    white = dict(fc="white", ec="none", pad=.15)
    for p, y, col in [("P02", 6.89, GREEN), ("P03", 6.55, RUST)]:
        ax.text(4.54, y, f"{p}  {samples[p][6][0]:.2f}", color=col, ha="right", va="center", bbox=white)
    ax.text(4.54, 7.24, "06:00", ha="right", va="center")
    ax.plot([4.78, 6], [6.89, 5.70], color=INK, lw=.6)
    ax.scatter([8], [6.01], s=23, facecolor="white", edgecolor=INK, lw=1, zorder=5)
    ax.plot([8, 8.88], [6.01, 5.63], color=INK, lw=.6)
    ax.text(9, 5.63, "08:00   6.01", va="center", bbox=white)
    for p, y, col in [("P02", 5.35, GREEN), ("P03", 5.08, RUST)]:
        ax.text(9, y, samples[p][8][1], color=col, va="center", fontsize=7.5, bbox=white)
    fig.legend(loc="upper center", bbox_to_anchor=(.535, 1.026), ncol=2, handlelength=2.5)
    save(fig, "water.pdf")


def entry():
    """Plot the hourly pond readings and the two occupancy strips in Fig. 2."""
    data = json.loads((HERE.parent / "entry_days.json").read_bytes())
    d, = [r for r in data["days"] if (r["pond"], r["day"]) == ("P03", "2025-06-15")]
    stays = {s["cohort"]: s["hours"] for s in d["stays"]}
    xs = range(24)
    assert stays["C06"] == list(xs) and stays["C14"] == list(range(11, 24))
    fig = plt.figure(figsize=(1.88, 1.11))
    ax = fig.add_axes([.193, .50, .74, .31])
    ax.text(0, 1.18, "Pond oxygen (mg/L)", transform=ax.transAxes, fontsize=8)
    ax.set_xlim(-.5, 23.5)
    ax.set_ylim(min(d["oxygen"])-.2, max(d["oxygen"])+.2)
    ticks = [int(np.ceil(min(d["oxygen"]))), int(np.floor(max(d["oxygen"])))]
    ax.set_yticks(sorted(set(ticks)))
    ax.tick_params(axis="y", length=2, pad=1.8, labelsize=7.6)
    ax.set_xticks([])
    ax.plot(xs, d["oxygen"], color=INK, lw=1.05)
    ax.axvline(11, color=RUST, lw=.8, ls=(0, (2, 1.5)))
    ax.scatter([11], [d["oxygen"][11]], color=RUST, s=9, zorder=4)
    hours = fig.add_axes([.193, .15, .74, .29])
    hours.set(xlim=(-.5, 23.5), ylim=(0, 2), yticks=[1.5,.5], xticks=[0, 11, 23])
    hours.set_yticklabels(["C06", "C14"])
    hours.set_xticklabels(["00", "11", "23"])
    hours.tick_params(length=0, pad=1.5, labelsize=7.8)
    for side in hours.spines.values():
        side.set_visible(False)
    for j,name in enumerate(["C14", "C06"]):
        for h in xs:
            hours.add_patch(Rectangle((h-.417,j+.14),.834,.72,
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
