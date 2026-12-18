"""Rebuild hourly occupancy on entry days in the frozen simulated ledger.

Use local calendar dates (UTC+8) on which any stay in a pond begins. Include
every stay overlapping that day. Each point is a pond observation in mg/L at
the indicated hour. Eligibility means entered_at <= observed_at < left_at,
without a harvest cutoff. This tests recorded occupancy, not physical arrival.

Each switch copies the donor's markings to another stay in the same pond-day.
The underlying 24-point series is shared. Only equal sets of eligible hours
allow the markings to stay. "New" means entering on that day, "existing"
means already present before midnight. Hour totals count repeated copies.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, timezone
from itertools import permutations
import json
from math import isfinite
from pathlib import Path

from inventory import indexed, require, rows


OUTPUT = Path(__file__).with_suffix(".json")
LOCAL = timezone(timedelta(hours=8))


def timestamp(value):
    stamp = datetime.fromisoformat(value)
    require(stamp.tzinfo == LOCAL, f"Expected UTC+8 in {value}")
    return stamp


def pond_days(stays, observations):
    """Index only the selected pond-days. Reject ambiguous or incomplete series."""
    buckets = {(s["pond_id"], timestamp(s["entered_at"]).date()): {} for s in stays}
    for w in observations:
        if w["measurement_context"] != "pond":
            continue
        t = timestamp(w["observed_at"])
        bucket = buckets.get((w["pond_id"], t.date()))
        if bucket is None:
            continue
        require(t.time() == time(t.hour) and t.hour not in bucket,
                f"Duplicate or off-hour sample {w['id']}")
        oxygen = float(w["do_mg_l"])
        require(isfinite(oxygen), f"Invalid oxygen in {w['id']}")
        bucket[t.hour] = (t, oxygen, w["id"])
    for key, bucket in buckets.items():
        require(len(bucket) == 24, f"Incomplete series for {key}")
    return buckets


def build_days(stays, buckets):
    by_pond = defaultdict(list)
    for s in stays:
        start, end = timestamp(s["entered_at"]), timestamp(s["left_at"])
        require(start < end, f"Empty stay {s['id']}")
        by_pond[s["pond_id"]].append((s["cohort_id"], start, end))

    days = []
    for pond, day in sorted(buckets, key=lambda key: (key[1], key[0])):
        midnight = datetime.combine(day, time.min, LOCAL)
        series = [buckets[pond, day][h] for h in range(24)]
        group = []
        for cohort, start, end in sorted(by_pond[pond]):
            if start >= midnight + timedelta(days=1) or end <= midnight:
                continue
            hours = [t.hour for t, _, _ in series if start <= t < end]
            group.append(dict(cohort=cohort, entered=start.isoformat(),
                              left=end.isoformat(), hours=hours))
        require(len({s["cohort"] for s in group}) == len(group),
                f"Ambiguous cohort selection on {pond} {day}")
        days.append(dict(pond=pond, day=day.isoformat(),
                         oxygen=[value for _, value, _ in series], stays=group))
    return days


def summarize(days):
    """Compare ordered pairs within each bucket, counting excess and omission separately."""
    totals = Counter()
    directions = defaultdict(Counter)
    for day in days:
        stays = day["stays"]
        totals["pond_days"] += 1
        totals["observations"] += len(day["oxygen"])
        totals["stay_days"] += len(stays)
        totals["candidate_hours"] += len(day["oxygen"]) * len(stays)
        totals["eligible_hours"] += sum(len(s["hours"]) for s in stays)
        masks = [("new" if s["entered"][:10] == day["day"] else "existing",
                  set(s["hours"])) for s in stays]
        for (source, old), (target, wanted) in permutations(masks, 2):
            excess, missing = old - wanted, wanted - old
            delta = dict(switches=1, water_reusable=1, valid=int(old == wanted),
                         invalid=int(old != wanted), excess_switches=int(bool(excess)),
                         missing_switches=int(bool(missing)), excess_hours=len(excess),
                         missing_hours=len(missing))
            totals.update(delta)
            directions[f"{source}_to_{target}"].update(delta)
    return dict(totals, by_direction=dict(directions))


def allocation_times(stays, buckets):
    """Vary only the lower bound for each split child in the same local day."""
    events = indexed("transfer_events")
    split = {(s["pond_id"], s["cohort_id"]): s for s in stays
             if s["entry_reason"] == "split_transfer"}
    changes = []
    overrides = {}
    for a in rows("transfer_allocations"):
        key = a["target_pond_id"], a["target_cohort_id"]
        s = split[key]
        event = events[a["transfer_event_id"]]
        start, allocated = timestamp(s["entered_at"]), timestamp(a["occurred_at"])
        require(s["id"] not in overrides and timestamp(event["occurred_at"]) == start
                and allocated.date() == start.date() and start < allocated,
                f"Review split timing for {a['id']}")
        overrides[s["id"]] = a["occurred_at"]
        series = buckets[key[0], start.date()]
        removed = [series[h][2] for h in range(24) if start <= series[h][0] < allocated]
        changes.append(dict(pond=key[0], cohort=key[1], stay=s["id"], event=event["id"],
                            allocation=a["id"], entered=s["entered_at"],
                            allocated=a["occurred_at"], excluded_observations=removed))
    require(len(changes) == len(split) == 2, "Review the two split children")
    altered = [dict(s, entered_at=overrides.get(s["id"], s["entered_at"])) for s in stays]
    return dict(rule="Use transfer_allocations.occurred_at for split entry only.",
                changes=changes, counts=summarize(build_days(altered, buckets)))


def audit():
    stays = list(rows("pond_cohort_occupancy"))
    buckets = pond_days(stays, rows("water_observations"))
    days = build_days(stays, buckets)
    return dict(days=days, counts=summarize(days), sensitivity=allocation_times(stays, buckets))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the saved JSON without writing")
    args = parser.parse_args()
    report = audit()
    if args.check:
        require(json.loads(OUTPUT.read_bytes()) == report, "Stale entry_days.json")
    else:
        text = json.dumps(report, indent=2, allow_nan=False) + "\n"
        OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    for name, counts in (("registered", report["counts"]), ("allocation", report["sensitivity"]["counts"])):
        print(name, json.dumps({k: v for k, v in counts.items() if k != "by_direction"}))
