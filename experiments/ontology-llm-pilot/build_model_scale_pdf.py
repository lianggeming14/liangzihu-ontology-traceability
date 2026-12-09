"""Render the saved model-size benchmark and its diagnostic controls as a PDF."""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parent
TITLE = "梁子湖本体问答模型量级测试报告"
OUTPUT = ROOT / "output" / "pdf" / f"{TITLE}.pdf"
SERIES = ("4B", "8B", "14B", "32B")
STUDY = "https://github.com/lianggeming14/liangzihu-ontology-traceability/tree/199e7ce70bc33f190c161563ca945d9725b4b448/experiments/ontology-llm-pilot"
INK = colors.HexColor("#24333A")
ACCENT = colors.HexColor("#145C55")
MUTED = colors.HexColor("#53666C")
PALE = colors.HexColor("#EEF5F3")
LINE = colors.HexColor("#D5E1DF")
WIDTH = A4[0] - 96


def load_study():
    with ZipFile(ROOT / "model-scale-evidence.zip") as archive:
        data = json.loads(archive.read("summary.json"))
        rows = [json.loads(line) for line in archive.read("4B.jsonl").splitlines()]
        cues = [json.loads(line) for line in archive.read("4B-context-control.jsonl").splitlines()]
    questions = {row["case"]: row["question"] for row in rows}
    date = datetime.fromisoformat(rows[0]["time_utc"]).astimezone(timezone(timedelta(hours=8)))
    if tuple(data["metrics"]) != SERIES or len(questions) != 11:
        raise ValueError("Unexpected model sizes or question set")
    if sum(model["total"] for model in data["metrics"].values()) != 440 or len(cues) != 10:
        raise ValueError("Expected 440 primary trials and 10 context controls")
    return data, questions, date


def make_styles():
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    pdfmetrics.registerFont(TTFont("StudyText", str(fonts / "Deng.ttf")))
    pdfmetrics.registerFont(TTFont("StudyBold", str(fonts / "Dengb.ttf")))
    base = ParagraphStyle("body", fontName="StudyText", fontSize=10.6, leading=16.9,
                          spaceAfter=7, textColor=INK, wordWrap="CJK")
    return {
        "body": base,
        "title": ParagraphStyle("title", parent=base, fontName="StudyBold", fontSize=25, leading=33, spaceAfter=9),
        "section": ParagraphStyle("section", parent=base, fontName="StudyBold", fontSize=17.5, leading=23, spaceAfter=11),
        "heading": ParagraphStyle("heading", parent=base, fontName="StudyBold", fontSize=12.7, leading=18,
                                  textColor=ACCENT, spaceBefore=13, spaceAfter=5),
        "meta": ParagraphStyle("meta", parent=base, fontSize=9.4, leading=14.5, textColor=MUTED, spaceAfter=9),
        "callout": ParagraphStyle("callout", parent=base, fontName="StudyBold", textColor=ACCENT,
                                  fontSize=12.3, leading=19, spaceAfter=0),
        "cell": ParagraphStyle("cell", parent=base, fontSize=9.1, leading=13.5, spaceAfter=0),
        "numeric": ParagraphStyle("numeric", parent=base, fontSize=9.25, leading=13.5, spaceAfter=0, alignment=TA_RIGHT),
        "tablehead": ParagraphStyle("tablehead", parent=base, fontName="StudyBold", fontSize=9.2, leading=13.2,
                                     spaceAfter=0, textColor=colors.white),
        "numhead": ParagraphStyle("numhead", parent=base, fontName="StudyBold", fontSize=9.2, leading=13.2,
                                   spaceAfter=0, alignment=TA_RIGHT, textColor=colors.white),
    }


def grid(rows, widths, styles, numeric=(), highlight=None, leading_pad=7):
    values = []
    for index, row in enumerate(rows):
        cells = []
        for col, value in enumerate(row):
            if index == 0:
                name = "numhead" if col in numeric else "tablehead"
            elif col in numeric:
                name = "numeric"
            else:
                name = "cell"
            cells.append(Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[name]))
        values.append(cells)
    table = Table(values, colWidths=widths, repeatRows=1, hAlign="LEFT")
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), leading_pad),
        ("BOTTOMPADDING", (0, 0), (-1, -1), leading_pad),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, LINE),
    ]
    if highlight is not None:
        commands.append(("BACKGROUND", (0, highlight), (-1, highlight), colors.HexColor("#DDEEE9")))
    table.setStyle(TableStyle(commands))
    return table


def draw_footer(canvas, doc):
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(48, 39, A4[0] - 48, 39)
    canvas.setFillColor(MUTED)
    canvas.setFont("StudyText", 8.5)
    canvas.drawString(48, 24, "梁子湖本体项目  /  公开 CAD 快照测试")
    canvas.drawRightString(A4[0] - 48, 24, str(doc.page))


def main():
    data, questions, date = load_study()
    styles = make_styles()
    metrics = data["metrics"]
    configs = data["configurations"]
    diagnostic = data["diagnostic_cases"]
    content = []

    def add(text, style="body"):
        content.append(Paragraph(escape(text), styles[style]))

    def section(title):
        content.append(PageBreak())
        add(title, "section")

    add(f"{date:%Y 年 %m 月 %d 日}  |  本机推理对照  |  公开 CAD 快照", "meta")
    add(TITLE, "title")
    middle, largest = metrics["14B"], metrics["32B"]
    lead = (f"14B 通过 {middle['passed']}/110，端到端耗时中位数 {middle['p50_s']:.2f} 秒。"
            f"32B 多通过 {largest['passed'] - middle['passed']} 次，耗时中位数 {largest['p50_s']:.2f} 秒。"
            "在这台电脑和这套题上，14B 在准确率和响应速度之间更均衡。")
    callout = Table([[Paragraph(escape(lead), styles["callout"])]], colWidths=[WIDTH], hAlign="LEFT")
    callout.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), PALE), ("LEFTPADDING", (0, 0), (0, 0), 12),
                                ("TOPPADDING", (0, 0), (0, 0), 10), ("BOTTOMPADDING", (0, 0), (0, 0), 10)]))
    content.append(callout)
    add("四档模型总成绩", "heading")
    rows = [("模型", "答案通过", "整卡显存峰值", "耗时中位数", "耗时 P95")]
    for model in SERIES:
        m = metrics[model]
        rows.append((model, f"{m['passed']}/{m['total']}（{m['passed']/m['total']:.1%}）",
                     f"{m['vram_peak_mib']:,} MiB（{m['vram_peak_pct']:.1f}%）",
                     f"{m['p50_s']:.2f} s", f"{m['p95_s']:.2f} s"))
    content.append(grid(rows, [47, 107, 145, 99, WIDTH - 398], styles, numeric=(1, 2, 3, 4), highlight=3))
    content.append(Spacer(1, 6))
    add("四档均命中 110/110 次预期工具查询。显存每 250 ms 采样一次，为包含桌面进程的整卡用量。"
        "耗时包括各轮模型请求、查询和回传，模型加载与下载耗时另计。", "meta")
    add("资源与推理放置", "heading")
    rows = [("模型", "GGUF 权重大小", "启动前显存", "解码中位速度", "推理放置")]
    for model in SERIES:
        m = metrics[model]
        placement = "GPU 41/65 层，其余由 CPU 处理" if model == "32B" else "Vulkan GPU"
        rows.append((model, f"{configs[model]['weight_bytes'] / 1024**3:.2f} GiB", f"{m['vram_baseline_mib']:,.0f} MiB",
                     f"{m['decode_tps_p50']:.1f} tok/s", placement))
    content.append(grid(rows, [47, 101, 88, 92, WIDTH - 328], styles, numeric=(1, 2, 3)))
    content.append(Spacer(1, 6))
    add("32B 全卡放置估算需要 20,669 MiB，启动时 Vulkan 可用 15,223 MiB。软件据此采用 CPU/GPU 分层，"
        "表中的显存峰值和推理时长均为该分层配置实测结果。")
    add("试验设计", "heading")
    s = configs["4B"]["sampling"]
    add("11 道固定题 × 10 个 seed × 4 档 Qwen3 Q4_K_M，共 440 次主实验，另有 10 次上下文对照。"
        "RTX 5070 Ti，llama.cpp Vulkan build 12973，主实验上下文 8,192，关闭思考并禁用提示词缓存。")
    add(f"种子 101 至 110，temperature {s['temperature']}，top_p {s['top_p']}，top_k {s['top_k']}。"
        "各模型沿用同一提示词和同一组只读工具。", "meta")

    section("逐题结果")
    add("每个模型在每道题运行 10 次。表内数值为按同一判定口径通过的次数。", "meta")
    rows = [("题号", "问题", *SERIES)]
    for case, question in questions.items():
        result = data["case_passes"][case]
        rows.append((case, question.replace("？如果", "？\n如果"), *(f"{result[model]}/10" for model in SERIES)))
    columns = [35, WIDTH - 35 - 38 * 4, 38, 38, 38, 38]
    content.append(grid(rows, columns, styles, numeric=(2, 3, 4, 5), leading_pad=6.5))
    content.append(Spacer(1, 9))
    add("种子间的变化", "heading")
    ranges = []
    for model in SERIES:
        scores = list(data["seed_passes"][model].values())
        ranges.append(f"{model} 为 {min(scores)} 至 {max(scores)} 题")
    add("每个 seed 都跑相同的 11 题。观察到的通过题数范围分别是 " + "，".join(ranges) + "。"
        "这些重复用于观察固定题集的作答稳定性。")
    add("判定口径", "heading")
    add("通过要求命中预期的工具查询，并正确回答该题的关键事实及适用来源。"
        "自动规则统一复评，人工核对典型错答，尤其是截断表述与来源行号。现场状态与在线本体服务另行验收。")

    section("错误归因与上下文对照")
    add("同一份工具证据下的作答差异", "heading")
    rows = [("模型", "两塘面积正确", "面积及来源全对", "摄像头事实正确", "具体来源正确")]
    for model in SERIES:
        area, cam = diagnostic["E02"][model], diagnostic["E04"][model]
        rows.append((model, f"{area['facts_ok']}/10", f"{area['passed']}/10", f"{cam['facts_ok']}/10", f"{cam['citation_ok']}/10"))
    content.append(grid(rows, [49, 111, 113, 112, WIDTH - 385], styles, numeric=(1, 2, 3, 4)))
    content.append(Spacer(1, 7))
    add("两塘面积题 E02 的原值为 9639.690994825563 m² 和 9639.691047438304 m²。两项保留两位小数后均为 9639.69 m²。"
        "4B 常写成 9640.00 m²，8B 常写成 9639.70 m²。14B、32B 两项数值都答对，14B 有一次漏引来源。")
    add("摄像头题 E04 中，32B 十次均给出具体来源，但 seed 108 漏答在线状态。"
        "引用写对和答全问题是两项独立的验收条件。")
    add("关系截断题的上下文对照", "heading")
    control = data["context_control"]
    e08 = data["case_passes"]["E08"]["4B"]
    rows = [("4B 上下文", "请求超限", "生成回答", "整题通过"),
            ("4,096", f"{control['failures'].get('context_limit', 0)}/10", f"{control['answered']}/10", f"{control['passed']}/10"),
            ("8,192", "0/10", "10/10", f"{e08}/10")]
    content.append(grid(rows, [125, 125, 125, WIDTH - 375], styles, numeric=(1, 2, 3)))
    content.append(Spacer(1, 7))
    add("同一模型、题目和种子下，提高上下文消除了请求被拒问题。4B 在 8,192 下的答案仍误判了结果完整性。"
        "同时声称结果完整和已截断，按失败计。")
    add("主实验失败分布", "heading")
    rows = [("模型", "事实错误", "来源错误", "工具或推理失败")]
    for model in SERIES:
        exceptions = metrics[model]["failures"]
        facts, cites = exceptions.get("answer_facts", 0), exceptions.get("citation", 0)
        rows.append((model, facts, cites, sum(exceptions.values()) - facts - cites))
    content.append(grid(rows, [91, 111, 111, WIDTH - 313], styles, numeric=(1, 2, 3), leading_pad=5.5))
    content.append(Spacer(1, 7))
    add("每次失败按首个未满足的条件统计。", "meta")
    add("可复核记录", "heading")
    content.append(Paragraph("依据为公开 CAD 快照与已归档的 450 条试验记录。"
                             f'<link href="{STUDY}" color="#145C55">已核对的试验目录</link>中的 '
                             "model-scale-evidence.zip 保留逐次原答、工具证据、耗时与显存。", styles["body"]))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(OUTPUT), pagesize=A4, leftMargin=48, rightMargin=48, topMargin=44, bottomMargin=54,
                            title=TITLE, author="梁子湖本体项目", subject="模型通过率 显存耗时与错误归因")
    doc.build(content, onFirstPage=draw_footer, onLaterPages=draw_footer)
    print(OUTPUT)


if __name__ == "__main__":
    main()
