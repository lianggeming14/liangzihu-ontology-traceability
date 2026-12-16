"""Render the 14B system API question bank and saved trials as a printable PDF."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer

from build_live_api_workbook import json_text, rubric
from build_model_scale_pdf import ACCENT, INK, LINE, MUTED, WIDTH, grid, make_styles
from live_api_cases import CASES, CATEGORIES


ROOT = Path(__file__).resolve().parent
TITLE = "梁子湖本体系统 API 14B 测试报告"
EVIDENCE = ROOT / "outputs" / "ontology-live-api-14b" / "live-api-evidence.zip"
OUTPUT = ROOT / "output" / "pdf" / "ontology-live-api-14b.pdf"
SOURCE = (
    "https://github.com/lianggeming14/liangzihu-ontology-traceability/"
    "tree/f4cbea7518b88b91389b792a8838cc8cb0be9d21/experiments/ontology-llm-pilot/output/live-api"
)
STATUSES = {
    "answered": "正常输出", "output_limit": "输出截断",
    "tool_budget_exhausted": "工具预算耗尽", "invalid_answer": "格式无法解析",
    "model_error": "模型请求错误",
}


class Report(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and hasattr(flowable, "outline"):
            key, label, level = flowable.outline
            self.canv.bookmarkHorizontalAbsolute(key, self.frame._y + flowable.height)
            self.canv.addOutlineEntry(label, key, level)


def load_evidence(path):
    with ZipFile(path) as archive:
        summary = json.loads(archive.read("study-summary.json"))
        trials = [json.loads(line) for line in archive.read("live-api-trials.jsonl").splitlines()]
        controls = json.loads(archive.read("api-controls.json"))
    eligible = {case["id"] for case in CASES if case["scope"] == "API"}
    expected = {(case, seed) for case in eligible for seed in summary["seeds"]}
    if (len(trials) != len(expected) or {(row["case"], row["seed"]) for row in trials} != expected
            or summary["question_count"] != len(CASES)
            or summary["overall"]["passed"] != sum(row["judgment"]["passed"] for row in trials)
            or {row["case"] for row in controls if row["passed"]} != eligible):
        raise ValueError("Question bank, benchmark summary, trials and controls disagree")
    return summary, trials, controls


def footer(canvas, doc):
    canvas.setStrokeColor(LINE)
    canvas.line(48, 40, A4[0] - 48, 40)
    canvas.setFont("StudyText", 8.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(48, 24, "梁子湖本体项目  /  8792 系统 API 测试")
    canvas.drawRightString(A4[0] - 48, 24, str(doc.page))


def trial_block(row, styles):
    judge = row["judgment"]
    memory = row["vram"]
    peak = f"{memory['peak_mib']:,} MiB / {memory['peak_mib'] / memory['total_mib']:.1%}" if memory else "无采样"
    status = STATUSES[row["status"]]
    rating = "通过" if judge["passed"] else "失败"
    trace = " → ".join(event.get("signature", f"{event['name']} {json_text(event['args'])}")
                       for event in row["tool_trace"]) or "无"
    defects = []
    if judge["wrong_facts"]:
        defects.append("事实字段 " + "、".join(judge["wrong_facts"]))
    if judge["missing_refs"] or judge["foreign_refs"]:
        defects.append("引用缺失或无法匹配")
    if not judge["tool_ok"]:
        defects.append("工具项未通过")
    raw = row["raw_answer"] or row["error"] or "该次未生成最终回答。"
    return KeepTogether([
        Paragraph(f"{row['case']} / {row['seed']}　{rating}　{judge['points']:.2f}/10　{status}", styles["trial"]),
        Paragraph(f"端到端 {row['seconds']:.2f} 秒　模型 {row['inference_seconds']:.2f} 秒　整卡峰值 {peak}", styles["small"]),
        Paragraph("调用  " + escape(trace), styles["small"]),
        Paragraph("原文  " + escape(raw).replace("\n", "<br/>"), styles["compact"]),
        *([Paragraph("扣分  " + escape(" / ".join(defects)), styles["small"])] if defects else []),
        Spacer(1, 6),
    ])


def build(evidence, output):
    summary, trials, controls = load_evidence(evidence)
    total, levels = summary["overall"], summary["levels"]
    by_case = defaultdict(list)
    for trial in trials:
        by_case[trial["case"]].append(trial)
    local_date = datetime.fromisoformat(trials[0]["timestamp_utc"]).astimezone(timezone(timedelta(hours=8)))
    styles = make_styles()
    styles["compact"] = ParagraphStyle("compact", parent=styles["body"], fontSize=9.7, leading=14, spaceAfter=4)
    styles["small"] = ParagraphStyle("small", parent=styles["compact"], fontSize=8.8, leading=12, textColor=MUTED)
    styles["trial"] = ParagraphStyle("trial", parent=styles["small"], fontName="StudyBold",
                                      fontSize=10, leading=14, textColor=INK, backColor=colors.HexColor("#E9F2F0"),
                                      borderPadding=(3, 5, 3, 5), spaceAfter=6)
    story = []

    def add(text, style="body"):
        story.append(Paragraph(escape(text).replace("\n", "<br/>"), styles[style]))

    def heading(text, key, level=0, new_page=False):
        if new_page:
            story.append(PageBreak())
        title = Paragraph(escape(text), styles["section" if level == 0 else "heading"])
        title.outline = key, text, level
        story.append(title)

    def table(rows, widths, *, numeric=(), highlight=None):
        story.append(grid(rows, widths, styles, numeric=numeric, highlight=highlight, leading_pad=6))
        story.append(Spacer(1, 9))

    add(f"{local_date:%Y 年 %m 月 %d 日}  /  阶段一  /  系统只读接口", "meta")
    add(TITLE, "title")
    heading("实测结果", "results")
    add(f"覆盖 8 类任务、30 道题。23 道系统 API 题各跑 10 个种子，"
        f"{total['runs']} 次尝试中，{total['passed']} 次严格通过（{total['rate']:.1%}）。"
        f"程序独立校验的 {len(controls)} 道 API 题均取得标准证据。")
    rows = [["难度", "题数", "运行次数", "事实全对", "严格通过", "均分 / 10", "端到端 P50"]]
    for level, result in [*levels.items(), ("合计", total)]:
        rows.append([level, result["runs"] // len(summary["seeds"]), result["runs"], result["fact_only"],
                     f"{result['passed']} / {result['rate']:.1%}", f"{result['score']:.2f}", f"{result['time_p50']:.2f} 秒"])
    table(rows, [52, 45, 65, 67, 97, 80, WIDTH - 406], numeric=(1, 2, 3, 4, 5, 6), highlight=4)
    add(f"模型请求中位数 {total['inference_p50']:.2f} 秒，端到端中位数 {total['time_p50']:.2f} 秒、"
        f"P95 {total['time_p95']:.2f} 秒。整卡峰值 {total['vram_peak']:,} MiB（{total['vram_pct']:.1%}）。")
    add("失败诊断", "heading")
    add("L1 的 100 次回答事实均正确，27 次因额外工具调用失分。L2 和 L3 的常见问题是选错工具、"
        "传错编号以及漏引来源。例如 T03 的图谱工具返回 SD0041，模型随后请求 D004。")
    counts = summary["statuses"]
    add(f"{counts['output_limit']} 次回答触及 448 token 生成上限，"
        f"{counts['tool_budget_exhausted']} 次用尽工具预算，{counts['invalid_answer']} 次格式无法解析。"
        f"最长提示为 {summary['max_prompt_tokens']:,} token，上下文配置为 8,192。")
    add("判分以本轮题目与接口配置为准。模型量级、工具设计和提示词的影响需要各自对照。")
    add("阅读顺序", "heading")
    add("任务分类与范围  /  模型横向对比  /  测试结果记录模板  /  完整题库  /  230 次模型回答", "meta")

    heading("任务分类与数据范围", "coverage", new_page=True)
    add("L1 解决单一问题并调用一次工具。L2 处理多条件查询、工具组合或简单融合。"
        "L3 覆盖多跳、多源和多步骤推理，以及隔离环境中的业务流程。")
    rows = [["任务类型", "L1", "L2", "L3", "API / 总数"]]
    for category in CATEGORIES.values():
        cases = [case for case in CASES if case["category"] == category]
        cells = ["\n".join(f"{case['id']} {case['subtype']}" for case in cases if case["level"] == level)
                 for level in ("L1", "L2", "L3")]
        rows.append([category, *cells, f"{sum(case['scope'] == 'API' for case in cases)} / {len(cases)}"])
    table(rows, [85, 105, 105, 153, WIDTH - 448])
    add("当前 7 道待接通题为 T04、W01-W03、F04、B02-B03，涉及独立后端、联网、图片和模拟写入。"
        "待接通题保留测试夹具、预期行为和评分依据，计入题库覆盖。")
    add("通过 8792 的 GET 接口读取发布清单、实例、资源及地图，后台为 PostgreSQL 和 Fuseki。"
        "交易、设备和水质使用合成示例，地图来自待现场核验的 CAD 候选。水质目录按题目范围取首 100 条。", "compact")

    heading("模型横向对比与运行口径", "models", new_page=True)
    add("横向对比采用同一发布版、题库、种子、工具与判分规则。")
    table([
        ["模型", "量化 / 上下文", "运行次数", "严格通过", "端到端 P50 / P95", "板卡峰值", "状态"],
        ["Qwen3 4B", "", "", "", "", "", "待测"],
        ["Qwen3 8B", "", "", "", "", "", "待测"],
        ["Qwen3 14B", "Q4_K_M / 8192", "230", "80 / 34.8%", "3.49 / 11.55 秒", "11,506 MiB / 70.6%", "已测"],
        ["16B 候选", "", "", "", "", "", "待测"],
        ["20-30B 候选", "", "", "", "", "", "待测"],
        ["32B 候选", "", "", "", "", "", "待测"],
    ], [80, 89, 58, 62, 88, 81, WIDTH - 458], highlight=3)
    add("运行配置", "heading")
    add(f"发布版 {summary['release']}。模型 {summary['model']}，llama.cpp Vulkan build 12973。"
        "单槽，种子 101-110，关闭思考与上下文平移。每题最多 9 次模型调用和 8 次工具调用，单次最多生成 448 token。")
    add("端到端包括模型请求与工具等待。P95 采用最近秩。显存每 250 毫秒采样，整卡容量 16,303 MiB，"
        "峰值包含其他应用占用。")
    add("评分口径", "heading")
    add("工具路径与参数 3 分，事实字段 6 分，证据 1 分。正常结束且满分才算通过。"
        "独立步骤可换序，存在依赖的步骤按规定顺序。引用须匹配实测返回的 ref。所有已运行结果进入通过率分母。")
    story.append(Paragraph(f'<link href="{SOURCE}" color="#145C55">打开 GitHub 工作簿及逐次工具证据</link>', styles["meta"]))

    heading("测试结果记录模板", "template", new_page=True)
    add("每次尝试填写一页。未执行的题目应记录跳过原因，后续横向试验沿用同一发布版及判分规则。")
    table([
        ["记录项", "填写内容"],
        ["模型与环境", "模型 ____________  量化 ____________  上下文 ____________\n"
        "权重 SHA256 ____________________________  发布版 ____________________"],
        ["试验标识", "题号 ______  难度 ______  随机种子 ______  日期与时间 ______________"],
        ["状态", "通过 / 失败 / 跳过 / 待测    运行状态或跳过原因 __________________________"],
        ["计时与显存", "端到端 ______ 秒  模型 ______ 秒  峰值 ______ MiB  整卡 ______ MiB"],
        ["评分", "工具 ____/3  事实 ____/6  证据 ____/1  合计 ____/10"],
        ["工具与参数", "\n_______________________________________________________________\n"],
        ["返回证据及引用", "\n_______________________________________________________________\n"],
        ["模型回答原文", "\n_______________________________________________________________\n"
        "_______________________________________________________________\n"],
        ["错误或复查记录", "\n_______________________________________________________________\n"],
    ], [110, WIDTH - 110])

    heading("附录 A  完整题库与逐题评分", "bank", new_page=True)
    for index, category in enumerate(CATEGORIES.values()):
        heading(category, f"category-{index}", 1, new_page=index > 0)
        for case in (item for item in CASES if item["category"] == category):
            heading_text = f"{case['id']}  /  {case['level']}  /  {case['subtype']}"
            scope = "8792 已实测" if case["scope"] == "API" else case["scope"]
            fields = [
                ("测试问题", case["question"]),
                ("预期工具", " → ".join(case["steps"])),
                ("标准答案", json_text(case["facts"])),
                ("证据与范围", " + ".join(case["evidence"]) + f"。{scope}。"),
                ("评分", rubric(case)),
            ]
            if case["fixture"]:
                fields.append(("验收夹具", case["fixture"]))
            story.append(KeepTogether([
                Paragraph(escape(heading_text), styles["heading"]),
                *(Paragraph(escape(f"{label}  {value}"), styles["compact"]) for label, value in fields),
            ]))

    heading("附录 B  230 次模型回答与运行记录", "attempts", new_page=True)
    add("按题号排列，每题 10 个种子。调用列保留实际工具路径，原文列保留最终模型输出。"
        "完整工具实参、返回值和回合数据见 GitHub 证据包。")
    for index, case in enumerate(item for item in CASES if item["scope"] == "API"):
        single = by_case[case["id"]]
        passed = sum(row["judgment"]["passed"] for row in single)
        heading(f"{case['id']}  {case['subtype']}  /  {case['level']}  /  通过 {passed}/{len(single)}",
                f"attempt-{case['id']}", 1, new_page=index > 0)
        story.extend(trial_block(row, styles) for row in sorted(single, key=lambda row: row["seed"]))

    output.parent.mkdir(parents=True, exist_ok=True)
    doc = Report(str(output), pagesize=A4, title=TITLE, author="梁子湖本体项目",
                 leftMargin=42, rightMargin=42, topMargin=43, bottomMargin=51)
    doc.multiBuild(story, onFirstPage=footer, onLaterPages=footer)
    print(f"{len(CASES)} questions, {len(trials)} trials")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=EVIDENCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    build(args.evidence, args.output)
