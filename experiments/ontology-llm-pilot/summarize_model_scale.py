"""Build the model-size scorecard and a ZIP containing all scored trial records."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median
from zipfile import ZIP_DEFLATED, ZipFile

from benchmark_model_scale import CASES, SEEDS
from model_scale_checks import judge
from pilot import ROOT


SIZES = ("4B", "8B", "14B", "32B")
PLACEMENT = {"4B": "Vulkan GPU", "8B": "Vulkan GPU", "14B": "Vulkan GPU", "32B": "Vulkan GPU 放置 41/65 层"}


def read_trials(path, expected):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if {(row["case"], row["seed"]) for row in rows} != expected or len(rows) != len(expected):
        raise ValueError(f"Incomplete or duplicate trial records in {path.name}")
    for row in rows:
        row["judgment"] = judge(row["case"], row)
    return rows


def p95(values):
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def collect_metrics(rows):
    vram_peak = max(row["vram"]["peak_mib"] for row in rows)
    gpu_pct = max(row["vram"]["peak_pct"] for row in rows)
    base = median(row["vram"]["baseline_mib"] for row in rows)
    times = [row["wall_seconds"] for row in rows]
    latency = [row["wall_seconds"] for row in rows if row["status"] == "answered"]
    rates = [req["timings"]["predicted_per_second"] for row in rows for req in row["requests"]
             if (req.get("timings") or {}).get("predicted_n", 0) and req["timings"].get("predicted_per_second")]
    return {
        "total": len(rows), "tool_ok": sum(row["judgment"]["tool_ok"] for row in rows),
        "passed": sum(row["judgment"]["passed"] for row in rows), "answered": len(latency),
        "vram_peak_mib": vram_peak, "vram_baseline_mib": base, "vram_peak_pct": gpu_pct,
        "p50_s": median(times), "p95_s": p95(times), "answered_p50_s": median(latency) if latency else None,
        "decode_tps_p50": median(rates) if rates else None,
        "failures": dict(Counter(row["judgment"]["failure"] for row in rows if row["judgment"]["failure"])),
    }


def answer_index(runs):
    lines = ["# 模型逐次回答", ""]
    for model, rows in runs.items():
        lines.extend((f"## {model}", ""))
        for case, question in CASES.items():
            lines.extend((f"### {case}", "", question, ""))
            for row in (item for item in rows if item["case"] == case):
                outcome = "通过" if row["judgment"]["passed"] else row["judgment"]["failure"]
                lines.extend((f"#### Seed {row['seed']} · {outcome} · {row['wall_seconds']:.2f} s", "",
                              row.get("answer") or row.get("error") or "无回答文字", ""))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".runtime" / "scale-study")
    args = parser.parse_args()
    trial_keys = {(case, seed) for case in CASES for seed in SEEDS}
    runs = {size: read_trials(args.directory / f"{size}.jsonl", trial_keys) for size in SIZES}
    control = read_trials(args.directory / "4B-context-control.jsonl", {("E08", seed) for seed in SEEDS})
    config = {size: rows[0]["config"] for size, rows in runs.items()}
    for size, rows in runs.items():
        if any(row["config"] != config[size] for row in rows) or config[size]["context"] != 8192:
            raise ValueError(f"Mixed or unexpected configuration in {size}")
    if any(row["config"]["context"] != 4096 for row in control):
        raise ValueError("The context control must be set to 4096")
    metrics = {size: collect_metrics(rows) for size, rows in runs.items()}
    seed_scores = {
        size: {seed: sum(row["seed"] == seed and row["judgment"]["passed"] for row in rows) for seed in SEEDS}
        for size, rows in runs.items()
    }
    scores = {
        case: {size: sum(row["case"] == case and row["judgment"]["passed"] for row in rows) for size, rows in runs.items()}
        for case in CASES
    }
    context_control = collect_metrics(control)
    result = {"configurations": config, "metrics": metrics, "case_passes": scores,
              "seed_passes": seed_scores, "context_control": context_control}
    comparison = {}
    for case in ("B01", "E02", "E04", "E08"):
        comparison[case] = {}
        for size, rows in runs.items():
            group = [row for row in rows if row["case"] == case]
            comparison[case][size] = {
                "facts_ok": sum(row["judgment"]["facts_ok"] for row in group),
                "citation_ok": sum(row["judgment"]["citation_ok"] is True for row in group),
                "passed": scores[case][size],
            }
    result["diagnostic_cases"] = comparison
    middle, largest = metrics["14B"], metrics["32B"]

    report = [
        "# 梁子湖本体问答模型量级对照", "",
        f"本机实测中，14B 通过 {middle['passed']}/{middle['total']}，32B 通过 {largest['passed']}/{largest['total']}。"
        f"端到端耗时中位数分别是 {middle['p50_s']:.2f} 秒和 {largest['p50_s']:.2f} 秒。"
        "在这套公开快照题上，14B 以较低时延接近 32B 的通过率。", "",
        "主实验共 440 次。沿用已验收公开 CAD 快照的 11 道题，4 个 Qwen3 Q4_K_M 模型档位各用相同的 10 个 seed 串行执行。"
        "模型通过相同的两个只读工具取得证据，推理引擎为 llama.cpp Vulkan build 12973，RTX 5070 Ti。主实验固定 8192 上下文、关闭思考、禁用提示词缓存。"
        "14B 作为 Qwen3 同系列中间档。 [Qwen3 模型系列](https://github.com/QwenLM/Qwen3)", "",
        "| 模型 | 答案通过 | 工具命中 | 权重大小 | 板卡显存峰值 | 启动前显存 | 端到端中位数 | 端到端 p95 | 解码中位速度 | 推理放置 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for size, m in metrics.items():
        speed = f"{m['decode_tps_p50']:.1f} tok/s" if m["decode_tps_p50"] is not None else "缺失"
        report.append(f"| {size} | {m['passed']}/{m['total']} ({m['passed']/m['total']:.1%}) | {m['tool_ok']}/{m['total']} | "
                      f"{config[size]['weight_bytes']/1024**3:.2f} GiB | "
                      f"{m['vram_peak_mib']:,} MiB ({m['vram_peak_pct']:.1f}%) | {m['vram_baseline_mib']:,} MiB | "
                      f"{m['p50_s']:.2f} s | {m['p95_s']:.2f} s | {speed} | {PLACEMENT[size]} |")
    report += ["", "显存是每 250 ms 采样的整卡用量，包含桌面和其他进程。端到端耗时包含模型的各轮请求、查询和回传，"
               "包含失败请求和首条推理的预热开销。模型加载、下载耗时单独发生。解码速度是各次模型请求的生成速率中位数。32B 的速度受 CPU/GPU 分层影响。", "",
               "32B 全卡放置的启动估算需要 20,669 MiB，超过当时 Vulkan 可用的 15,223 MiB。实际把 41/65 层放在 GPU，其余由 CPU 处理。", "",
               "## 逐题通过数", "", "| 题号 | 问题 | 4B | 8B | 14B | 32B |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for case, values in scores.items():
        report.append(f"| {case} | {CASES[case]} | " + " | ".join(f"{values[size]}/10" for size in SIZES) + " |")
    ranges = [f"{size} 为 {min(counts.values())}–{max(counts.values())}/11" for size, counts in seed_scores.items()]
    report += ["", "按各 seed 分别统计 11 题的通过数，观察到的范围是" + "，".join(ranges) + "。"]
    report += ["", "## 上下文对照", "",
               f"同一 4B、同一道 E08 和同组 seed，在 4096 上下文下有 {context_control['failures'].get('context_limit', 0)}/10 次上下文超限，"
               f"通过 {context_control['passed']}/10。8192 的主实验有 "
               f"{sum(row['case'] == 'E08' and row['status'] == 'answered' for row in runs['4B'])}/10 次生成了回答，"
               f"其中 {scores['E08']['4B']}/10 次正确说明关系结果被截断并给出两个正确对象。", "",
               "## 数值与来源错误", "",
               "| 模型 | E02 两项面积正确 | E02 面积与来源均通过 | E04 摄像头事实正确 | E04 具体来源通过 |", "| --- | ---: | ---: | ---: | ---: |"]
    for size in SIZES:
        area, source = comparison["E02"][size], comparison["E04"][size]
        report.append(f"| {size} | {area['facts_ok']}/10 | {area['passed']}/10 | {source['facts_ok']}/10 | {source['citation_ok']}/10 |")
    report += ["", "E02 的工具证据为 9639.690994825563 m² 和 9639.691047438304 m²，保留两位小数均为 9639.69 m²。"
               "4B 常报 9640.00 m²，8B 常报 9639.70 m²。对同一工具证据改变模型后仍出现这些误差，数值舍入应由程序给出。"
               "E04 的具体来源可以从工具响应直接取得，逐题判定区分事实正确和引用正确。", "",
               "| 模型 | 事实错误 | 来源错误 | 工具未命中 | 上下文超限 | 输出超限及其他 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for size, m in metrics.items():
        errors = m["failures"]
        keys = ("answer_facts", "citation", "tool_lookup", "context_limit")
        counts = [errors.get(key, 0) for key in keys]
        report.append(f"| {size} | " + " | ".join(str(v) for v in counts) + f" | {sum(errors.values()) - sum(counts)} |")
    report += ["", "每次失败按首个未满足的条件计数，避免重复统计。", "",
               "## 判定口径", "", "答案需命中预期的工具查询，并符合该题关键事实及适用来源要求。"
               "每个 seed 对应的所有调用、输入、工具证据、原答、耗时、显存和判定收录在 `model-scale-evidence.zip`。"
               "评判使用固定规则并人工核对了典型错答，包括截断表述和引用写法。共 11 道题，重复 seed 用于估计这些题的采样稳定性。联调基于公开快照。", ""]
    (ROOT / "model-scale-results.md").write_text("\n".join(report), encoding="utf-8")
    with ZipFile(ROOT / "model-scale-evidence.zip", "w", compression=ZIP_DEFLATED, compresslevel=7) as archive:
        for size, rows in runs.items():
            archive.writestr(f"{size}.jsonl", "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n")
        archive.writestr("4B-context-control.jsonl", "\n".join(json.dumps(row, ensure_ascii=False) for row in control) + "\n")
        archive.writestr("responses.md", answer_index(runs))
        archive.writestr("summary.json", json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(metrics, ensure_ascii=True))


if __name__ == "__main__":
    main()
