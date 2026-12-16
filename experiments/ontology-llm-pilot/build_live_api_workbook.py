"""Build the Chinese benchmark workbook from per-attempt JSONL evidence."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean, median

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from live_api_benchmark import EXPECTED_ARGS, ORDER, SAMPLING
from live_api_cases import CASES, CATEGORIES, MODEL, MODEL_SHA256, RELEASE, SEEDS

LEVELS = ("L1", "L2", "L3")
NAVY, TEAL, TEXT, PALE = "182D43", "12736F", "112C43", "EDF5F5"
ORANGE, RED, GREEN = "FFF0D1", "FCE4E6", "DDF4E8"


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))


def p95(values):
    values = sorted(values)
    return values[math.ceil(0.95 * len(values)) - 1] if values else None


def measure(rows, planned):
    passed = sum(row["judgment"]["passed"] for row in rows)
    strict = len(rows)
    vram = [row["vram"] for row in rows if row["vram"]]
    elapsed = [row["seconds"] for row in rows]
    return {
        "runs": strict, "passed": passed, "failed": strict - passed, "unrun": planned - strict,
        "rate": passed / strict if strict else None,
        "score": mean(row["judgment"]["points"] for row in rows) if strict else None,
        "time_p50": median(elapsed) if elapsed else None, "time_p95": p95(elapsed),
        "inference_p50": median(row["inference_seconds"] for row in rows) if strict else None,
        "vram_peak": max((item["peak_mib"] for item in vram), default=None),
        "vram_pct": max((item["peak_mib"] / item["total_mib"] for item in vram), default=None),
        "fact_only": sum(row["status"] == "answered" and not row["judgment"]["wrong_facts"] for row in rows),
        "tool_ok": sum(row["judgment"]["tool_ok"] for row in rows),
        "evidence_ok": sum(row["judgment"]["evidence_ok"] for row in rows),
    }


def style(cell, color, fill, *, bold=False, size=11, align="left"):
    cell.font = Font(name="Microsoft YaHei", color=color, bold=bold, size=size)
    cell.fill = PatternFill("solid", fgColor=fill)
    cell.alignment = Alignment(horizontal=align, vertical="top", wrap_text=True)


def start(wb, name, heading, caption, widths):
    sheet = wb.create_sheet(name)
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 90
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_title_rows = "1:4"
    for number, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(number)].width = width
    span = min(len(widths), 8)
    for row, text, height, size, fill in ((1, heading, 35, 19, NAVY), (2, caption, 31, 11, TEAL)):
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
        cell = sheet.cell(row, 1, text)
        style(cell, "FFFFFF", fill, bold=row == 1, size=size)
        sheet.row_dimensions[row].height = height
    return sheet


def header(sheet, row, fields):
    sheet.row_dimensions[row].height = 30
    for column, field in enumerate(fields, 1):
        style(sheet.cell(row, column, field), "FFFFFF", NAVY, bold=True)


def add(sheet, row, values, *, height=36, formats=None, status_col=None):
    sheet.row_dimensions[row].height = height
    for column, value in enumerate(values, 1):
        cell = sheet.cell(row, column, value)
        if isinstance(value, str) and cell.data_type == "f":
            cell.data_type = "s"
        fill = PALE if row % 2 == 0 else "FFFFFF"
        if column == status_col:
            fill = {"通过": GREEN, "失败": RED, "未测": ORANGE, "待接通": ORANGE}.get(value, fill)
        style(cell, TEXT, fill, bold=column == 1)
        if formats and column in formats:
            cell.number_format = formats[column]


def finalize(sheet, cols, row, freeze="B5", start_row=4):
    sheet.auto_filter.ref = f"A{start_row}:{get_column_letter(cols)}{row}"
    sheet.freeze_panes = freeze


def comparison(wb, rows, cases):
    sheet = start(wb, "模型横向对比", "梁子湖本体 · 系统 API 模型测试",
                  "同一发布版、题目和随机种子方可比较。其他模型列出待测占位。",
                  [25, 17, 11, 18, 13, 11, 11, 11, 12, 12, 15, 15, 15, 17, 15, 36])
    header(sheet, 4, ["模型量级", "量化", "上下文", "种子", "状态", "已跑次数", "通过", "失败",
                      "严格通过率", "均分/10", "端到端 P50秒", "端到端 P95秒", "模型 P50秒",
                      "板卡峰值 MiB", "板卡峰值占比", "范围"])
    values = measure(rows, len(cases) * len(SEEDS))
    seeds = sorted({row["seed"] for row in rows})
    seeds_label = f"{seeds[0]}–{seeds[-1]}" if seeds else "未测"
    formats = {9: "0.0%", 10: "0.00", 11: "0.00", 12: "0.00", 13: "0.00", 15: "0.0%"}
    for rn, name in enumerate(("Qwen3 4B", "Qwen3 8B", "Qwen3 14B", "16B 候选", "20–30B 候选", "32B 候选"), 5):
        if name == "Qwen3 14B":
            tag = "完成" if values["unrun"] == 0 else "部分完成"
            add(sheet, rn, [name, "Q4_K_M", 8192, seeds_label, tag, values["runs"], values["passed"],
                            values["failed"], values["rate"], values["score"], values["time_p50"], values["time_p95"],
                            values["inference_p50"], values["vram_peak"], values["vram_pct"],
                            f"{len(cases)} 道 API 题；计划 {len(SEEDS)} 个 seed"], formats=formats)
        else:
            add(sheet, rn, [name, None, None, None, "未测", *([None] * 10), "当前 API 题组待测"], status_col=5)
    finalize(sheet, 16, 10)
    header(sheet, 13, ["14B 分组", "难度", "题目", "计划次数", "实跑次数", "通过", "失败",
                       "待跑次数", "严格通过率", "均分/10", "端到端 P50秒", "端到端 P95秒",
                       "模型 P50秒", "板卡峰值 MiB", "板卡峰值占比", "事实全对次数"])
    indexed = {case["id"]: case for case in cases}
    grouped = [
        *((f"{level} 合计", level, [case for case in cases if case["level"] == level]) for level in LEVELS),
        *((group, "全部", [case for case in cases if case["category"] == group]) for group in CATEGORIES.values()),
    ]
    for rn, (label, level, subset) in enumerate(grouped, 14):
        ids = {case["id"] for case in subset}
        planned = len(ids) * len(SEEDS)
        result = measure([row for row in rows if row["case"] in ids], planned)
        add(sheet, rn, [label, level, len(ids), planned, result["runs"], result["passed"],
                        result["failed"], result["unrun"], result["rate"], result["score"],
                        result["time_p50"], result["time_p95"], result["inference_p50"],
                        result["vram_peak"], result["vram_pct"], result["fact_only"]], formats=formats)
    header(sheet, 27, ["题号", "14B 逐题稳定性", "难度", "计划种子", "已跑种子", "通过", "失败", "待跑",
                       "严格通过率", "均分/10", "端到端 P50秒", "端到端 P95秒", "模型 P50秒",
                       "板卡峰值 MiB", "板卡峰值占比", "状态"])
    for rn, case in enumerate(CASES, 28):
        subset = [row for row in rows if row["case"] == case["id"]]
        result = measure(subset, len(SEEDS) if case["id"] in indexed else 0)
        add(sheet, rn, [case["id"], case["subtype"], case["level"], len(SEEDS) if case["scope"] == "API" else None,
                        result["runs"], result["passed"], result["failed"], result["unrun"],
                        result["rate"], result["score"], result["time_p50"], result["time_p95"],
                        result["inference_p50"], result["vram_peak"], result["vram_pct"],
                        "已测" if subset else "待接通"], formats=formats, status_col=16)


def classification(wb):
    sheet = start(wb, "任务分类", "八类任务 · 三级覆盖矩阵",
                  "L1 单问题单工具，L2 多条件与组合，L3 多步核对、跨源推理或完整流程。",
                  [25, 35, 36, 42, 43, 12, 14, 18])
    header(sheet, 4, ["任务类型", "覆盖重点", "L1 题号与范围", "L2 题号与范围", "L3 题号与范围",
                      "题量", "API 可测", "待接通"])
    for rn, category in enumerate(CATEGORIES.values(), 5):
        cases = [case for case in CASES if case["category"] == category]
        api_count = sum(case["scope"] == "API" for case in cases)
        cells = ["\n".join(f"{case['id']}  {case['subtype']}" for case in cases if case["level"] == level)
                 for level in LEVELS]
        add(sheet, rn, [category, "、".join(case["subtype"] for case in cases), *cells,
                        len(cases), api_count, len(cases) - api_count], height=82)
    add(sheet, 13, ["合计", None, *(sum(case["level"] == level for case in CASES) for level in LEVELS),
                    len(CASES), sum(case["scope"] == "API" for case in CASES),
                    sum(case["scope"] != "API" for case in CASES)], height=33)
    finalize(sheet, 8, 12)


def rubric(case):
    items = len(case["facts"])
    facts = f"事实 6 分，{items} 项各 {6 / items:g} 分；证据 1 分，列齐来源并能在返回中核对。"
    if case["scope"] != "API":
        return "工具与流程 3 分，按预期步骤核对夹具及必要读回或审计。实际联网或模拟结果可核查后才计分。" + facts
    tool_rule = "工具 3 分，匹配调用动作及关键参数"
    if case["level"] == "L1":
        tool_rule += "并且仅调用一次"
    if case["id"] in ORDER:
        tool_rule += "；满足依赖 " + "、".join(f"{a + 1}→{b + 1}" for a, b in ORDER[case["id"]])
    if case["id"] in EXPECTED_ARGS:
        tool_rule += "；计算参数 " + json_text(EXPECTED_ARGS[case["id"]])
    return tool_rule + "。" + facts


def question_bank(wb):
    sheet = start(wb, "逐题题库", "逐题任务、标准答案与评分",
                  "橙色表示待接通。夹具设定用于未来隔离验收，给模型的输入为问题与结构化字段名。",
                  [9, 23, 8, 22, 54, 45, 39, 31, 49, 22, 47])
    header(sheet, 4, ["题号", "任务类型", "难度", "细项", "测试问题", "预期工具、参数与路径",
                      "标准答案（facts）", "标准来源或审计", "逐题评分规则", "运行范围", "验收夹具设定"])
    for rn, case in enumerate(CASES, 5):
        add(sheet, rn, [case["id"], case["category"], case["level"], case["subtype"], case["question"],
                        "\n".join(f"{i}. {step}" for i, step in enumerate(case["steps"], 1)),
                        json_text(case["facts"]), "\n".join(case["evidence"]), rubric(case),
                        "8792 已接通" if case["scope"] == "API" else "待接通", case["fixture"] or None],
            height=max(100, 17 * len(case["steps"]) + 20), status_col=10)
    finalize(sheet, 11, 4 + len(CASES), "E5")


def attempt_sheet(wb, rows):
    sheet = start(wb, "14B逐次结果", "14B · 按题目和种子记录",
                  "每行对应一次实际推理。可筛选题号、种子和状态，展开查看原始回答与评分。",
                  [9, 9, 23, 8, 10, 25, 12, 13, 13, 14, 15, 15, 17, 16, 30, 38, 48, 74, 28, 18])
    header(sheet, 4, ["题号", "种子", "任务类型", "难度", "结果", "运行状态", "得分/10", "工具合格",
                      "证据合格", "端到端秒", "模型耗时秒", "工具耗时秒", "板卡峰值 MiB",
                      "峰值比例", "事实错误字段", "缺失或多余引用", "实际工具路径", "完整模型原文",
                      "UTC 时间", "最大提示 token"])
    cases = {case["id"]: case for case in CASES}
    formats = {7: "0.00", 10: "0.00", 11: "0.00", 12: "0.00", 14: "0.0%"}
    for rn, row in enumerate(sorted(rows, key=lambda row: (row["case"], row["seed"])), 5):
        j, vram = row["judgment"], row["vram"]
        trace = []
        for event in row["tool_trace"]:
            result = event["result"]
            trace.append(event.get("signature", f"{event['name']} {json_text(event['args'])}") +
                         (f"（{result['error']}）" if "error" in result else ""))
        raw = row["raw_answer"] or row["error"] or "该次未生成最终回答"
        refs = ["缺 " + ref for ref in j["missing_refs"]] + ["额外 " + ref for ref in j["foreign_refs"]]
        usage = [(round_info.get("usage") or {}).get("prompt_tokens", 0) for round_info in row["rounds"]]
        line_count = max(len(trace), math.ceil(len(raw) / 68), math.ceil(sum(len(ref) for ref in refs) / 36))
        add(sheet, rn, [row["case"], row["seed"], cases[row["case"]]["category"], cases[row["case"]]["level"],
                        "通过" if j["passed"] else "失败", row["status"], j["points"],
                        "是" if j["tool_ok"] else "否", "是" if j["evidence_ok"] else "否",
                        row["seconds"], row["inference_seconds"], sum(event["seconds"] for event in row["tool_trace"]),
                        vram["peak_mib"] if vram else None,
                        vram["peak_mib"] / vram["total_mib"] if vram else None,
                        "、".join(j["wrong_facts"]), "\n".join(refs), "\n".join(trace), raw,
                        row["timestamp_utc"], max(usage, default=0)],
            height=min(330, max(56, 18 * line_count + 17)), formats=formats, status_col=5)
    finalize(sheet, 20, 4 + len(rows), "E5")


def diagnostics(wb, rows):
    sheet = start(wb, "错误诊断", "14B · 失败项与运行状态",
                  "错误项可重叠。事实全对统计要求正常输出，严格通过还要求工具与证据合格。",
                  [19, 12, 12, 13, 13, 16, 16, 16, 18, 18, 18, 17])
    header(sheet, 4, ["范围", "运行次数", "严格通过", "事实全对", "工具合格", "证据合格",
                      "正常输出", "输出截断", "工具预算耗尽", "格式无法解析", "模型请求错误", "工具返回错误"])
    case_by_id = {case["id"]: case for case in CASES}
    subsets = [("累计", rows)] + [
        (level, [row for row in rows if case_by_id[row["case"]]["level"] == level]) for level in LEVELS
    ]
    for rn, (label, subset) in enumerate(subsets, 5):
        values = measure(subset, len(subset))
        status = Counter(row["status"] for row in subset)
        add(sheet, rn, [label, len(subset), values["passed"], values["fact_only"],
                        values["tool_ok"], values["evidence_ok"], status["answered"],
                        status["output_limit"], status["tool_budget_exhausted"], status["invalid_answer"],
                        status["model_error"],
                        sum(any("error" in event["result"] for event in row["tool_trace"]) for row in subset)])
    header(sheet, 10, ["题号", "种子", "示例类型", "实测表现"])
    examples = [
        ("K02", 101, "多一步检索", "金额与净重正确，先 find 再 read，L1 工具项扣 3 分。"),
        ("K05", 101, "编号错误", "把 S024 和 ST024 均缩成 024，两个类目录都未找到目标。"),
        ("T03", 101, "证据未用于后续调用", "图谱返回 SD0041，模型请求 D004，再把 10000 与 2000 交给计算工具。"),
        ("F03", 101, "重复抄录证据", "将整段工具返回复制到 evidence，最终输出达到生成上限。"),
        ("P02", 101, "漏引来源", "备用销售读取得到正确事实，最终未引用首查无结果的类目录。"),
    ]
    observed = {(row["case"], row["seed"]) for row in rows}
    for rn, (case, seed, kind, text) in enumerate(examples, 11):
        if (case, seed) in observed:
            add(sheet, rn, [case, seed, kind, text], height=52)
            sheet.merge_cells(start_row=rn, start_column=4, end_row=rn, end_column=12)
    sheet.merge_cells("D10:L10")
    sheet.freeze_panes = "B5"


def run_template(wb):
    sheet = start(wb, "结果记录模板", "下一轮 · 可填写的模型试验记录",
                  "一行填写一次题目与种子。跳过时填写原因，模型和题目配置变动需单独标注。",
                  [22, 22, 14, 10, 10, 28, 14, 13, 14, 13, 13, 11, 16, 16, 17, 16, 45, 38, 30, 40])
    header(sheet, 4, ["模型及量化", "权重 SHA256", "上下文", "种子", "题号", "发布版与运行配置",
                      "执行结果", "原始状态", "工具分/3", "事实分/6", "证据分/1", "总分/10",
                      "端到端秒", "模型耗时秒", "板卡峰值 MiB", "总显存 MiB",
                      "原始回答", "工具实参及返回", "引用及审计", "失败或跳过原因"])
    validation = DataValidation(type="list", formula1='"通过,失败,跳过,待测"', allow_blank=True)
    sheet.add_data_validation(validation)
    validation.add("G5:G1004")
    for rn in range(5, 25):
        add(sheet, rn, [None] * 20, height=40)
        sheet[f"L{rn}"] = f'=IF(COUNT(I{rn}:K{rn})=3,SUM(I{rn}:K{rn}),"")'
        sheet[f"L{rn}"].number_format = "0.00"
    finalize(sheet, 20, 24, "F5")


def methods(wb, rows, controls):
    sheet = start(wb, "口径与复跑", "数据来源、验收口径与限制",
                  "在线系统发布版已固定。运行环境、题目范围和判分约束用于重跑及跨模型对比。",
                  [23, 114])
    header(sheet, 4, ["主题", "定义与配置"])
    status = Counter(row["status"] for row in rows)
    controls_seen = [control for control in controls if control["passed"]]
    parts = [
        ("系统入口", f"127.0.0.1:8792，发布版 {RELEASE}。仅 GET /api/v1/manifest、/instances、/resource、/maps。"),
        ("数据性质", "后端为 PostgreSQL + Fuseki。当前交易、设备和水质题使用合成数据，地图使用未现场核验的 CAD 候选。水质查找仅在目录首 100 条内解析题中编号。"),
        ("工具适配", "find 和 count 读取系统接口；read 和 related 读取资源属性与 RDF 邻接；map 读取地图接口；calc 使用本地 Decimal。每次实测的 API 请求核对发布版。"),
        ("直接后端与外部数据", "SPARQL、PostgreSQL、PostGIS、TimescaleDB、MinIO 的直接连通性列入隔离夹具 T04。图片与真实联网检索需单独接通并冻结来源。业务写入题使用隔离模拟服务。"),
        ("模型", f"{MODEL}，SHA256 {MODEL_SHA256}。llama.cpp Vulkan build 12973，8192 上下文，单槽，关闭思考与上下文平移。"),
        ("采样与预算", f"计划种子 101–110；实际请求种子为 seed×1009+轮次（自 0 开始）。{json_text(SAMPLING)}。每题最多 9 次模型请求和 8 次工具调用。"),
        ("判分规则", "工具、事实、证据分别 3、6、1 分。满分且正常结束才通过。独立检索允许换序，依赖步骤必须按题执行。引用逐字匹配返回的 ref。事实按结构化字段判分，中文说明保留供人工核对。"),
        ("判分细则", "数值使用十进制同值校验，布尔值与 null 类型须一致，字符串忽略大小写和首尾空格。缺失来源、额外来源、工具顺序或参数错误可各自追踪。"),
        ("状态与分母", f"实际状态计数 {json_text(dict(status))}。所有已运行尝试进入分母。未接通题不进入分母。相同题目不同 seed 用于衡量同一配置的稳定性。"),
        ("可达性核对", f"程序按预期路径独立读取接口，核对引用及关系节点。通过 {len(controls_seen)}/{len(controls)} 项。此项单独记录，独立于 14B 得分。"),
        ("计时与显存", "端到端包括全部模型往返及工具等待。模型耗时为全部模型请求往返之和。P95 采用最近秩。显存用 nvidia-smi 每 250 ms 采样整卡，含其他应用占用。峰值分母为 16,303 MiB。"),
        ("诊断边界", "本轮只实测 14B。路径可达但模型选路、传参、引用或输出错误的样本，可用于后续控制实验。模型大小、提示词、工具定义、输出预算分别控制后才能归因。"),
        ("结果原文", "原始回答保存在逐次表。工具实参及完整裁剪返回、每轮 token 和计时保存在证据包。"),
    ]
    for rn, (name, value) in enumerate(parts, 5):
        add(sheet, rn, [name, value], height=44 if len(value) < 115 else 58)
    sheet.freeze_panes = "B5"


def load_rows(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    api_cases = {case["id"] for case in CASES if case["scope"] == "API"}
    assert len({(row["case"], row["seed"]) for row in rows}) == len(rows)
    assert all(row["case"] in api_cases and row["seed"] in SEEDS and row["release"] == RELEASE
               and row["model_sha256"] == MODEL_SHA256 for row in rows)
    return rows


def build(source, controls_path, output):
    rows = load_rows(source)
    controls = json.loads(controls_path.read_text(encoding="utf-8"))
    wb = Workbook()
    wb.remove(wb.active)
    comparison(wb, rows, [case for case in CASES if case["scope"] == "API"])
    classification(wb)
    question_bank(wb)
    attempt_sheet(wb, rows)
    diagnostics(wb, rows)
    run_template(wb)
    methods(wb, rows, controls)
    wb.properties.title = "梁子湖本体系统 API · 14B 测试题库与结果"
    wb.properties.creator = "梁子湖本体项目"
    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
    actual = load_workbook(output)
    assert actual["逐题题库"].max_row == len(CASES) + 4
    assert actual["14B逐次结果"].max_row == len(rows) + 4
    assert actual["模型横向对比"]["F7"].value == len(rows)
    assert actual["结果记录模板"]["L5"].data_type == "f"
    print(f"{len(CASES)} questions, {len(rows)} runs, {len(controls)} controls verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--controls", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.source, args.controls, args.output)
