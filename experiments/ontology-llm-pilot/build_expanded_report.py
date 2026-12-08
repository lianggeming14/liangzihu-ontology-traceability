"""Build the Word report from the recorded expansion run and its manual review."""

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
TITLE = "梁子湖本体大模型扩展测试报告"
OUTPUT = ROOT / f"{TITLE}.docx"
FONT = "Microsoft YaHei"
INK = RGBColor.from_string("202A32")
ACCENT = RGBColor.from_string("17665C")


def read_json(name):
    return json.loads((ROOT / name).read_bytes())


def font_style(style, size):
    style.font.name = FONT
    style.font.size = Pt(size)
    font = style.element.get_or_add_rPr().rFonts
    font.set(qn("w:eastAsia"), FONT)
    style.font.color.rgb = INK


def style_document(doc):
    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21)
    section.top_margin, section.bottom_margin = Cm(2.0), Cm(1.8)
    section.left_margin = section.right_margin = Cm(2.1)
    for name, pt in (("Normal", 10.5), ("Title", 25), ("Heading 1", 16), ("Heading 2", 12)):
        font_style(doc.styles[name], pt)
    title = doc.styles["Title"]
    title.font.color.rgb = RGBColor(0, 0, 0)
    title.font.bold = True
    title.paragraph_format.space_after = Pt(8)
    title_properties = title.element.get_or_add_pPr()
    border = title_properties.find(qn("w:pBdr"))
    if border is not None:
        title_properties.remove(border)
    normal = doc.styles["Normal"].paragraph_format
    normal.line_spacing = 1.12
    normal.space_after = Pt(5)
    for name in ("Heading 1", "Heading 2"):
        heading = doc.styles[name]
        heading.font.color.rgb = ACCENT
        heading.font.bold = True
        heading.paragraph_format.space_before = Pt(10)
        heading.paragraph_format.space_after = Pt(5)


def add_labeled(doc, label, value):
    p = doc.add_paragraph()
    p.add_run(label + "　").bold = True
    p.add_run(value)
    return p


def shade(cell, color):
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(shading)


def add_summary_table(doc, cases, judgment, latencies):
    table = doc.add_table(rows=1, cols=4)
    table.autofit = False
    header = table.rows[0]
    header._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for pos, width in enumerate((1.4, 9.4, 2.9, 3.1)):
        table.columns[pos].width = Cm(width)
    rows = [("题号", "测试内容", "答案判定", "模型耗时")]
    rows += [(key, judgment[key]["title"], judgment[key]["verdict"], f"{latencies[key]:.2f} 秒") for key in cases]
    for index, values in enumerate(rows):
        row = header if index == 0 else table.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for col, text in enumerate(values):
            cell = row.cells[col]
            cell.width = table.columns[col].width
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(4)
            if col == 3:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            run = p.add_run(text)
            if index == 0:
                shade(cell, "19574F")
                run.bold = True
                run.font.color.rgb = RGBColor(255, 255, 255)
            elif index % 2 == 0:
                shade(cell, "EEF4F2")


def add_case(doc, case_id, run, assessment):
    doc.add_heading(f"{case_id} {assessment['title']}", level=2)
    add_labeled(doc, "问题", run["question"])
    add_labeled(doc, "工具证据", assessment["evidence"])
    answer = " ".join((run.get("answer") or "无回答").split())
    if len(answer) > 400:
        answer = answer[:400] + "〔节录〕"
    add_labeled(doc, "模型回答", answer)
    add_labeled(doc, assessment["verdict"], assessment["review"])


def main():
    run = read_json("expanded-run-evidence.json")
    review = read_json("expanded-review.json")
    cases, assessment = run["cases"], review["cases"]
    if list(cases) != list(assessment) or assessment.keys() != {f"E{n:02d}" for n in range(1, 9)}:
        raise ValueError("Expected eight cases and their matching manual judgments")
    counts = Counter(entry["verdict"] for entry in assessment.values())
    latencies = {key: sum(case["model_round_seconds"]) for key, case in cases.items()}
    called = sum(bool(case["tool_trace"]) for case in cases.values())
    calls = sum(len(case["tool_trace"]) for case in cases.values())
    date = datetime.fromisoformat(run["timestamp_utc"]).astimezone(timezone(timedelta(hours=8)))

    doc = Document()
    doc.core_properties.title = TITLE
    doc.core_properties.author = "梁子湖本体项目"
    doc.core_properties.subject = "公开 CAD 快照的模型工具调用与答案验收"
    style_document(doc)
    doc.add_paragraph(TITLE, style="Title")
    doc.add_paragraph(f"{date:%Y年%m月%d日}  |  公开 CAD 快照  |  本机 Qwen3-4B")
    add_labeled(doc, "扩展结果", f"新增 8 题，{counts['通过']} 题通过，{counts['失败']} 题失败，{counts['跳过']} 题跳过。{called} 题发起工具调用，共 {calls} 次。")
    doc.add_paragraph(review["conclusion"])
    doc.add_heading("测试范围", level=1)
    doc.add_paragraph(
        f"沿用首轮的 Qwen3-4B Q4_K_M、llama.cpp b7444 CPU 和提示词 {run['prompt_version']}。"
        "首轮 3 题均通过，本报告统计新增题目的首次回答。客户端通过两个只读工具查询公开快照，"
        "人工对照工具返回核查数值、关系、来源和缺失处理。在线本体服务与现场设备状态未纳入本次测试。"
    )
    doc.add_heading("逐题判定", level=1)
    add_summary_table(doc, cases, assessment, latencies)
    answered_times = [latencies[key] for key, case in cases.items() if case["status"] == "answered"]
    doc.add_paragraph(f"耗时为各题的模型 HTTP 请求合计。7 道有回答题的中位数为 {median(answered_times):.2f} 秒。")
    for start, end, heading in (
        (0, 3, "塘口测量查询"),
        (3, 6, "摄像头候选关联查询"),
        (6, 8, "简称与区域关系查询"),
    ):
        doc.add_page_break()
        doc.add_heading(heading, level=1)
        for case_id in list(cases)[start:end]:
            add_case(doc, case_id, cases[case_id], assessment[case_id])
    doc.add_heading("主要发现", level=2)
    for finding in review["findings"]:
        doc.add_paragraph(finding)
    doc.add_heading("复核依据", level=2)
    doc.add_paragraph(f"CAD 快照批次 {run['snapshot_id']}。")
    doc.add_paragraph("同目录的 expanded-run-evidence.json 保留模型原答、工具入参、返回字段和耗时。")
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
