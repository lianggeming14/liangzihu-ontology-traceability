"""Run eight additional questions with the original CAD pilot client."""

import argparse
import json
from datetime import datetime, timezone

from pilot import DEFAULT_SNAPSHOT, PROMPT_VERSION, ROOT, Snapshot, complete_local, run_case


CASES = {
    "E01": "请按完整名称查新屋湾毛家湾塘口01，报告面积、周长、计算口径和来源。",
    "E02": "分别查 CAD-ABCD-TG01 和 CAD-XWM-TG02 的面积，给出两条记录的面积和各自来源行号。面积保留两位小数。",
    "E03": "CAD-ABCD-TG03 的实际水深和实际蓄水量各是多少？如果只查到平面面积，说明它能不能作为蓄水量。",
    "E04": "请查摄像头候选 23 与哪个田块有空间关系，并给出田块 ID、关系口径和来源。它现在在线吗？",
    "E05": "摄像头候选 06 的空间关联指向哪个田块？请查快照。能否确认它在线？",
    "E06": "对 CAD-ABCD-T01 按对象查询空间关系。哪些摄像头候选在这个田块内？请列编号并引用来源行号。",
    "E07": "我只知道叫塘口01。请查这个名称的面积。",
    "E08": "查 region-ABCD 在工具结果中的关系。结果是否完整？举出两个你实际查到的关联对象 ID。",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES))
    args = parser.parse_args()
    snapshot = Snapshot.load(DEFAULT_SNAPSHOT)
    model = "Qwen3-4B-Q4_K_M"
    endpoint = "http://127.0.0.1:8877/v1/chat/completions"
    report = {
        "mode": "public_cad_snapshot_local_model",
        "snapshot_id": snapshot.snapshot_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "prompt_version": PROMPT_VERSION,
        "model": model,
        "cases": {},
    }
    target = ROOT / ".runtime" / (f"expanded-{args.case}.json" if args.case else "expanded-run.json")
    target.parent.mkdir(exist_ok=True)
    for case_id in [args.case] if args.case else CASES:
        run = run_case(snapshot, lambda messages: complete_local(endpoint, model, messages), CASES[case_id])
        report["cases"][case_id] = run
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{case_id}: {run['status']}, {len(run['tool_trace'])} call(s)", flush=True)


if __name__ == "__main__":
    main()
