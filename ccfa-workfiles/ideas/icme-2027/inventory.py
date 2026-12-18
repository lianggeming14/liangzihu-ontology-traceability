"""Read the public aquaculture snapshot and audit the proposed study population.

This only counts existing records and reconciles worked examples. It does not
create predictions, train models, query production services or write data.
"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip
import json
from pathlib import Path


DETAILS = (Path(__file__).resolve().parents[3] / "ontology-platform" / "docs"
           / "fish" / "ontology-review" / "data" / "details")
BATCH = "a4d78be79a83ac2516ac2742a17222589940c85e3dd9190134c3e0ff799b4524"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(table):
    paths = sorted((DETAILS / ("csv_" + table)).glob("*.json.gz"))
    require(paths, f"Missing public shards for {table}")
    seen = set()
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            data = json.load(stream)
        for item in data["instances"]:
            key = item["id"]
            require(item["batch_id"] == BATCH and item["table"] == "csv_" + table,
                    f"Unexpected source in {path.name}")
            require(key not in seen, f"Duplicate {table}/{key}")
            seen.add(key)
            record = {p["field"]: p["value"] for p in item["properties"]}
            require(record["id"] == key, f"Inconsistent key {key}")
            yield record


def indexed(table):
    return {r["id"]: r for r in rows(table)}


def audit(include_pairs=False):
    feeds = indexed("feeding_events")
    occupancy = list(rows("pond_cohort_occupancy"))
    by_obs = defaultdict(list)
    for f in feeds.values():
        by_obs[f["water_observation_id"]].append(f)
        require(any(x["cohort_id"] == f["cohort_id"] and x["pond_id"] == f["pond_id"]
                    and x["entered_at"] <= f["occurred_at"] < x["left_at"] for x in occupancy),
                f"Outside recorded occupancy: {f['id']}")

    contexts, links, offsets, pair_types, combinations = (Counter() for _ in range(5))
    pair_dates, found = set(), set()
    pairs = []
    simultaneous = defaultdict(list)
    paired_kg = defaultdict(Decimal)
    for w in rows("water_observations"):
        ctx = w["measurement_context"]
        contexts[ctx] += 1
        linked = sorted(by_obs.get(w["id"], []), key=lambda f: f["cohort_id"])
        if not linked:
            continue
        found.add(w["id"])
        links[ctx] += len(linked)
        require(len(linked) <= 2, "Recheck the pair definition")
        for f in linked:
            require(f["pond_id"] == w["pond_id"] and f["occurred_at"] == w["observed_at"],
                    f"Unexpected observation link: {f['id']}")
            delay = datetime.fromisoformat(w["recorded_at"]) - datetime.fromisoformat(f["occurred_at"])
            offsets[delay.total_seconds()] += 1
        if len(linked) != 2:
            continue
        a, b = linked
        require(all(a[k] == b[k] for k in ("species_id", "product_batch_id", "device_id")),
                "Pair differs in species, feed lot or feeder")
        require(a["cohort_id"] != b["cohort_id"] and Decimal(a["quantity_kg"]) != Decimal(b["quantity_kg"]),
                "Recheck paired quantities")
        pair_types[ctx] += 1
        pair_dates.add(w["observed_at"][:10])
        combinations[a["cohort_id"] + "/" + b["cohort_id"]] += 1
        amounts = tuple(Decimal(f["quantity_kg"]) for f in linked)
        simultaneous[w["observed_at"]].append(
            (ctx, w["pond_id"], amounts, Decimal(w["do_mg_l"])))
        if ctx == "pond":
            for f in linked:
                paired_kg[f["cohort_id"]] += Decimal(f["quantity_kg"])
        pairs.append({"water": w["id"], "context": ctx, "time": w["observed_at"],
                      "feeds": [a["id"], b["id"]], "kg": [a["quantity_kg"], b["quantity_kg"]],
                      "oxygen_mg_l": w["do_mg_l"]})
    require(found == by_obs.keys(), "Unresolved observation links")
    # Check whether the two ponds provide independent variation in the feeding data.
    shared_slots, distinct_amounts = [], set()
    for stamp, group in simultaneous.items():
        require(len(group) == 2 and {x[1] for x in group} == {"P02", "P03"},
                "Expected paired recordings from both ponds")
        left, right = group
        require(left[0] == right[0] and left[2] == right[2],
                "The two pond ledgers no longer match")
        if left[0] == "pond":
            distinct_amounts.add(left[2])
            shared_slots.append((stamp, left[3] == right[3]))

    # This sample-to-feeding join diagnoses temporal overlap, not actual use of a test.
    samples = indexed("water_samples")
    lab = list(rows("water_test_results"))
    reports = defaultdict(set)
    for result in lab:
        reports[result["sample_id"]].add(result["reported_at"])
    require(all(len(reports[s]) == 1 for s in samples), "Mixed reporting times")
    windows = defaultdict(list)
    for sid, sample in samples.items():
        windows[sample["pond_id"]].append((sid, sample["sampled_at"], min(reports[sid])))
    overlaps = [(f["id"], sid) for f in feeds.values()
                for sid, start, end in windows[f["pond_id"]] if start <= f["occurred_at"] < end]

    harvests, sales = indexed("harvests"), indexed("sale_items")
    allocations = list(rows("harvest_sale_allocations"))
    by_item = defaultdict(list)
    for x in allocations:
        h, item = harvests[x["harvest_id"]], sales[x["sale_item_id"]]
        require(h["cohort_id"] == x["cohort_id"] and h["pond_id"] == x["pond_id"]
                and h["species_id"] == item["species_id"] and item["grade"] == x["grade"],
                f"Inconsistent harvest or sale: {x['id']}")
        by_item[item["id"]].append(x)
    for key, item in sales.items():
        require(sum(Decimal(x["allocated_net_weight_kg"]) for x in by_item[key])
                == Decimal(item["net_weight_kg"]), f"Weight mismatch: {key}")

    # A single documented split, not a general rule for mixtures or biological growth.
    transfers, branches = indexed("transfer_events"), list(rows("transfer_allocations"))
    require(len(transfers) == 1, "Revisit the single-split illustration")
    split = transfers["TR000001"]
    before, after = feeds["FEED001573"], feeds["FEED001574"]
    require(all(before[k] == after[k] for k in ("cohort_id", "pond_id", "quantity_kg",
                                               "product_batch_id", "cost_cny")), "Pair changed")
    require(before["cohort_id"] == split["source_cohort_id"]
            and before["occurred_at"] < split["occurred_at"] < after["occurred_at"],
            "Transfer does not separate feedings")
    require(branches and all(x["transfer_event_id"] == split["id"]
                             and x["occurred_at"] < after["occurred_at"] for x in branches),
            "Unexpected transfer allocation")
    children = {x["target_cohort_id"] for x in branches}
    example = by_item["SI000001"]
    masses = defaultdict(Decimal)
    for x in example:
        require(harvests[x["harvest_id"]]["occurred_at"] > after["occurred_at"],
                "Example harvest predates a feeding")
        masses[x["cohort_id"]] += Decimal(x["allocated_net_weight_kg"])
    parent = masses[before["cohort_id"]]
    child_mass = sum(masses[k] for k in children)
    lineage = children | {before["cohort_id"]}
    related = [x for x in allocations if x["cohort_id"] in lineage]
    related_items = {x["sale_item_id"] for x in related}
    require(all(harvests[x["harvest_id"]]["occurred_at"] > after["occurred_at"] for x in related)
            and all({x["cohort_id"] for x in by_item[key]} >= lineage for key in related_items),
            "Recheck the sale coverage of this split")
    sold = {c: sum(Decimal(x["allocated_net_weight_kg"]) for x in related
                   if x["cohort_id"] == c) for c in sorted(lineage)}
    result = {
        "batch": BATCH, "feed_rows": len(feeds), "occupancies": len(occupancy),
        "water_slots": dict(contexts), "water_links": dict(links),
        "unique_linked_observations": len(found), "paired_observations": len(pairs),
        "pair_contexts": dict(pair_types), "pair_cohorts": dict(combinations),
        "matched_pond_timestamps": len(shared_slots),
        "matched_pond_days": len({s[:10] for s, _ in shared_slots}),
        "matched_pond_distinct_quantity_pairs": len(distinct_amounts),
        "matched_pond_equal_oxygen": sum(same for _, same in shared_slots),
        "matched_pond_different_oxygen": sum(not same for _, same in shared_slots),
        "paired_pond_feed_kg": {c: str(k) for c, k in paired_kg.items()},
        "pair_calendar_days": len(pair_dates), "record_delay_seconds_per_feed": dict(offsets),
        "lab_samples": len(samples), "lab_results": len(lab),
        "feeds_between_sampling_and_reporting": len({k for k, _ in overlaps}),
        "samples_in_these_intervals": len({s for _, s in overlaps}),
        "harvests": len(harvests), "sale_items": len(sales), "allocations": len(allocations),
        "sale_items_with_six_ponds": sum(len({x["pond_id"] for x in v}) == 6 for v in by_item.values()),
        "split_lineage_sale_items": len(related_items),
        "split_lineage_sold_kg": {c: str(k) for c, k in sold.items()},
        "example_pair": next(x for x in pairs if x["water"] == "O2_166_07"),
        "split": {"time": split["occurred_at"], "feed_kg_each": before["quantity_kg"],
                  "times": [before["occurred_at"], after["occurred_at"]],
                  "children": sorted(children)},
        "SI000001_kg": {"by_cohort": {k: str(v) for k, v in masses.items()},
                        "total": sales["SI000001"]["net_weight_kg"],
                        "pre_split_lineage": str(parent + child_mass),
                        "post_split_lineage": str(parent), "difference": str(child_mass)},
    }
    if include_pairs:
        result["review_pairs_not_model_inputs"] = pairs
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", action="store_true", help="Include paired source locators for review")
    print(json.dumps(audit(parser.parse_args().pairs), indent=2, ensure_ascii=False))
