"""Reproduce the controlled sales replay against the existing 66-table snapshot.

Use Python 3.10+ and a local Chromium/Chrome executable. The only SQL database
is in memory. Browser input and output are temporary. No model calls.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import gzip
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile

from inventory import BATCH, DETAILS

HERE = Path(__file__).resolve().parent
PAGE = HERE / "figure.html"
REPORT = HERE / "replay.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def records(table):
    # Read the serialized source properties independently from the UI payload.
    for p in sorted((DETAILS / ("csv_" + table)).glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf8") as src:
            for rec in json.load(src)["instances"]:
                require(rec["batch_id"] == BATCH and rec["provenance"]["table"] == table,
                        "Unexpected source")
                fields = {f["field"]: f["value"] for f in rec["properties"]}
                yield fields, rec["provenance"]["row_number"]


def oracle():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        create table alloc(id text primary key, sale text, harvest text, grams integer);
        create table harvest(id text primary key, cohort text, pond text, caught text);
        create table stay(id text primary key, cohort text, pond text, enter text, exit text);
        create table water(id text primary key, pond text, stamp text, oxygen text, line integer);
        create index samples on water(pond,stamp);
    """)
    db.executemany("insert into alloc values(?,?,?,?)", (
        (a["id"], a["sale_id"], a["harvest_id"], int(Decimal(a["allocated_net_weight_kg"])*1000))
        for a, _ in records("harvest_sale_allocations")))
    db.executemany("insert into harvest values(?,?,?,?)", (
        (h["id"], h["cohort_id"], h["pond_id"], h["occurred_at"]) for h, _ in records("harvests")))
    db.executemany("insert into stay values(?,?,?,?,?)", (
        (s["id"], s["cohort_id"], s["pond_id"], s["entered_at"], s["left_at"])
        for s, _ in records("pond_cohort_occupancy")))
    db.executemany("insert into water values(?,?,?,?,?)", (
        (w["id"], w["pond_id"], w["observed_at"], w["do_mg_l"], line)
        for w, line in records("water_observations") if w["measurement_context"] == "pond"))
    result = {}
    for sale, c, pond, day, grams, hour, wid, oxygen, row in db.execute("""
        with g as (select sale,harvest,sum(grams) grams from alloc group by sale,harvest)
        select g.sale,h.cohort,h.pond,substr(h.caught,1,10),g.grams,
               substr(w.stamp,12,2),w.id,w.oxygen,w.line
        from g join harvest h on g.harvest=h.id
        join stay s on h.cohort=s.cohort and h.pond=s.pond
          and s.enter<=h.caught and h.caught<=s.exit
        join water w on w.pond=h.pond and w.stamp>=s.enter and w.stamp<s.exit
          and w.stamp>=substr(h.caught,1,10) and w.stamp<h.caught
        order by g.sale,h.cohort,w.stamp
    """):
        entry = result.setdefault((sale, c), dict(pond=pond, day=day, grams=grams, samples=[]))
        require(len(entry["samples"]) == int(hour), "Expected complete hourly samples")
        entry["samples"].append([wid, float(oxygen), row])
    db.close()
    require(len(result) == 56 and all(len(g["samples"]) == 14 for g in result.values()),
            "Revisit the frozen replay scope")
    return result


def design(gold):
    grouped = defaultdict(list)
    probes = []
    for key, val in gold.items():
        sale, c = key
        grouped[sale, val["day"], val["grams"]].append(key)
        probes.append(["clean", *key, *key, -1])
        old = next(k for k, other in gold.items()
                   if other["day"] != val["day"] and other["pond"] == val["pond"])
        probes.append(["date", *key, *old, -1])
    for group in grouped.values():
        for key, alt in permutations(group, 2):
            a, b = gold[key], gold[alt]
            if a["pond"] == b["pond"]:
                continue
            probes.extend([[kind, *key, *alt, -1] for kind in ("panel", "svg")])
            for hour, (x, y) in enumerate(zip(a["samples"], b["samples"])):
                if x[1] == y[1]:
                    probes.append(["reference", *key, *alt, hour])
    return probes


# Inject *after* normal render. The checker in the original page receives no
# label or donor identity. Capture numeric coordinates and displayed metadata
# outside the checker. A second implementation in Python scores those values.
HARNESS = r"""
<script>
try {
const probes=PROBES;
function capture(){
  return [byId('legend').textContent,byId('value').textContent,
          byId('record').querySelector('b').textContent,
          byId('record').children[1].textContent,byId('plot').innerHTML];
}
function install(v,kind){
  if(kind==='panel'||kind==='date'){
    byId('legend').textContent=v[0];byId('value').textContent=v[1];
  }
  if(kind!=='svg'){
    byId('record').querySelector('b').textContent=v[2];
    byId('record').children[1].textContent=v[3];
  }
  if(kind!=='reference')byId('plot').innerHTML=v[4];
}
function measure(){
  const panel=byId('plot'), line=panel.querySelector('polyline');
  const pts=Array.from(line.points,p=>[p.x,p.y]);
  const dots=Array.from(panel.querySelectorAll('circle'),p=>[p.cx.baseVal.value,p.cy.baseVal.value]);
  return [byId('legend').textContent,byId('value').textContent,
          byId('record').querySelector('b').textContent,byId('record').children[1].textContent,pts,dots];
}
function loadGroup(s,c){menu.value=s;choose(c)}
const saved={},out=[];
for(const [kind,s,c,u,d,q] of probes){
  const k=u+d;
  if(!saved[k]){
    loadGroup(u,d);
    saved[k]=Array.from({length:14},(_,h)=>{slider.value=h;renderReading();return capture()});
  }
  loadGroup(s,c);
  let cases=[], rejected=[false,false,false,false];
  const visit=()=>{
    for(let h=0;h<14;h++){
      slider.value=h;renderReading();
      if(kind!=='clean'&&(q<0||q===h))install(saved[k][h],kind);
      const r=inspectView(s,c,h);
      [r.linked,r.recorded,r.geometry,r.full].forEach((v,i)=>{if(!v)rejected[i]=true});
      const z=measure();cases.push(h===0?z:z.slice(0,4));
      if(h && JSON.stringify(z.slice(4))!==JSON.stringify(cases[0].slice(4)))throw Error('unstable line');
    }
  };
  visit();
  let restored=null;
  if(rejected[3]){
    // In a citation-only case, restore at the affected hour itself.
    slider.value=q>=0?q:6;
    renderReading();
    install(saved[k][+slider.value],kind);
    byId('restore').click();
    restored=measure();
  }
  out.push([rejected,cases,restored]);
}
// Smoke test actual controls on the illustrative case.
loadGroup('SALE000001','C13');slider.value=6;renderReading();
const smoke=[];
for(const id of ['flip','restore','lineOnly','restore','refOnly','restore']){
  byId(id).click();smoke.push([id,byId('msg').className,byId('record').querySelector('b').textContent]);
}
document.body.innerHTML='<pre id="results"></pre>';
byId('results').textContent=JSON.stringify([out,smoke]);
}catch(e){document.body.textContent='CHECK_FAILED '+e.stack}
</script>"""


def browser(probes, executable):
    page = PAGE.read_text(encoding="utf8")
    injected = HARNESS.replace("PROBES", json.dumps(probes))
    with tempfile.TemporaryDirectory(prefix="pond-replay-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        source = folder / "study.html"
        source.write_text(page.replace("</body>", injected + "</body>"), encoding="utf8")
        html = folder / "state.html"
        with html.open("wb") as capture:
            subprocess.run([executable, "--headless=new", "--disable-background-networking",
                            "--disable-extensions", "--disable-gpu", "--no-first-run",
                            "--no-default-browser-check", "--window-size=1320,1060",
                            "--user-data-dir=" + str(folder / "profile"),
                            "--dump-dom", source.as_uri()], stdout=capture,
                           stderr=subprocess.DEVNULL, timeout=100, check=True)
        text = html.read_text(encoding="utf8")
        part = re.search(r'<pre id="results">(.*?)</pre>', text, re.S)
        require(part, "No complete DOM result. " + text[-240:])
        return json.loads(part[1])

def score(inputs, gold):
    """SQL reconstruction scored against the actual assembled DOM."""
    def valid(view, h, g, citation=None):
        label, value, rid, loc = view[:4]
        wid, _, line = (citation or g)["samples"][h]
        y = g["samples"][h][1]
        return (label == f'{g["pond"]} 塘　·　{g["day"]}　溶氧'
                and value == f'{h:02d}:00　{y:.2f} mg/L'
                and rid == wid and loc == f'water_observations.csv　第 {line} 条')

    def matches(coords, g):
        return len(coords) == 14 and all(
            abs(x - (38 + 47.5*i)) < 0.001 and abs(y - (320 - 36*point[1])) < 0.001
            for i, ((x, y), point) in enumerate(zip(coords, g["samples"])))

    probes, (out, smoke) = inputs
    require(len(probes) == len(out), "Incomplete replay")
    checkers = ["row_and_mass", "semantic", "svg_redraw", "combined"]
    counts, day_pairs, points, donors = defaultdict(Counter), set(), set(), set()
    for (kind, s, c, u, other, q), (detected, views, recovered) in zip(probes, out):
        g, source = gold[s, c], gold[u, other]
        require(len(views) == 14, "Missing cursor positions")
        if kind == "panel":
            day_pairs.add((g["day"], *sorted([g["pond"], source["pond"]])))
            donors.add((s, c))
        if kind == "reference":
            points.add((g["day"], q, *sorted([g["pond"], source["pond"]])))
        for h, v in enumerate(views):
            expect = source if kind in ("panel", "date") else g
            cite = source if kind == "reference" and q == h else expect
            require(valid(v, h, expect, cite),
                    f"Unexpected displayed metadata: {kind} {s} {c} {h} {v[:4]!r} vs {expect['samples'][h]!r}")
        line_ref = source if kind in ("panel", "date", "svg") else g
        require(all(matches(coords, line_ref) for coords in views[0][4:]), "Unexpected line geometry")
        sql_metadata = all(valid(v, h, g) for h, v in enumerate(views))
        sql_curve = all(matches(coords, g) for coords in views[0][4:])
        sql_all = sql_metadata and sql_curve
        require(detected[1:] == [not sql_metadata, not sql_curve, not sql_all],
                "Disagreement between DOM checker and independent SQL reconstruction")
        group = counts[kind]
        group["n"] += 1
        for name, hit in zip(checkers, detected):
            group[name] += int(hit)
        group["sql_full"] += int(not sql_all)
        if recovered:
            group["reset_ok"] += int(valid(recovered, q if q>=0 else 6, g)
                                      and all(matches(coords, g) for coords in recovered[4:]))
    require([v[1] for v in smoke] == ["warn", ""] * 3 and smoke[4][2] == "O3_257_08",
            "Check interactive buttons")
    return dict(snapshot=BATCH, figure_sha256=hashlib.sha256(PAGE.read_bytes()).hexdigest(),
                protocol="DOM replay of source-preserving perturbations. Counts are rejections.",
                days=len({r["day"] for r in gold.values()}), distinct_pond_days=len(
                    {(r["day"], r["pond"]) for r in gold.values()}), distinct_pond_pair_days=len(day_pairs),
                distinct_equal_value_pair_hours=len(points), affected_sale_cohorts=len(donors),
                views=len(out), cursor_positions=14*len(out), controls=smoke, rejected=counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", default=(os.getenv("CHROME") or shutil.which("chromium")
                        or shutil.which("google-chrome") or "C:/Program Files/Google/Chrome/Application/chrome.exe"))
    parser.add_argument("--check", action="store_true", help="Verify the archived report without writing")
    opts = parser.parse_args()
    reference = oracle()
    plan = design(reference)
    report = score((plan, browser(plan, opts.browser)), reference)
    print(json.dumps(report, indent=2, sort_keys=True))
    if opts.check:
        require(json.loads(REPORT.read_bytes()) == report, "Results differ from archived report")
    else:
        REPORT.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n", encoding="utf8", newline="\n")
