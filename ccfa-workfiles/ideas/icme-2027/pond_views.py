"""Check sale-to-pond links against the two fixed publications.

Offline by default. --live reads only the local server used by verify_links.py.
The report preserves native browser failures as data. --check compares with
the saved report instead of replacing it. No model calls or service changes.
"""
from argparse import ArgumentParser
from collections import Counter
import gzip
import html
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode

import replay
import system_audit as audit
import evidence_bridge as bridge
from system_audit import check

HERE = Path(__file__).resolve().parent
REPORT = HERE / "pond_views.json"
META = audit.read(audit.RELEASE)
PINS = [META["expected_parent"], META["release_id"]]
CLASS = bridge.CSV + ":class:ponds"
TABS = ["evidence", "relations"]
LINKS = r"""
<script>
const resolved = [];
for (const [s,c] of PROBES) {
  menu.value=s; choose(c);
  const links=()=>Array.from(byId('handoff').querySelectorAll('a'),a=>a.href);
  const dest=links();
  if (!inspectView(s,c,+slider.value).full) throw Error("Check original view");
  for (const name of ['flip','refOnly','harvestOnly','lineOnly']) {
    if(byId(name).disabled) continue;
    byId(name).click();
    if(JSON.stringify(links())!==JSON.stringify(dest))throw Error("Reference followed the injected fault");
    byId('restore').click();
  }
  resolved.push([s,c,byId('selectedPond').textContent,dest]);
}
document.body.innerHTML='<pre id="results"></pre>';
byId('results').textContent=JSON.stringify(resolved);
</script>"""


def source(table):
    result = {}
    for shard in sorted((audit.FISH / "details" / ("csv_" + table)).glob("*.json.gz")):
        for obj in json.loads(gzip.decompress(shard.read_bytes()))["instances"]:
            check(obj["batch_id"] == replay.BATCH and obj["id"] not in result, "Batch or duplicate ID")
            result[obj["id"]] = obj
    check(result, "Missing source")
    return result


def edge(obj, name):
    rel, = [r for r in obj["outgoing"] if r["field"] == name and r["resolution"] == "resolved"]
    return rel["target_iri"]


def routes(iri, pin):
    prefix = bridge.LOCAL + "?release_id=" + pin + "#"
    return [prefix + urlencode(dict(view="instance", iri=iri, **{"class": CLASS}, tab=t)) for t in TABS]


def offline(executable, archive):
    data = audit.figure_data()
    ponds = source("ponds")
    sales, harvests = source("sales"), source("harvests")
    stays, cohorts = source("pond_cohort_occupancy"), source("cohorts")
    allocations = source("harvest_sale_allocations")
    shares = {}
    for sale, invoice in data["sales"].items():
        for c, share in invoice["groups"].items():
            h, stay = harvests[share["harvest"]], stays[share["stay"]]
            pond = share["pond"]
            uri = ponds[pond]["iri"]
            for part in share["parts"]:
                a = allocations[part[0]]
                check(edge(a, "sale_id") == sales[sale]["iri"] and edge(a, "harvest_id") == h["iri"],
                      "Wrong allocation path")
                check(all(edge(x, "pond_id") == uri and edge(x, "cohort_id") == cohorts[c]["iri"]
                          for x in (a, h, stay)), "Wrong typed target")
            shares[sale, c] = pond
    check(set(shares.values()) == set(ponds) and len(shares) == 56, "Pond coverage")
    expected = [[s, c, pond, [url for pin in PINS for url in routes(ponds[pond]["iri"], pin)]]
                for (s, c), pond in shares.items()]
    for page in [HERE / "figure.html", HERE / "paper/demo.html"]:
        check(replay.browser(list(shares), executable, source_page=page, script=LINKS) == expected,
              "Rendered link mismatch in " + page.name)
    # Require the same release, full IRI, class and tab as in a recorded call.
    reviewed = [url for item in ponds.values() for url in routes(item["iri"], PINS[1])]
    agent = set(html.unescape(url) for url in re.findall(r'href="(http://[^"]+)"',
                                                         bridge.PAGE.read_text(encoding="utf8")))
    shared = sorted(p + "/" + tab for p, item in ponds.items()
                    for tab, url in zip(TABS, routes(item["iri"], PINS[1])) if url in agent)
    if archive:
        rows, _ = bridge.load(archive)
        actual = {bridge.target(r["release"], call) for r in rows for call in r["tool_trace"]}
        check(actual - {None} == agent, "Inspector differs from recorded traces")
        example, = [r for r in rows if r["seed"] == 101 and r["case"] == "K07"]
        calls = example["tool_trace"]
        check([calls[i]["result"]["matches"][0]["id"] for i in range(3)] == ["S024","C005","P03"]
              and bridge.target(example["release"], calls[3]) == routes(ponds["P03"]["iri"], PINS[1])[0]
              and shares["SALE000001", "C14"] == "P03", "Figure 2 example")
        print("Verified the archived S024 example.")
    summary = dict(links_per_language=len(expected)*4, shares_by_pond=dict(Counter(shares.values())),
                   distinct_destinations=len(set(reviewed))*2, shared_with_agent=shared)
    return ponds, summary


def online(ponds):
    from verify_links import PARENT, RELEASE, session, local_get
    check([PARENT, RELEASE] == PINS, "Wrong release pair")

    def data(path, pin, sizes=None):
        raw = local_get("/ontology/data/" + path + "?release_id=" + pin, pin)
        body = gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw
        if sizes is not None:
            check(raw.startswith(b"\x1f\x8b"), "Expected a gzipped relation block")
            sizes.update(gzip_bytes=len(raw), json_bytes=len(body))
        return json.loads(body)

    panels, index = {}, {}
    for pin in PINS:
        check(data("manifest.json", pin)["release_id"] == pin, "Unexpected manifest")
        rows = data("details/csv_ponds/00001.json.gz", pin)["instances"]
        check(len(rows) == len(ponds) and {r["id"] for r in rows} == set(ponds), "Pond mismatch")
        index[pin] = {r["id"]: r for r in rows}
        for row in rows:
            original = ponds[row["id"]]
            check(row["class_iri"] == original["class_iri"] == CLASS and row["iri"] == original["iri"],
                  "Pond IRI mismatch")
            for key in ("source_file", "row_number", "package_sha256"):
                check(row["provenance"][key] == original["provenance"][key], "Provenance mismatch")

    for pond, original in ponds.items():
        parent, child = [index[pin][pond] for pin in PINS]
        check(child["incoming_pages"][:-1] == parent["incoming_pages"], "Unexpected shard change")
        links = []
        sizes, payload = [], Counter()
        for i, path in enumerate(child["incoming_pages"]):
            check(re.fullmatch(r"relations/(csv_ponds/[a-f0-9-]{36}/incoming-\d{5}|"
                               r"csv_l4_bindings/[a-f0-9]{64}/incoming)\.json\.gz", path), "Invalid path")
            part = data(path, RELEASE, payload)
            if i < len(parent["incoming_pages"]):
                check(part == data(path, PARENT), "Original shard changed")
            check(part["instance_iri"] == original["iri"] and part["direction"] == "incoming",
                  "Unexpected object or direction")
            links.extend(e["source_iri"] for e in part["edges"])
            sizes.append(len(part["edges"]))
        check(len(links) == child["incoming_count"] and sum(sizes[:-1]) == parent["incoming_count"],
              "Edge count mismatch")
        panels[pond] = dict(previous=parent["incoming_count"], added=sizes[-1],
                            current=child["incoming_count"], current_chunks=sizes, payload=dict(payload))
        # Keep raw identifiers only in memory for the order check.
        child["_sources"] = links

    for label, pin, compat in (("before", PARENT, False), ("after", RELEASE, False),
                               ("isolated_reader", RELEASE, True), ("restored", RELEASE, False)):
        with session(release=pin, compatible=compat) as chrome:
            for pond in sorted(panels):
                record = panels[pond]
                iri = ponds[pond]["iri"]
                urls = routes(iri, pin)
                record[label] = {t: chrome.visit(url, t, iri, CLASS) for t, url in zip(TABS, urls)}
                print(label, pond, record[label], flush=True)
                if compat and record[label]["relations"]:
                    ids = index[pin][pond]["_sources"]
                    # Include the last original page even for a page-aligned append.
                    total, pages = 0, 0
                    for i in range((record["previous"]-1)//12, (len(ids)+11)//12):
                        page = ids[12*i:12*(i+1)]
                        check(chrome.visit(urls[1]+"&incomingPage="+str(i+1), "relations", iri, CLASS, page),
                              "Unexpected source order")
                        pages += 1
                        total += len(page)
                    record.update(tail_pages=pages, tail_positions=total)
    return panels


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--evidence", type=Path, default=bridge.ARCHIVE if bridge.ARCHIVE.exists() else None)
    parser.add_argument("--browser", default=os.getenv("CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe"))
    args = parser.parse_args()
    objects, summary = offline(args.browser, args.evidence)
    print(summary, flush=True)
    result = dict(pins=PINS, offline=summary)
    if args.live:
        result["live"] = online(objects)
    if args.check:
        saved = audit.read(REPORT)
        check(all(saved[k] == v for k, v in result.items()), "Check differs from recorded outcomes")
        print("Observed outcomes match the report. Native failures are retained.")
    elif args.live:
        REPORT.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n", encoding="utf8", newline="\n")
    if not args.live:
        print("Live destinations not tested.")
    if not args.evidence:
        print("Original call archive not checked. Compared with static agent links only.")
    if args.live:
        for name in ("before", "after", "isolated_reader", "restored"):
            print(name, {tab: sum(p[name][tab] for p in result["live"].values()) for tab in TABS})
