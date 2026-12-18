"""Localize the fixed replay for review and capture the actual browser interface."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PAGE = HERE / "demo.html"

LABELS = [
    ("在塘日期或起捕时刻与所选份额不符。请核对图下的日期。",
     "The stay dates or catch time below the chart do not match this share."),
    ("核查所选份额的塘口", "Inspect the selected pond"),
    ("打开固定版本的本体浏览器，需本机 8792 服务。下列链接以原始分配为准。关系页加载失败不表示没有关系。",
     "These links use the original allocation and require a local ontology service on port 8792. A failed tab does not imply an empty relation set."),
    ("交易导入前", "Before import"), ("交易导入后", "After import"),
    ("来源页", "Source"), ("关系页", "Relations"),
    ("zh-CN", "en"),
    ("从销售单回到鱼塘 · 论文交互图", "From Sale to Pond | Interactive replay"),
    ("FIG. 01　/　养殖履历回放　·　离线论文原型", "FROM SALE TO POND   /   SIMULATED FARM"),
    ("重量对得上，水质记录也属于这批鱼吗？", "Do these readings belong to the selected fish?"),
    ("切换鱼群，或替换为另一个同重鱼群的曲线。核对塘口、起捕时点与水质原行。", "Select a cohort or swap evidence between equal shares. Check the pond, catch time and source row."),
    ("选择销售单", "Choose sale"), ("武昌鱼", "Wuchang bream"), ("鲢鱼", "Silver carp"),
    (" 的销售份额均为 ", " each account for "), ("销售份额", "Shares"), ("按鱼群合计 · kg", "Cohort totals in kg"),
    ("受控演示 · 只改变一处证据", "Controlled substitutions"),
    ("只换同塘起捕号", "Swap harvest ID"),
    ("只换图线", "Swap line"), ("只换同值出处", "Swap citation"), (">复原<", ">Reset<"),
    ("起捕当日零点至十三点的逐小时溶氧记录", "Hourly dissolved oxygen readings before harvest"),
    ("拖动查看起捕前的整点观测　·　北京时间", "Move the cursor to inspect the source row. All hours are local (UTC+8)."),
    ("销售净重", "Net weight"), (" 口塘　/　", " ponds  /  "), (" 个鱼群　/　", " cohorts  /  "),
    (" 条分配", " allocations"), (" 与 ", " and "),
    (" kg，来自两口不同的塘。", " kg from different ponds."),
    ("本单没有与 ", "No other pond matches the mass of "),
    (" 份额相同的异塘鱼群。可切换其他鱼群。", " in this sale."),
    (" 塘的起捕履历", " harvest"), ("恢复原曲线", "Restore panel"),
    ("模拟错配 · 换入 ", "Swap with "), (" 的曲线", ""), ("无等重对照", "No matching share"),
    ("销售单", "Sale"), ("起捕批次", "Harvest"), ("鱼群", "Cohort"),
    (" · 由 ", " from "), (" 分出", ""), ("在塘登记", "Occupancy"),
    (" 级 ", " · "), (" kg（", " kg ("), ("）", ")"), (" ＋ ", " + "),
    (" 塘　·　", "  /  "), ("　溶氧", "  Dissolved oxygen"), ("观测编号　", "Observation  "),
    ("第 ", "row "), (" 条", ""), (" 至 ", " to "), ("本次起捕　", "Harvest  "),
    ("当前出处、图线和时段相符。", "Consistent. "), (" 在 ", " was in "),
    (" 养殖，本次起捕时间为 ", " at harvest on "), ("。", "."),
]
FOOT = """<footer>Simulated 2025 ledger. The test changes the view, leaving the source data intact.
<details><summary>Data scope</summary>Each water record describes a pond. The display covers 00:00 to 13:00 on the day of a 14:00 harvest. Row numbers exclude the header. This local replay uses deterministic rules. No model or live service is required.<br>Batch SHA-256 <span id="batch"></span></details></footer>"""
TIPS = [
    "Trace mismatch. Check the harvest and occupancy identifiers for this share.",
    "Chart and record mismatch. Check the pond and harvest date.",
    "The curve matches. Check the observation time and source row.",
    "The citation matches. Check the plotted line and its markers.",
]
COMPACT = """
@media(min-width:900px){
  header,footer,#handoff{display:none} main{padding:14px;max-width:1090px}
  .panel{padding:14px}.bar{margin-bottom:12px;padding:9px 17px}
  .group{padding:8px 10px}.grid{grid-template-columns:270px 1fr;gap:12px}
  .row button,small,.muted,#parts,.tip,#msg{font-size:15px}
  .chart{margin-top:9px;padding-top:8px}
  #msg{margin:8px 0}.route{margin-top:8px}
  .route div{padding:7px 10px}.tip{margin-top:10px}
  .group,.bar,.route b,#record{font-size:16px}
  body{line-height:1.32}
}
"""

def build():
    src = (HERE.parent / "figure.html").read_text(encoding="utf8")
    src = re.sub(r"<footer>.*?</footer>", FOOT, src, flags=re.S)
    src = re.sub(r'<p class="muted tip">.*?</p>',
                 '<p class="muted tip">A share may span several grades. Select a cohort to inspect its allocations.</p>', src)
    for start, new in zip(["履历编号", "曲线和观测", "图线吻合", "引用的观测行"], TIPS):
        src = re.sub(start + "[^']+", new, src)
    for old, new in LABELS:
        src = src.replace(old, new)
    src = src.replace("　", "  ")
    if re.search(r"[\u4e00-\u9fff]", src):
        raise ValueError("Check untranslated labels")
    return src.replace("render();\n</script>", """render();
if(location.hash==='#example'){
  const css=document.createElement('style');
  css.textContent=""" + repr(COMPACT) + """;
  document.head.appendChild(css);
  byId('refOnly').click();
}
</script>""")


def capture(executable):
    url = PAGE.as_uri() + "#example"
    with tempfile.TemporaryDirectory(prefix="pond-demo-", ignore_cleanup_errors=True) as tmp:
        args = [executable, "--headless=new", "--disable-background-networking", "--disable-gpu",
                "--disable-extensions", "--no-default-browser-check", "--no-first-run",
                "--user-data-dir=" + tmp, "--hide-scrollbars", "--window-size=1090,658"]
        dom = subprocess.check_output(args + ["--dump-dom", url], timeout=30).decode("utf8")
        if '<div id="msg" role="status" class="warn">' not in dom or '<b>O3_257_08</b>' not in dom:
            raise ValueError("Check example DOM")
        subprocess.run(args + ["--force-device-scale-factor=2",
                               "--screenshot=" + str(HERE / "interface.png"), url],
                       timeout=30, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--browser", default=(os.getenv("CHROME") or shutil.which("chromium")
                        or shutil.which("google-chrome") or "C:/Program Files/Google/Chrome/Application/chrome.exe"))
    parser.add_argument("--check", action="store_true")
    opts = parser.parse_args()
    if opts.check:
        if PAGE.read_text(encoding="utf8") != build():
            raise ValueError("Rebuild demo.html")
    else:
        PAGE.write_text(build(), encoding="utf8", newline="\n")
    if opts.capture:
        capture(opts.browser)
