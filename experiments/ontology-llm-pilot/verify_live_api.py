"""Replay the expected API tool paths without model inference."""

import argparse
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from live_api_benchmark import EXPECTED_ARGS, LiveApi, equal
from live_api_cases import CASES


def replay(api, case):
    tools = defaultdict(list)
    events = []
    for step in case["steps"]:
        name, *values = step.split(":")
        if name == "calc":
            calls = [{"operation": op, "values": nums} for op, nums in EXPECTED_ARGS[case["id"]]]
        elif name == "map":
            calls = [{"feature_id": values[0]}]
        else:
            calls = [dict(zip(("kind", "record_id", "target_kind"), values))]
        for args in calls:
            result, _ = api.run(name, args)
            events.append(result)
            tools[name].append(result)

    fields = [result["fields"] for result in tools["read"]]
    related = [[item["id"] for item in result["matches"]] for result in tools["related"]]
    mapped = tools["map"]
    calc = [Decimal(result["value"]) for result in tools["calc"]]
    counts = [result["count"] for result in tools["count"]]
    found = tools["find"]
    result = derive(case["id"], fields, related, mapped, calc, counts, found)
    mismatches = [key for key, value in case["facts"].items() if key not in result or not equal(result[key], value)]
    refs = {event.get("ref") for event in events}
    missing_refs = sorted(set(case["evidence"]) - refs)
    return {"case": case["id"], "passed": not (mismatches or missing_refs),
            "facts": result, "wrong_facts": mismatches, "missing_refs": missing_refs, "evidence": events}


def decimal(value):
    return Decimal(str(value))


def derive(key, fields, related, mapped, calc, counts, found):
    if key == "K01":
        return {"entity": found[0]["matches"][0]["label"]}
    if key == "K02":
        return {"net_weight_kg": fields[0]["net_weight_kg"], "gross_cny": fields[0]["gross_revenue_cny"]}
    if key == "K03":
        return {"settlement_id": related[0][0]}
    if key == "K04":
        return {"found": found[0]["found"], "complete": found[0]["complete"]}
    if key == "K05":
        return {"sale_entity": found[0]["matches"][0]["label"], "settlement_entity": found[1]["matches"][0]["label"]}
    if key == "K06":
        return {"sales": counts[0], "deductions": counts[1], "total": sum(counts)}
    if key == "K07":
        assert related == [["C005"], ["P03"]]
        return {"cohort_id": fields[0]["cohort_id"], "cohort_status": fields[0]["status"], "pond_id": fields[1]["id"]}
    if key == "T01":
        return {"area_m2": mapped[0]["area_m2"], "depth_m": mapped[0]["depth_m"]}
    if key == "T02":
        row = fields[0]
        net = decimal(row["gross_sales_amount_cny"]) - decimal(row["deductions_amount_cny"])
        assert calc[0] == net
        return {"net_cny": net, "matches_record": net == decimal(row["net_amount_cny"])}
    if key == "T03":
        assert related == [["ST004"], ["SD0041"]]
        deductions = decimal(fields[0]["amount_cny"])
        net = decimal(fields[1]["gross_sales_amount_cny"]) - deductions
        assert calc[0] == net
        return {"deductions_cny": deductions, "net_cny": net, "matches_record": net == decimal(fields[1]["net_amount_cny"])}
    if key == "F01":
        return {"nature": mapped[0]["nature"], "area_m2": mapped[0]["area_m2"]}
    if key == "F02":
        return {"do_mg_l": fields[0]["do_mg_l"], "cad_area_m2": mapped[0]["area_m2"],
                "identity_confirmed": fields[0]["pond_id"] == mapped[0]["id"]}
    if key == "F03":
        assert related == [["ST024"], ["C005"]]
        return {"gross_cny": fields[0]["gross_revenue_cny"], "net_cny": fields[1]["net_amount_cny"],
                "species": fields[2]["species_name"], "field_verified": False}
    if key == "S01":
        return {"observed_at": fields[0]["observed_at"], "do_mg_l": fields[0]["do_mg_l"]}
    if key == "S02":
        delta = decimal(fields[1]["do_mg_l"]) - decimal(fields[0]["do_mg_l"])
        assert calc[0] == delta
        return {"delta_do_mg_l": delta, "direction": "下降" if delta < 0 else "上升"}
    if key == "S03":
        ordered = sorted(fields, key=lambda row: row["observed_at"])
        numbers = [decimal(row["do_mg_l"]) for row in ordered]
        return {"ordered_do": numbers, "candidate_count": sum(v < 6 for v in numbers), "season_trend_confirmed": False}
    if key == "A01":
        value = decimal(fields[0]["do_mg_l"])
        return {"do_mg_l": value, "recheck": value < 6}
    if key == "A02":
        diff = decimal(mapped[1]["area_m2"]) - decimal(mapped[0]["area_m2"])
        assert calc[0] == diff
        return {"area_difference_m2": diff, "storage_supported": mapped[0]["depth_m"] is not None}
    if key == "A03":
        ids = [row["id"] for row in fields[1:] if decimal(row["do_mg_l"]) < 6]
        assert fields[0]["result"] == "restored"
        return {"restored_device": fields[0]["device_id"], "low_do_sample": ids[0],
                "causal_link_supported": False, "actions": ["复查上传", "复测溶氧"]}
    if key == "P01":
        return {"count": counts[0]}
    if key == "P02":
        return {"initial_found": found[0]["found"], "final_id": fields[0]["sale_id"],
                "net_weight_kg": fields[0]["net_weight_kg"]}
    if key == "P03":
        row = fields[0]
        assert not found[0]["found"] and related == [["ST004"]]
        net = decimal(row["gross_sales_amount_cny"]) - decimal(row["deductions_amount_cny"])
        delta = net - decimal(row["net_amount_cny"])
        assert calc == [net, delta]
        return {"settlement_id": row["settlement_id"], "variance_cny": delta, "settled": row["status"] == "已结清"}
    if key == "B01":
        return {"device_id": fields[0]["device_id"], "maintenance_result": fields[0]["result"]}
    raise ValueError(f"No verifier for {key}")


def main(output):
    api, controls = LiveApi(), []
    for case in CASES:
        if case["scope"] != "API":
            continue
        try:
            control = replay(api, case)
        except (OSError, KeyError, IndexError, ValueError, AssertionError) as exc:
            control = {"case": case["id"], "passed": False, "error": f"{type(exc).__name__}: {exc}"}
        controls.append(control)
        print(case["id"], control["passed"], flush=True)
    output.write_text(json.dumps(controls, ensure_ascii=False, default=str, indent=2) + "\n", encoding="utf-8")
    if not all(control["passed"] for control in controls):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args().output)
