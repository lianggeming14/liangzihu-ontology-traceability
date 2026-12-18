"""Post-hoc sensitivity check for the frozen sale replay. No server or model.

Run python -B spotcheck.py [--check] [--browser PATH]. The comparison rule
was chosen after inspecting this snapshot. Neither set estimates error rates.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
import replay
from replay import require

REPORT = Path(__file__).with_suffix(".json")
HOUR = 8
KINDS = ("vertex", "marker", "row", "stay", "negative")

# Extend only the second browser run. Replay supplies the rendered donor,
# captures both SVG layers and checks their stability across all cursor stops.
INSTALL = r"""
  const j=FAULT_HOUR;
  if(kind==='vertex'||kind==='marker'){
    const plot=byId('plot'), donor=plot.cloneNode(false);
    donor.innerHTML=v[4];
    if(kind==='vertex'){
      const points=plot.querySelector('polyline').points;
      points.getItem(j).y=donor.querySelector('polyline').points.getItem(j).y;
    }else{
      const y=donor.querySelectorAll('circle')[j].getAttribute('cy');
      plot.querySelectorAll('circle')[j].setAttribute('cy',y);
    }
    return;
  }
  if(kind==='row'){
    byId('record').children[1].textContent=v[3];
    return;
  }
  if(kind==='stay'){
    byId('trace').querySelectorAll('b')[3].textContent=v[5][3];
    return;
  }
  if(kind==='negative'){
    const value=byId('value');
    value.textContent=value.textContent.replace('　','　-');
    return;
  }
  throw Error('Unknown diagnostic');
"""


def design(gold):
    first = {}
    for key in sorted(gold):
        g = gold[key]
        first.setdefault((g["day"], g["pond"]), key)
    require(len(first) == 12, "Unexpected pond-day coverage")
    probes, selections = [], []
    for (day, pond), key in sorted(first.items()):
        g = gold[key]
        donor = next(k for k in sorted(gold)
                     if k[0] == key[0] and gold[k]["day"] == day and gold[k]["pond"] != pond
                     and gold[k]["samples"][HOUR][1] != g["samples"][HOUR][1])
        other = gold[donor]
        require(g["samples"][HOUR][2] != other["samples"][HOUR][2]
                and g["trace"][3] != other["trace"][3] and g["samples"][HOUR][1] > 0,
                "A substitution would leave the intended field unchanged")
        selections.append(dict(day=day, pond=pond, sale=key[0], cohort=key[1],
                               donor_pond=other["pond"], donor_cohort=donor[1]))
        for kind in KINDS:
            cursor = HOUR if kind in ("row", "negative") else -1
            probes.append([kind, *key, *donor, cursor])
    return probes, selections


def verify_change(kind, observed, original, donor):
    """Compare every captured field to unmodified, SQL-verified browser output."""
    expected = deepcopy(original)
    if kind in ("vertex", "marker"):
        layer = 5 if kind == "vertex" else 6
        expected[0][layer][HOUR][1] = donor[0][layer][HOUR][1]
    elif kind == "row":
        expected[HOUR][3] = donor[HOUR][3]
    elif kind == "stay":
        for view in expected:
            view[4][3] = donor[0][4][3]
    elif kind == "negative":
        expected[HOUR][1] = original[HOUR][1].replace("　", "　-", 1)
    require(expected != original and observed == expected, f"Unexpected DOM change for {kind}")


def sparse_accepts(views, g):
    """No access to the injection kind, donor or Full decisions."""
    y = views[0][6][6][1]  # first capture, circle centers, 06:00, vertical coordinate
    return (abs(y - (320 - 36 * g["samples"][6][1])) < .001
            and all(view[2] == g["samples"][h][0] and view[4][1] == g["trace"][1]
                    for h, view in enumerate(views)))


def summarize(probes, output, gold, clean=None):
    groups = defaultdict(Counter)
    for probe, (checks, views, restored) in zip(probes, output, strict=True):
        kind, s, c, u, d, q = probe
        require(len(checks) == len(views) == 14, "Incomplete cursor sweep")
        if clean is not None:
            verify_change(kind, views, clean[s, c], clean[u, d])
            if restored is not None:
                reference = clean[s, c]
                require(restored == reference[q if q >= 0 else 6][:5] + reference[0][5:],
                        "Reset differs from clean view")
        sparse = sparse_accepts(views, gold[s, c])
        full = all(r[4] for r in checks)
        row = groups[kind]
        row.update(views=1, sparse_rejected=int(not sparse), full_rejected=int(not full),
                   disagreements=int(sparse != full))
        for i, name in enumerate(("row_and_mass", "record", "geometry", "trace")):
            row[name + "_rejected"] += int(not all(r[i] for r in checks))
    total = {k: sum(r[k] for r in groups.values()) for k in next(iter(groups.values()))}
    return dict(by_condition=groups, total=total, cursor_positions=14 * total["views"])


def run(browser):
    digest = hashlib.sha256(replay.PAGE.read_bytes()).hexdigest()
    gold = replay.oracle()
    plan = replay.design(gold)
    require(len(plan) == 400, "Unexpected original plan")
    original = replay.browser(plan, browser)
    replay.score((plan, original), gold)
    clean = {(s, c): row[1] for (kind, s, c, *_), row in zip(plan, original[0]) if kind == "clean"}
    extra, selections = design(gold)
    start = replay.HARNESS.index("function install(v,kind){")
    end = replay.HARNESS.index("function measure(){", start)
    harness = (replay.HARNESS[:start] + "function install(v,kind){"
               + INSTALL.replace("FAULT_HOUR", str(HOUR)) + "}\n" + replay.HARNESS[end:])
    diagnostics, _ = replay.browser(extra, browser, script=harness)
    require(digest == hashlib.sha256(replay.PAGE.read_bytes()).hexdigest(), "Page changed during replay")
    return dict(snapshot=replay.BATCH, figure_sha256=digest,
                comparison="Post hoc. Compare 06:00 marker y (tolerance 0.001 SVG units), "
                           "observation ID and harvest ID. Any failed cursor rejects a view.",
                distinct_values_at_0600=len({g["samples"][6][1] for g in gold.values()}),
                original=summarize(plan, original[0], gold),
                diagnostic=summarize(extra, diagnostics, gold, clean),
                design="First (sale, cohort) per pond-day in lexical order. First other pond "
                       "in the same sale by cohort with different 08:00 oxygen. Replace only "
                       "the 08:00 vertex y, marker y, row number or the stay ID in separate "
                       "views. The fifth view adds a synthetic minus sign at 08:00.",
                selections=selections)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", default=os.getenv("CHROME") or shutil.which("chromium")
                        or shutil.which("google-chrome") or "C:/Program Files/Google/Chrome/Application/chrome.exe")
    parser.add_argument("--check", action="store_true", help="Compare with spotcheck.json without writing")
    args = parser.parse_args()
    report = run(args.browser)
    if args.check:
        require(json.loads(REPORT.read_bytes()) == report, "Results differ from spotcheck.json")
    else:
        REPORT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf8", newline="\n")
    for section in ("original", "diagnostic"):
        print(section, report[section]["total"])
