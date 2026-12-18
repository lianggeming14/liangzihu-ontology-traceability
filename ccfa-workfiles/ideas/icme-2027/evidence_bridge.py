"""Build a static, release-pinned inspector for the published API trial archive.

Offline by default. --verify-live additionally checks the local browser's
read-only navigation shards. No prompts, free-form answers or raw logs are copied.
"""
import argparse
import gzip
import hashlib
import io
import json
import re
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ARCHIVE = ROOT / "experiments/ontology-llm-pilot/output/live-api/live-api-evidence.zip"
PAGE = HERE / "evidence.html"
SHA = "29fbd52ffa488d824528eebb7cc2e6e6588401027064b48214ef9742bffbb4c7"
RELEASE = "df7c844e-00b9-50bb-b0f1-5427ae7d6f3e"
LOCAL = "http://127.0.0.1:8792/ontology/"
PIN = "?release_id=" + RELEASE
L4 = "urn:lzo:local-server:v1:61c1d0bbe8383d95c0599759151d4689453c4d6265cc1b472eff334862e3ac30"
CSV = "urn:lzo:csv-batch:v1:a4d78be79a83ac2516ac2742a17222589940c85e3dd9190134c3e0ff799b4524"
CAD = "urn:lzo:cad-gis:v1"
SCHEMA = {
    "sales": (L4, "销售", "sale_id net_weight_kg gross_revenue_cny source_pond_id source_cohort_id"),
    "cohorts": (L4, "养殖批次", "cohort_id species_name source_pond_id status"),
    "settlements": (L4, "结算", "settlement_id source_sale_id deductions_amount_cny net_amount_cny"),
    "ponds": (CSV, "塘口", "id area_m2 maximum_depth_m"),
    "water_observations": (CSV, "水质", "id pond_id observed_at do_mg_l temperature_c"),
    "device_maintenance": (CSV, "设备维护", "id device_id pond_id result"),
    "cad": (CAD, "图纸候选", "id area_m2 depth_m"),
}
LABELS = {
    "id": "编号", "sale_id": "销售", "source_sale_id": "销售", "source_pond_id": "塘口",
    "pond_id": "塘口", "source_cohort_id": "批次", "cohort_id": "批次", "status": "状态",
    "species_name": "品种", "settlement_id": "结算单", "device_id": "设备", "result": "结果",
    "net_weight_kg": "净重 kg", "gross_revenue_cny": "毛额 元", "deductions_amount_cny": "扣款 元",
    "net_amount_cny": "净额 元", "observed_at": "观测时间", "do_mg_l": "溶氧 mg/L",
    "temperature_c": "水温 ℃", "area_m2": "面积 m²", "maximum_depth_m": "最大深度 m",
    "depth_m": "深度 m", "cohort_status": "批次状态", "cad_area_m2": "图纸面积 m²",
    "identity_confirmed": "同塘已确认", "deductions_cny": "扣款 元", "net_cny": "净额 元",
    "matches_record": "声称对平",
}
CASES = {
    "K07": ("从销售 S024 追到养殖批次和塘口", "cohort_id cohort_status pond_id",
            "S024 关联批次 C005，批次指向模拟塘 P03。P03 是合并时复用的主数据，不能据此认定其图纸位置。"),
    "F02": ("水质记录和图纸候选能认定为同一口塘吗？", "do_mg_l cad_area_m2 identity_confirmed",
            "查到目录条目后只读取了图纸。该次调用未读到溶氧值，也没有建立 P05 与图纸塘口的身份映射。"),
    "T03": ("销售 S004 的扣款和结算净额能对平吗？", "deductions_cny net_cny matches_record",
            "关联查询找到了扣款编号，随后读取失败。计算器仍然返回一个数值，无法证明模型所报的扣款和净额。"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SHA, "Expected the published live-api-evidence.zip")
    with ZipFile(io.BytesIO(raw)) as z:
        rows = [json.loads(line) for line in z.read("live-api-trials.jsonl").splitlines()]
        controls = {r["case"]: r for r in json.loads(z.read("api-controls.json"))}
        summary = json.loads(z.read("study-summary.json"))
    require(summary["release"] == RELEASE and all(r["release"] == RELEASE for r in rows),
            "Mixed or unknown release")
    return rows, controls


def target(release, call):
    """Only the actual tool result's source IRI can authorize an object link."""
    value, tool = call["result"], call["name"]
    iri = value.get("iri")
    if (release != RELEASE or value.get("release_id", release) != release or
            tool not in ("read", "related", "map") or not iri or "error" in value):
        return None
    key = re.split("[#:]", value["ref"])[0]
    scope = SCHEMA[key][0]
    if key == "cad":
        require(tool == "map" and value["route"] == "/api/v1/maps" and
                iri == CAD + ":instance:" + value["id"], "Unexpected map target")
        route = {"view": "map", "object": iri}
    else:
        require(tool != "map" and value["route"] == "/api/v1/resource" and
                iri.startswith(scope + ":instance:"), "Unexpected object scope")
        tab = "relations" if tool == "related" else "evidence"
        route = {"view": "instance", "iri": iri, "class": scope + ":class:" + key, "tab": tab}
    return LOCAL + PIN + "#" + urlencode(route)


def facts(values, keys):
    def show(v):
        if v is None:
            return "未提供"
        if isinstance(v, bool):
            return "是" if v else "否"
        return escape(str(v))
    return " · ".join(f'{LABELS[k]} <b>{show(values[k])}</b>' for k in keys.split())


def describe(call):
    v = call["result"]
    if "error" in v:
        return "未能读取对象"
    if "matches" in v:
        items = "、".join(escape(r["id"]) for r in v["matches"]) or "未找到"
        return items + ("" if v["complete"] else "（检索范围有限）")
    if call["name"] == "calc":
        return "计算返回 " + escape(str(v["value"]))
    key = re.split("[#:]", v["ref"])[0]
    return facts(v.get("fields", v), SCHEMA[key][2])


def link(url, label):
    return f'<a class="jump" target="_blank" rel="noopener noreferrer" href="{escape(url)}">{label} ↗</a>'


def example(row, control, n):
    case = row["case"]
    title, keys, note = CASES[case]
    steps = []
    names = {"read": "读取", "related": "沿关系查找", "find": "检索目录", "map": "读取地图", "calc": "计算"}
    for call in row["tool_trace"]:
        url = target(row["release"], call)
        source = escape(call["result"].get("ref", "—"))
        label = {"map": "查看地图", "related": "查看关系"}.get(call["name"], "查看来源")
        action = link(url, label) if url else '<small>无对象链接</small>'
        steps.append(f'<li><div><small>{names[call["name"]]} · {source}</small><br>{describe(call)}</div>{action}</li>')
    refs = " → ".join(escape(t["ref"]) for t in control["evidence"])
    outcome = '通过' if row["judgment"]["passed"] else '未通过'
    return f"""<section id="{case}">
    <small>0{n}　/　{case} · 种子 {row['seed']} · 原题判定 {outcome}</small>
    <h2>{title}</h2><p>{note}</p>
    <div class="pair"><div><small>模型提交的字段</small><br>{facts(row['facts'], keys)}</div>
    <div><small>独立参考流程的结果</small><br>{facts(control['facts'], keys)}</div></div>
    <h3>本次实际工具调用</h3><ol>{''.join(steps)}</ol>
    <details><summary>对照参考流程所用的出处</summary><code>{refs}</code></details>
    </section>"""


def render(rows, controls):
    examples = {(r["case"], r["seed"]): r for r in rows}
    body = "".join(example(examples[k, 101], controls[k], i) for i, k in enumerate(CASES, 1))
    objects, relations, counts, eligible = {}, {}, Counter(), set()
    for row in rows:
        for call in row["tool_trace"]:
            url = target(row["release"], call)
            if url:
                iri = call["result"]["iri"]
                counts[iri] += 1
                eligible.add((row["case"], row["seed"]))
                if call["name"] == "related":
                    relations[iri] = url
                else:
                    objects[iri] = (call, url, row["case"], row["seed"])
    require(objects.keys() == counts.keys(), "Unlisted relation source")
    cards = []
    for iri, (call, url, case, seed) in objects.items():
        ref = call["result"]["ref"]
        key = re.split("[#:]", ref)[0]
        label = SCHEMA[key][1]
        badge = "地图" if key == "cad" else "来源"
        related = link(relations[iri], "查看关系") if iri in relations else ""
        if ref == "ponds:P05":
            related = (link(relations[iri], "复现原页分页错误") +
                       "<p><b>此版本的 P05 关系页没有正常加载。</b>请先点击“查看来源”复核塘口对象。"
                       "该入口不能替代关系明细，不能据此认定没有关联记录。</p>")
        cards.append(f"""<article><small>{label} · {escape(ref)} · 返回 {counts[iri]} 次</small>
        <p>{describe(call)}</p><details><summary>对象标识 · 摘自 {case} / {seed}</summary>
        <code>{escape(iri)}</code></details>{link(url, '查看' + badge)} {related}</article>""")
    total = sum(len(r["tool_trace"]) for r in rows)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>从销售单回到鱼塘 · 证据回放</title><style>{STYLE}</style></head>
<body><main><header id="top"><small>梁子湖　/　养殖履历核查　·　2026 年 12 月 16 日工具记录</small>
<h1>从销售单回到鱼塘</h1>
<p>对照智能体的回答，逐步核查它当时读到了什么。养殖与交易为模拟数据，地图展示待核实的图纸候选。</p>
<nav><a href="#K07">01　销售追溯</a><a href="#F02">02　同塘核验</a><a href="#T03">03　结算复查</a><a href="#index">对象索引 ↓</a></nav>
<p>本页可以离线阅读。带 ↗ 的链接需要本机本体服务在 8792 端口提供下列发布。关系链接打开查询起点，目录、计算和读取失败的步骤不跳转。</p>
<code>{RELEASE}</code>
<p>固定版本的浏览器核查中，18 个入口有 17 个正常显示。P05 关系页的分片与原浏览器分页规则不符，
请在对象索引中查看该塘口的来源。</p></header>
{body}
<section id="index"><small>全部实际工具记录　/　按对象去重</small><h2>对象索引</h2>
<p>{len(rows)} 次尝试中，{len(eligible)} 次至少返回一个对象标识。{total} 次工具调用中有 {sum(counts.values())} 次可生成链接，指向 {len(objects)} 个对象。此处汇总不同尝试的读取结果，不能补作某次模型作答的证据。</p>
<div class="grid">{''.join(cards)}</div></section>
<footer>示例固定选取三道题的种子 101。判定沿用原题评分，链接数量不衡量答案正确率。页面不重新调用模型，也不执行设备动作。
<p>来源包 live-api-evidence.zip · SHA-256</p><code>{SHA}</code>
<nav><a href="#top">返回顶部 ↑</a></nav></footer></main></body></html>
"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f5f1;color:#17372e;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1060px;margin:auto;padding:36px 5%}header,footer{padding:1rem 0}
h1,h2,h3{line-height:1.35;margin:.65rem 0}h1{font-size:clamp(30px,5vw,54px);letter-spacing:.02em}
h2{font-size:clamp(21px,3vw,30px)}h3{font-size:1rem;margin-top:1.7rem}
small,code,footer{font-size:14px;color:#4a685e}p{margin:.8rem 0}code{display:block;margin:.4rem 0;overflow-wrap:anywhere}
section{background:white;padding:clamp(18px,3vw,34px);margin:22px 0;border:1px solid #dbe4dd;border-radius:16px}
section:target{border-color:#14765f}nav,.grid,.pair{display:flex;flex-wrap:wrap;gap:12px}nav{margin:1.2rem 0}
a,summary{color:#04614e;font-weight:600;cursor:pointer}summary{font-size:14px}details{margin:.8rem 0}
a{padding:.48rem .9rem;text-decoration:none;border:1px solid #afd0c2;border-radius:7px;display:inline-block}
a:hover,a:focus-visible{background:#105445;color:white}nav a:first-child{background:#105445;color:white}
.pair>div,article{flex:1 1 320px;min-width:0;padding:16px;border-radius:10px;overflow-wrap:anywhere}
.pair>div{background:#faf4e9}.pair>div+div{background:#e7f5ee}article{border:1px solid #dbe4dd}
ol{margin:0;padding:0;counter-reset:step}li{counter-increment:step;display:flex;align-items:center;gap:14px;padding:13px 0;border-bottom:1px solid #e4ebe7}
li:before{content:counter(step,decimal-leading-zero);color:#327562}li>div{flex:1;min-width:0;overflow-wrap:anywhere}
.jump{font-size:14px;white-space:nowrap}@media(max-width:540px){li{flex-wrap:wrap}li>div{flex-basis:80%}li>.jump,li>small{margin-left:2rem}nav a{font-size:14px}}
"""


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected redirect on local server")


def verify_live(rows):
    """Follow the browser's release, class, summary and detail lookup contract."""
    client = build_opener(ProxyHandler({}), LocalOnly())

    def get(path):
        with client.open(LOCAL + path + PIN, timeout=12) as response:
            return response.read()

    def data(path):
        require(re.fullmatch(r"[a-zA-Z0-9_./-]+", path) and ".." not in path, "Unsafe path")
        body = get("data/" + path)
        return json.loads(gzip.decompress(body) if body.startswith(b"\x1f\x8b") else body)

    require(f'name="local-release-id" content="{RELEASE}"' in get("").decode(), "Wrong page release")
    manifest = data("manifest.json")
    require(manifest["release_id"] == RELEASE, "Wrong manifest release")
    paths = {r["iri"]: r["instances_path"] for r in manifest["concepts"] if r.get("instances_path")}
    summaries, details = {}, {}
    features = {r["iri"]: r for r in data("map-features.json")["features"]}
    seen, links = set(), set()
    for row in rows:
        for call in row["tool_trace"]:
            url = target(row["release"], call)
            if not url:
                continue
            result = call["result"]
            iri, ref = result["iri"], result["ref"]
            links.add(url)
            seen.add(iri)
            key = re.split("[#:]", ref)[0]
            if key == "cad":
                obj = features[iri]
                require(obj["id"] == result["id"] and ref == f'cad:/items#{obj["source_refs"][0]["row_number"]}'
                        and round(obj["attributes"]["computed_measurements"]["area_m2"], 2) == result["area_m2"]
                        and obj["attributes"].get("depth_m") == result["depth_m"], "Map mismatch")
                continue
            scope, _, fields = SCHEMA[key]
            cls = scope + ":class:" + key
            if cls not in summaries:
                part = data(paths[cls])
                require(part["class_iri"] == cls, "Wrong class")
                summaries[cls] = {item["iri"]: item for item in part["instances"]}
                require(len(summaries[cls]) == len(part["instances"]), "Duplicate IRI")
            summary = summaries[cls][iri]
            path = summary["detail_path"]
            if path not in details:
                part = data(path)
                require(part["class_iri"] == cls, "Wrong detail class")
                details[path] = part["instances"]
            obj, = (item for item in details[path] if item["iri"] == iri)
            require(obj["class_iri"] == summary["class_iri"] == cls, "IRI/class mismatch")
            props = {it["field"]: it["value"] for it in obj["properties"]}
            source = (f'{props["workbook_sheet"]}#{props["workbook_row"]}' if scope == L4
                      else key + ":" + props["id"])
            require(source == ref, "Source mismatch")
            if call["name"] == "read":
                require(all(str(props[k]) == str(result["fields"][k]) for k in fields.split()),
                        "Displayed field mismatch")
            elif result["matches"]:
                neighbors = {e[prefix + "_id"] for direction, prefix in
                             (("outgoing", "target"), ("incoming", "source"))
                             for e in obj.get(direction, []) if e["resolution"] == "resolved"}
                for item in result["matches"]:
                    require(item["id"] in neighbors or item["label"] in neighbors, "Relation mismatch")
    print(f"Local GET check passed for {len(seen)} distinct objects and {len(links)} routes")


def check_run_groups(rows):
    """Audit archive counts at call and run level against the recorded P05 outage."""
    require(len({(row["case"], row["seed"]) for row in rows}) == len(rows) == 230,
            "Expected one run per task and seed")
    groups = Counter()
    for row in rows:
        links = [c for c in row["tool_trace"] if target(RELEASE, c)]
        failed = sum(c["name"] == "related" and c["result"]["ref"] == "ponds:P05"
                     for c in links)
        groups[failed, len(links) > failed] += 1
    require(groups == {(0, False): 51, (0, True): 161, (1, False): 10,
                       (1, True): 7, (2, True): 1}, "Recheck P05 run groups")
    print("P05 relationship returns per run, other linked destinations present, runs:")
    for (count, other), n in sorted(groups.items()):
        print(count, other, n)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=ARCHIVE)
    parser.add_argument("--check", action="store_true", help="Check the saved page without writing")
    parser.add_argument("--verify-live", action="store_true", help="Check the pinned localhost release via GET")
    args = parser.parse_args()
    rows, controls = load(args.evidence)
    check_run_groups(rows)
    page = render(rows, controls).encode("utf-8")
    calls = [call for row in rows for call in row["tool_trace"]]
    linked = [c for c in calls if target(RELEASE, c)]
    require(not any(target("other", c) for c in calls), "Cross-release link")
    missing = dict(linked[0], result={})
    require(target(RELEASE, missing) is None and
            target(RELEASE, dict(missing, result=dict(linked[0]["result"], release_id="other"))) is None,
            "Unbound result received a link")
    require(len(calls) == 600 and len(linked) == 287 and
            len({c["result"]["iri"] for c in linked}) == 12, "Unexpected archive coverage")
    if args.verify_live:
        verify_live(rows)
    if args.check:
        require(PAGE.read_bytes().replace(b"\r\n", b"\n") == page, "Page differs from archive")
    else:
        PAGE.write_bytes(page)
    print(f"{len(rows)} trials, {len(linked)}/{len(calls)} calls with object links, {PAGE.name} OK")


if __name__ == "__main__":
    main()
