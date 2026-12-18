"""Compare resolved outgoing (subject, predicate, object) IRIs in two offline releases.

Requires the local publication directories, not just the aggregate network export.
Read only except for triple_check.json, which --check leaves untouched.
"""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
from sys import intern

from system_audit import FISH, PLATFORM, RELEASE, check, read


REPORT = Path(__file__).with_suffix(".json")
RELEASES = PLATFORM / ".runtime/local-server/releases"


def asset(folder, manifest, key):
    meta = manifest["files"][key]
    raw = (folder / key).read_bytes()
    check(len(raw) == meta["bytes"] and sha256(raw).hexdigest() == meta["sha256"],
          "Asset differs from release manifest: " + key)
    return raw


def ledger(manifest, batch):
    """The paper's original detail files are checked against the parent release."""
    source, = [b for b in manifest["csv_batches"] if b["package_sha256"] == batch]
    files = sorted(FISH.glob("details/csv_*/*.json.gz"))
    keys = {p.relative_to(FISH.parent).as_posix() for p in files}
    check(keys == {k for k in manifest["files"] if k.startswith("data/details/csv_")},
          "Incomplete original detail export")
    tables = {p.parent.name for p in files}
    check(len(tables) == source["source_tables"], "Missing tables")
    ids, triples = set(), set()
    resolved = unresolved = 0
    for key in sorted(keys):
        payload = json.loads(gzip.decompress(asset(FISH.parent, manifest, key)))
        for obj in payload["instances"]:
            subject = intern(obj["iri"])
            check(subject not in ids and obj["batch_id"] == batch == obj["provenance"]["package_sha256"],
                  "Duplicate subject or wrong batch")
            ids.add(subject)
            check(len(obj["outgoing"]) == obj["outgoing_count"], "Incomplete outgoing edges")
            unresolved += len(obj["unresolved_relations"])
            for edge in obj["outgoing"]:
                if edge["resolution"] == "resolved":
                    resolved += 1
                    triples.add((subject, intern(edge["iri"]), intern(edge["target_iri"])))
    check(len(ids) == source["instances"] and resolved + unresolved == source["relations"],
          "Incomplete ledger")
    check(all(t in ids for _, _, t in triples), "Resolved target outside ledger")
    return triples, dict(tables=len(tables), shards=len(keys), instances=len(ids),
                         resolved_records=resolved, unresolved_excluded=unresolved,
                         unique_triples=len(triples))


def network(folder, manifest, batch_prefix, import_prefix):
    """Read the observed instance pages, ignoring schema edges and inverse lists."""
    net = json.loads(asset(folder, manifest, "data/ontology-network.json"))
    original, imported = set(), set()
    pages, groups, links = Counter(), Counter(), Counter()
    targets = defaultdict(set)
    seen = set()
    for edge in net["edges"]:
        if edge["kind"] != "observed":
            continue
        if edge["source"].startswith(batch_prefix):
            group, triples = "original", original
        elif edge["source"].startswith(import_prefix):
            group, triples = "imported", imported
        else:
            continue
        eid = edge["id"]
        check(eid not in seen, "Duplicate group")
        seen.add(eid)
        groups[group] += 1
        index = net["relation_index"][eid]
        count = 0
        for i, page in enumerate(index["pages"], 1):
            key = f"data/network-relations/{eid}/{i:05}.json"
            check(page["path"] == key and page["sha256"] == manifest["files"][key]["sha256"],
                  "Unexpected page in relation index")
            data = json.loads(asset(folder, manifest, key))
            check(data["edge_id"] == eid and len(data["items"]) == page["count"], "Bad page")
            pages[group] += 1
            for item in data["items"]:
                check(item["direction"] == "outgoing" and item["source_class_iri"] == edge["source"]
                      and item["target_class_iri"] == edge["target"]
                      and item["predicate"] == edge["predicate"], "Wrong instance group")
                triple = (intern(item["source_iri"]), intern(item["predicate"]), intern(item["target_iri"]))
                prefix = batch_prefix if group == "original" else import_prefix
                check(triple[0].startswith(prefix + "instance:") and triple[1].startswith(prefix + "relation:"),
                      "Wrong source or predicate namespace")
                check(triple not in triples, "Duplicate instance triple")
                triples.add(triple)
                count += 1
                if group == "imported" and triple[2].startswith(batch_prefix):
                    role = item["target_class_iri"].removeprefix(batch_prefix + "class:")
                    links[role] += 1
                    targets[role].add(triple[2])
        check(count == index["count"] == edge["count"], "Incomplete relation group")
    summary = dict(release_id=folder.name, original_groups=groups["original"],
                   original_pages=pages["original"], original_triples=len(original),
                   imported_groups=groups["imported"], imported_pages=pages["imported"],
                   imported_triples=len(imported), imported_to_original_by_target_class=dict(links),
                   distinct_original_targets_by_class={k: len(v) for k, v in targets.items()})
    return original, summary


def compare(releases):
    publication = read(RELEASE)
    before, after = [releases / publication[k] for k in ("expected_parent", "release_id")]
    parent, child = [read(d / "data/manifest.json") for d in (before, after)]
    batch = parent["active_csv_batch"]
    check(batch == child["active_csv_batch"] == read(FISH / "manifest.json")["active_csv_batch"],
          "Wrong source batch")
    check(not parent.get("l4_batches"), "Expected a pre-import parent")
    overlay, = child["l4_batches"]
    prefixes = ("urn:lzo:csv-batch:v1:" + batch + ":", "urn:lzo:local-server:v1:" + overlay["batch_id"] + ":")
    source, ledger_info = ledger(parent, batch)
    old, old_info = network(before, parent, *prefixes)
    new, new_info = network(after, child, *prefixes)
    differences = dict(before_only=len(old - new), after_only=len(new - old),
                       ledger_only_vs_before=len(source - old), before_only_vs_ledger=len(old - source),
                       ledger_only_vs_after=len(source - new), after_only_vs_ledger=len(new - source))
    return dict(scope="Published observed outgoing instance IRIs, grouped by source batch",
                original_batch=batch, imported_batch=overlay["batch_id"],
                ledger=ledger_info, before=old_info, after=new_info,
                common_original_triples=len(old & new), original_differences=differences)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--releases", type=Path, default=RELEASES, help="Directory of pinned local releases")
    parser.add_argument("--check", action="store_true", help="Compare without writing")
    args = parser.parse_args()
    result = compare(args.releases)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    if args.check:
        check(result == read(REPORT), "Results differ from saved summary")
        print("Matched triple_check.json")
    else:
        REPORT.write_text(text, encoding="utf-8", newline="\n")
