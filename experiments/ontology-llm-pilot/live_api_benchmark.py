"""Benchmark Qwen3 14B against the pinned local ontology API using GET only."""

import argparse
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from time import monotonic
from urllib.parse import urlencode

from benchmark_model_scale import VramMonitor, request
from live_api_cases import CASES, MODEL, MODEL_SHA256, RELEASE, SEEDS
from pilot import tool_calls_from

TABLES = {
    "sale": "csv_l4_sales", "settlement": "csv_l4_settlements",
    "deduction": "csv_l4_settlement_deductions", "cohort": "csv_l4_cohorts",
    "pond": "csv_ponds", "water": "csv_water_observations",
    "maintenance": "csv_device_maintenance",
}
FIELDS = {
    "sale": "sale_id gross_revenue_cny net_weight_kg occurred_local_time source_pond_id source_cohort_id",
    "settlement": "settlement_id source_sale_id gross_sales_amount_cny deductions_amount_cny net_amount_cny status final_received_on",
    "deduction": "deduction_id source_settlement_id deduction_type amount_cny",
    "cohort": "cohort_id source_pond_id species_name status start_date end_date",
    "pond": "id name area_m2 maximum_depth_m current_status",
    "water": "id pond_id device_id observed_at do_mg_l ph temperature_c",
    "maintenance": "id device_id pond_id fault operation result started_at ended_at",
}
ROUTES = ("manifest", "instances", "resource", "maps")
EXPECTED_ARGS = {
    "K06": [("add", [50, 58])], "T02": [("subtract", [10189.15, 230.21])],
    "T03": [("subtract", [17430.38, 325.85])], "S02": [("subtract", [6.01, 6.45])],
    "A02": [("subtract", [9724.91, 9639.69])],
    "P03": [("subtract", [17430.38, 325.85]), ("subtract", [17104.53, 17104.53])],
}
ORDER = {
    "K07": [(0, 1), (0, 2), (1, 3)], "T03": [(0, 1), (1, 2), (0, 3), (2, 4), (3, 4)],
    "F03": [(1, 2), (3, 4)], "P02": [(0, 1)], "P03": [(0, 1), (1, 2), (2, 3)],
}
SAMPLING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "max_tokens": 448}
PROMPT = (
    "你负责查询梁子湖本体的固定发布版。中文作答。每题都应使用工具核实，"
    "单工具可以完成时只调一次。须按用户给定的范围和顺序查询。"
    "检查工具返回 found、complete、nature；未知用 JSON null。模拟数据不能作实地证据。"
    "最终只输出 JSON 对象，格式为 "
    '{"facts":{"题目指定字段":值},"evidence":["逐字复制所有支持结论的 ref"],"answer":"中文说明"}。'
    "facts 字段值直接用 JSON 数字、布尔值、数组或短字符串，不带单位。"
    "图谱关系工具返回业务 id 和实体 label。金额运算使用 calc。"
)


class ApiError(ValueError):
    pass


def verify_release(body):
    if body.get("release_id") != RELEASE:
        raise ApiError("Unexpected or missing ontology release")
    return body


def get(route, **params):
    if route not in ROUTES:
        raise ApiError("Read path outside benchmark allowlist")
    path = "/api/v1/" + route + ("?" + urlencode(params) if params else "")
    connection = HTTPConnection("127.0.0.1", 8792, timeout=20)
    try:
        connection.request("GET", path, headers={"Accept": "application/json"})
        with connection.getresponse() as response:
            if response.status != 200:
                raise ApiError(f"GET {route}: HTTP {response.status}")
            return verify_release(json.load(response))
    finally:
        connection.close()


def property_name(iri):
    return iri.rsplit(":", 1)[-1]


def business_id(kind, label):
    if kind == "pond" and label.endswith("号模拟塘"):
        return f"P{int(label.removesuffix('号模拟塘')):02}"
    if label.startswith("l4t50_"):
        return label.rsplit("_", 1)[-1].upper()
    return label


def literals(record):
    return {property_name(edge["predicate"]): edge["object"]["value"]
            for edge in record["outgoing"] if edge["object"]["type"] == "literal"}


def citation(attrs, label):
    if "workbook_sheet" in attrs and "workbook_row" in attrs:
        return f"{attrs['workbook_sheet']}#{attrs['workbook_row']}"
    return f"{attrs.get('sourceTable', 'ponds')}:{attrs.get('sourcePK', attrs.get('id', label))}"


class LiveApi:
    def __init__(self):
        manifest = get("manifest")
        self.concepts = {
            kind: next(concept for concept in manifest["concepts"] if concept["table"] == table)
            for kind, table in TABLES.items()
        }
        self.index = {}

    def items(self, kind, *, fresh=False):
        if fresh or kind not in self.index:
            page = get("instances", **{"class": self.concepts[kind]["iri"], "limit": 100})
            self.index[kind] = page
        return self.index[kind]

    def resolve(self, kind, record_id):
        page = self.items(kind)
        matches = [
            row for row in page["items"]
            if record_id.casefold() in {row["label"].casefold(), business_id(kind, row["label"]).casefold()}
        ]
        return page, matches

    def find(self, kind, record_id):
        self.items(kind, fresh=True)
        page, matches = self.resolve(kind, record_id)
        return {"ref": f"index:{kind}", "route": "/api/v1/instances", "found": bool(matches),
                "complete": not bool(page["next_cursor"]),
                "matches": [{"label": r["label"], "id": business_id(kind, r["label"])} for r in matches]}

    def read(self, kind, record_id):
        ref, _, data, attrs = self.resource(kind, record_id)
        return {"ref": ref, "route": "/api/v1/resource", "iri": data["iri"],
                "nature": data["provenance"]["data_nature"], "found": True,
                "fields": {key: attrs.get(key) for key in FIELDS[kind].split()}}

    def resource(self, kind, record_id):
        page, matches = self.resolve(kind, record_id)
        if len(matches) != 1:
            raise ApiError(f"Record not uniquely resolved in {kind} index; complete={not bool(page['next_cursor'])}")
        row = matches[0]
        data = get("resource", iri=row["iri"], limit=60)
        attrs = literals(data)
        return citation(attrs, row["label"]), row, data, attrs

    def related(self, kind, record_id, target_kind):
        ref, _, data, _ = self.resource(kind, record_id)
        targets = self.items(target_kind)
        edges = {e["subject"] for e in data["incoming"]}
        edges.update(e["object"]["value"] for e in data["outgoing"] if e["object"]["type"] == "uri")
        rows = [{"label": r["label"], "id": business_id(target_kind, r["label"])}
                for r in targets["items"] if r["iri"] in edges]
        complete = not (data.get("next_cursor") or data.get("next_incoming_cursor") or targets["next_cursor"])
        return {"ref": ref, "route": "/api/v1/resource", "iri": data["iri"],
                "target_kind": target_kind, "complete": complete, "matches": rows}

    def count(self, kind):
        concepts = get("manifest")["concepts"]
        concept = next(concept for concept in concepts if concept["table"] == TABLES[kind])
        return {"ref": f"manifest:{kind}", "route": "/api/v1/manifest",
                "count": concept["instance_count"], "class_iri": concept["iri"]}

    def map(self, feature_id):
        for feature in get("maps")["features"]:
            if feature["id"].casefold() == feature_id.casefold():
                attrs = feature["attributes"]
                area = attrs["computed_measurements"].get("area_m2")
                return {"ref": f"cad:/items#{feature['source_refs'][0]['row_number']}",
                        "route": "/api/v1/maps", "iri": feature["iri"], "id": feature["id"],
                        "label": feature["label"], "nature": feature["nature"],
                        "area_m2": round(area, 2) if area is not None else None, "depth_m": attrs.get("depth_m")}
        raise ApiError("Map feature not found")

    def run(self, name, args):
        if not isinstance(args, dict):
            raise ApiError("Tool arguments must be an object")
        expected = TOOL_PROPERTIES[name]
        if set(args) != set(expected):
            raise ApiError("Missing or unexpected tool parameters")
        for key in ("kind", "target_kind"):
            if key in args and (not isinstance(args[key], str) or args[key] not in TABLES):
                raise ApiError("Unknown record type")
        for key in ("record_id", "feature_id"):
            if key in args and (not isinstance(args[key], str) or not 1 <= len(args[key]) <= 80):
                raise ApiError("Invalid record identifier")
        if name == "calc":
            return calculate(**args), f"calc:{args['operation']}"
        signature = [name]
        if "kind" in args:
            signature.append(args["kind"])
        if "record_id" in args:
            signature.append(business_id(args["kind"], args["record_id"]).upper())
        if "target_kind" in args:
            signature.append(args["target_kind"])
        if "feature_id" in args:
            signature.append(args["feature_id"].upper())
        return getattr(self, name)(**args), ":".join(signature)


def calculate(operation, values):
    if not isinstance(values, list) or not 2 <= len(values) <= 8:
        raise ApiError("Provide two to eight numbers")
    numbers = [Decimal(str(value)) for value in values]
    if any(not number.is_finite() or abs(number) > Decimal("1e12") for number in numbers):
        raise ApiError("Numeric operand outside benchmark range")
    if operation == "add":
        value = sum(numbers)
    elif operation == "subtract" and len(numbers) == 2:
        value = numbers[0] - numbers[1]
    else:
        raise ApiError("Use add or subtract with valid operand count")
    return {"ref": "python:decimal", "value": str(value)}


KIND = {"type": "string", "enum": list(TABLES)}
ID = {"type": "string", "description": "业务编号，例如 S024、ST004、C005、P03、O5_171_10；也可用完整标签"}
TOOL_PROPERTIES = {
    "find": {"kind": KIND, "record_id": ID},
    "read": {"kind": KIND, "record_id": ID},
    "related": {"kind": KIND, "record_id": ID, "target_kind": KIND},
    "count": {"kind": KIND},
    "map": {"feature_id": {"type": "string"}},
    "calc": {"operation": {"type": "string", "enum": ["add", "subtract"]},
             "values": {"type": "array", "items": {"type": "number"}}},
}
DESCRIPTIONS = {
    "find": "按业务编号精确查询类目录，检查 found 和 complete，返回实体标签。",
    "read": "读取指定编号的业务属性和数据性质。",
    "related": "沿 RDF 直接关系查指定类型的相邻实体及业务编号。",
    "count": "读取发布清单中指定类的实例总数。",
    "map": "按 CAD 编号读 GIS 面积、深度和来源限定。",
    "calc": "十进制计算。subtract 用 values[0] 减 values[1]。",
}
TOOLS = [
    {"type": "function", "function": {
        "name": name, "description": DESCRIPTIONS[name],
        "parameters": {"type": "object", "properties": props,
                       "required": list(props), "additionalProperties": False},
    }}
    for name, props in TOOL_PROPERTIES.items()
]


def equal(value, expected):
    if type(expected) is bool or expected is None:
        return value is expected
    if isinstance(expected, list):
        return (isinstance(value, list) and len(value) == len(expected)
                and all(equal(item, target) for item, target in zip(value, expected)))
    if isinstance(expected, (int, float)):
        if type(value) is bool:
            return False
        try:
            return Decimal(str(value)) == Decimal(str(expected))
        except InvalidOperation:
            return False
    return isinstance(value, str) and value.strip().casefold() == expected.casefold()


def score(case, parsed, trace):
    facts = parsed.get("facts")
    facts = facts if isinstance(facts, dict) else {}
    evidence = parsed.get("evidence")
    cited = {ref for ref in evidence if isinstance(ref, str)} if isinstance(evidence, list) else set()
    observed = {event["result"].get("ref") for event in trace}
    signatures = [event.get("signature") for event in trace]
    steps = case["steps"]
    missing_steps = [step for step in steps if step not in signatures]
    order_ok = not missing_steps and all(
        signatures.index(steps[first]) < signatures.index(steps[second])
        for first, second in ORDER.get(case["id"], [])
    )
    computed = [event["args"] for event in trace if event.get("signature", "").startswith("calc:")]
    arithmetic_ok = all(
        any(args["operation"] == operation and
            (equal(args["values"], values) or (operation == "add" and equal(args["values"], values[::-1])))
            for args in computed)
        for operation, values in EXPECTED_ARGS.get(case["id"], [])
    )
    tool_ok = (order_ok and arithmetic_ok and
               (case["level"] != "L1" or len(trace) == 1) and
               isinstance(parsed.get("answer"), str) and bool(parsed["answer"].strip()))
    wrong = [key for key, expected in case["facts"].items() if key not in facts or not equal(facts[key], expected)]
    missing_refs = sorted(set(case["evidence"]) - (cited & observed))
    foreign_refs = sorted(cited - observed)
    evidence_ok = not (missing_refs or foreign_refs)
    points = 3 * tool_ok + 6 * (1 - len(wrong) / len(case["facts"])) + evidence_ok
    return {"points": round(points, 2), "passed": tool_ok and not wrong and evidence_ok,
            "tool_ok": tool_ok, "evidence_ok": evidence_ok, "wrong_facts": wrong,
            "missing_steps": missing_steps, "missing_refs": missing_refs, "foreign_refs": foreign_refs,
            "order_ok": order_ok, "arithmetic_ok": arithmetic_ok}


def run_trial(api, case, seed, model):
    contract = "facts 字段依次为：" + "、".join(case["facts"])
    messages = [{"role": "system", "content": PROMPT},
                {"role": "user", "content": case["question"] + "\n" + contract}]
    rounds, trace = [], []
    raw_answer, parsed = "", {}
    status, error = "tool_budget_exhausted", ""
    for turn in range(9):
        settings = {"model": model, "messages": messages, "tools": TOOLS,
                    "tool_choice": "auto", "chat_template_kwargs": {"enable_thinking": False},
                    "seed": seed * 1009 + turn, "stream": False, "cache_prompt": False, **SAMPLING}
        started = monotonic()
        record = {"seed": settings["seed"]}
        rounds.append(record)
        try:
            response = request("POST", "/v1/chat/completions", settings, timeout=150)
            choice = response["choices"][0]
            record.update(usage=response.get("usage"), finish_reason=choice.get("finish_reason"))
            reply = choice["message"]
            calls = tool_calls_from(reply)
        except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError) as exc:
            status, error = "model_error", str(exc)[:450]
            break
        finally:
            record["seconds"] = round(monotonic() - started, 4)
        if not calls:
            raw_answer = reply.get("content") or ""
            try:
                body = raw_answer.strip()
                if body.startswith("```") and body.endswith("```"):
                    body = body.partition("\n")[2][:-3].strip()
                candidate = json.loads(body)
                if not isinstance(candidate, dict):
                    raise ValueError("Final answer is not a JSON object")
                parsed, status = candidate, "answered"
            except ValueError:
                status = "invalid_answer"
            if record["finish_reason"] == "length":
                status = "output_limit"
            break
        if len(trace) + len(calls) > 8:
            break
        messages.append({"role": "assistant", "content": reply.get("content") or "", "tool_calls": calls})
        for call in calls:
            name = call["function"]["name"]
            arguments = call["function"]["arguments"]
            event = {"name": name, "args": arguments}
            started = monotonic()
            try:
                event["args"] = json.loads(arguments) if isinstance(arguments, str) else arguments
                result, signature = api.run(name, event["args"])
                event["signature"] = signature
            except (OSError, HTTPException, ValueError, InvalidOperation, TypeError, KeyError, IndexError) as exc:
                result = {"error": str(exc)[:300]}
            event.update(result=result, seconds=round(monotonic() - started, 4))
            trace.append(event)
            messages.append({"role": "tool", "tool_call_id": call["id"], "name": name,
                             "content": json.dumps(result, ensure_ascii=False)})
    judgment = score(case, parsed, trace)
    if status != "answered":
        judgment["passed"] = False
    return {"status": status, "error": error, "raw_answer": raw_answer,
            "facts": parsed.get("facts"), "rounds": rounds, "tool_trace": trace, "judgment": judgment}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, choices=SEEDS, nargs="+", default=list(SEEDS))
    parser.add_argument("--case", choices=[case["id"] for case in CASES if case["scope"] == "API"], nargs="+")
    args = parser.parse_args()
    cases = [case for case in CASES if case["scope"] == "API" and (not args.case or case["id"] in args.case)]
    models = request("GET", "/v1/models", timeout=10)["data"]
    props = request("GET", "/props", timeout=10)
    if (len(models) != 1 or Path(props["model_path"]).name != MODEL
            or models[0]["meta"]["n_ctx"] != 8192 or props["total_slots"] != 1):
        raise RuntimeError("The model server must expose only the specified 14B model")
    api = LiveApi()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    previous = [json.loads(line) for line in args.output.read_text(encoding="utf-8").splitlines()] if args.output.exists() else []
    if any(row["release"] != RELEASE or row["model_sha256"] != MODEL_SHA256 for row in previous):
        raise RuntimeError("Output belongs to a different release or model")
    done = {(row["case"], row["seed"]) for row in previous}
    monitor = VramMonitor()
    try:
        with args.output.open("a", encoding="utf-8") as output:
            for seed in args.seed:
                for case in cases:
                    if (case["id"], seed) in done:
                        continue
                    started = monotonic()
                    outcome = run_trial(api, case, seed, models[0]["id"])
                    elapsed = round(monotonic() - started, 4)
                    try:
                        memory = monitor.window(started)
                    except RuntimeError:
                        memory = None
                    row = {
                        "case": case["id"], "seed": seed, "release": RELEASE,
                        "model": MODEL, "model_sha256": MODEL_SHA256, "context": 8192,
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "seconds": elapsed,
                        "inference_seconds": round(sum(item["seconds"] for item in outcome["rounds"]), 4),
                        "vram": memory, **outcome,
                    }
                    output.write(json.dumps(row, ensure_ascii=False) + "\n")
                    output.flush()
                    print(case["id"], seed, outcome["status"], outcome["judgment"]["points"], elapsed, flush=True)
                    done.add((case["id"], seed))
    finally:
        monitor.close()


if __name__ == "__main__":
    main()
