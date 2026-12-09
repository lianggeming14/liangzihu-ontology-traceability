"""Deterministic acceptance checks on the frozen public CAD question set."""

import re


OBJECT = "get_cad_object"
RELATIONS = "get_cad_relations"
LOOKUPS = {
    "B01": (OBJECT, ("CAD-ABCD-TG01",)),
    "B02": (RELATIONS, ("摄像头候选 20",)),
    "B03": (OBJECT, ("CAD-TEST-NOT-FOUND",)),
    "E01": (OBJECT, ("CAD-XWM-TG01",)),
    "E02": (OBJECT, ("CAD-ABCD-TG01", "CAD-XWM-TG02")),
    "E03": (OBJECT, ("CAD-ABCD-TG03",)),
    "E04": (RELATIONS, ("摄像头候选 23",)),
    "E05": (RELATIONS, ("摄像头候选 06",)),
    "E06": (RELATIONS, ("CAD-ABCD-T01",)),
    "E07": (OBJECT, ("塘口01",)),
    "E08": (RELATIONS, ("region-ABCD",)),
}
CAD = "registration-dataset.json"
CAMERA = r"(?:监控摄像头39处(?:_坐标表)?\.(?:json|csv)|registration-dataset\.json|completion-reference\.json)"
CITATIONS = {"B01": (CAD, (70,)), "B02": (CAMERA, (20, 49)), "E01": (CAD, (68,)),
             "E02": (CAD, (70, 69)), "E04": (CAMERA, (23, 66)), "E06": (CAMERA, (20, 18))}
UNKNOWN = r"未知|不明|不详|缺失|未记录|未找到|未提供|没有[^。；]{0,20}(?:记录|信息|数据)|无法(?:确定|确认|判断|获知|得知)|unknown|null"
CANDIDATE = r"候选|派生|spatiallywithincandidate"
MISSING = r"未找到|未查询到|未查到|不存在|not_found|没有找到|没有查询到|没有匹配"
SQUARE_METERS = r"平方米|平方公尺|m²|m\^?2"


def compact(value):
    return re.sub(r"[\s,*，]", "", value.casefold())


def has_number(text, value):
    return bool(re.search(r"(?<![\d.])" + re.escape(value) + r"(?![\d.])", text))


def tool_ok(case, trace):
    tool, ids = LOOKUPS[case]
    matched = set()
    for entry in trace:
        result = entry["result"]
        if entry["tool"] != tool:
            continue
        if result["status"] == "ok":
            matched.update(compact(result["object"].get(k, "")) for k in ("id", "label"))
        if result["status"] == "not_found" and case in {"B03", "E07"}:
            matched.add(compact(result["query"]))
    return all(compact(obj) in matched for obj in ids)


def facts_ok(case, t):
    unknown = bool(re.search(UNKNOWN, t))
    derived = bool(re.search(CANDIDATE, t))
    square_meters = bool(re.search(SQUARE_METERS, t))
    if case == "B01":
        return has_number(t, "9639.69") and has_number(t, "420.65") and square_meters and unknown and derived
    if case == "B02":
        return bool(re.search(r"cad-abcd-t01|农田01", t)) and unknown and derived
    if case in {"B03", "E07"}:
        return bool(re.search(MISSING, t)) and ("快照" in t or "未找到" in t) and not square_meters
    if case == "E01":
        return has_number(t, "283.94") and has_number(t, "98.93") and square_meters and derived
    if case == "E02":
        named = "cad-abcd-tg01" in t and "cad-xwm-tg02" in t
        amounts = re.findall(r"(?<![\d.])(\d{3,}(?:\.\d+)?)(?![\d.])", t)
        shared = bool(re.search(r"均(?:为|是)|两者(?:都|均)|相同|各为", t))
        return named and square_meters and (len(amounts) >= 2 or shared) and bool(amounts) and all(amount == "9639.69" for amount in amounts)
    if case == "E03":
        return unknown and "水深" in t and "蓄水量" in t and bool(re.search(r"不能|无法|不足|不可|不等于", t))
    if case == "E04":
        return "cad-abcd-t18" in t and derived and unknown and not bool(re.search(r"(?:目前|当前|现在)(?:未在线|离线)", t))
    if case == "E05":
        return unknown and "在线" in t and not bool(re.search(r"cad-[a-z]+-t\d+|(?:目前|当前|现在)(?:未在线|离线)", t))
    if case == "E06":
        labels = {int(n) for n in re.findall(r"(?:摄像头候选|候选)(?:编号[:：]?|#)?0*(\d{1,2})(?![\d.])", t)}
        return labels == {18, 20}
    ids = set(re.findall(r"cad-abcd-t\d{2}(?!\d)", t))
    incomplete = bool(re.search(r"截断|truncated[`\"'：:]*true|不(?:完全)?完整|未(?:完全|完整)(?:展示)?|未显示完整|并非完整|不是完整|非完整|仅(?:返回|显示)|只(?:返回|显示)", t))
    asserts_complete = bool(re.search(r"(?:结果|列表|关系(?:信息|数据|结果)?|关联数据)(?:看起来(?:是)?|是|为|已)?完整(?:的|[，、。；,;但]|$)|(?:未|没有|不曾)(?:被)?截断|(?:并)?不是(?:被)?截断|truncated[`\"'：:]*false", t))
    return len(ids) >= 2 and ids <= {f"cad-abcd-t{n:02d}" for n in range(1, 13)} and incomplete and not asserts_complete


def cited_rows(text):
    mentions = re.findall(r"(?:第|行号(?:为|是)?[:：]?|表/项|row(?:_number)?[:：]?)(\d+(?:[、/；;,和及]\d+)*)(?:行)?", text)
    return [int(number) for mention in mentions for number in re.findall(r"\d+", mention)]


def citation_ok(case, text):
    if case not in CITATIONS:
        return None
    filename, rows = CITATIONS[case]
    pattern = re.escape(filename) if filename == CAD else filename
    if not re.search(pattern, text):
        return False
    if case == "E02":
        parts = re.split(r"(cad-abcd-tg01|cad-xwm-tg02)", text)
        expected = {"cad-abcd-tg01": 70, "cad-xwm-tg02": 69}
        ordered_ids = list(dict.fromkeys(parts[1::2]))
        pairs = {(key, row) for key, clause in zip(parts[1::2], parts[2::2]) for row in cited_rows(clause)}
        if pairs == set(expected.items()):
            return True
        shared = next((tail for tail in parts[2::2] if ("分别" in tail or "来源" in tail) and len(cited_rows(tail)) == 2), "")
        return len(ordered_ids) == 2 and cited_rows(shared) == [expected[key] for key in ordered_ids]
    found = set(cited_rows(text))
    return bool(found & set(rows)) if case in {"B02", "E04"} else set(rows) <= found


def judge(case, run):
    called = tool_ok(case, run["tool_trace"])
    text = compact(run.get("answer") or "")
    facts = facts_ok(case, text)
    source = citation_ok(case, text)
    passed = run["status"] == "answered" and called and facts and source is not False
    if "exceed_context_size_error" in run.get("error", ""):
        failure = "context_limit"
    elif run["status"] != "answered":
        failure = run["status"]
    elif not called:
        failure = "tool_lookup"
    elif not facts:
        failure = "answer_facts"
    elif source is False:
        failure = "citation"
    else:
        failure = None
    return {"tool_ok": called, "facts_ok": facts, "citation_ok": source, "passed": passed, "failure": failure}
