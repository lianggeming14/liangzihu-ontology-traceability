# 从销售单回到鱼塘 · ICME 2027 英文初稿

**From Sale to Pond: Auditing Visual Evidence for Aquaculture Digital Twins**

[六页匿名初稿](main.pdf) · [LaTeX 源码](main.tex) · [英文回放](demo.html) · [中文回放](../figure.html) · [智能体证据页](../evidence.html) · [逐类回放计数](../replay.json)

2026 年 12 月 18 日。当前为可评阅初稿，尚未投稿。下载 HTML 后用本地浏览器打开。英文版不需要服务器。在销售单 SALE000001 选中 C13，点击 **Swap citation**，再点 **Reset**。同一时刻的两个读数都是 6.01 mg/L，曲线不动，引用的塘口却变了。**Swap line** 演示相反的错误。

![英文回放界面，演示替换同值引用](interface.png)

## 审稿时先看这三处

1. **第 1 页和第 4 页**用同单等重的两批鱼说明研究问题。空间图来自 CAD 候选，未将候选塘与台账模拟塘按名称硬连。原始销售和后续 50 笔模拟交易来自不同批次。
2. **第 5 页表 2**以浏览器最终显示的 14 个时刻为核验对象。原始 56 个视图均未误报。另有 312 个构造错误，其中异塘整组替换 104 个、只替换曲线与标记 104 个、同值引用错配 48 个、跨日期替换 56 个。联合检查全部检出，单次复原后曲线、点列和指定时刻出处均符合预期。等价 SQL 核查给出相同判断。结果只覆盖一个规则模拟场、两个起捕日、12 条塘日时间序列。48 个同值错引只涉及 6 个无向塘对与时刻组合。
3. **第 5–6 页**报告原浏览器的实际失败。原发布 18 个不同入口中 17 个通过。P05 的 21,425 条入向关系由四块 4,800 条、一块 2,204 条和新增的 21 条构成。原客户端预期 5 片，且只接受带序号的分片文件名。来源页能开，关系页报错。隔离读取器按校验过的实际片长定位后，18 个入口均通过。第 1784–1786 页的 29 个来源标识依次吻合，切回原版再次复现失败。未更改服务或发布数据。兼容读取器在首次访问时加载六片，未测内存与延迟。

## 证据口径

- [主体系统核查](../system_audit.py)重计 66 表明细的 810,891 条已解析唯一关系，与下一版聚合图中的 313 组计数逐组一致。另有 43 条未解析关系。地图 81 个显示面片保留 88 条对象关联。该核查没有重跑 PostgreSQL、Jena、SHACL 或现场验收。
- [回放程序](../replay.py)从公开分片新建内存 SQLite，独立计算每笔分配的起捕、在塘窗口和 14 个水质原行。程序在临时页面完成正常渲染后替换指定元素，遍历全部有向组合，检查图例、读数、引用和 SVG 点列。测试不依赖告警颜色或注入标记。原交互按钮每次只给出一个可用对照。浏览器复验用中文版，图 3 是切换到同值错引的英文本地化界面。两版共享同一批数据。检验不覆盖遮挡、CSS 变换或像素识别。
- [证据桥](../evidence_bridge.py)读取已发布的独立工具记录，未重新调用模型。23 个可执行任务各 10 次，严格通过 80/230，另 7 题未接通。600 次工具调用中 287 次有可链接对象，来自 179 次运行。12 个对象对应 18 个不同入口。原版失效的 P05 关系入口涉及 19 次调用、18 次运行，其中 10 次运行没有其他入口。由链接去重结果映射回记录，268/287 个已链接返回和 169/230 次运行至少有相应的可用入口。没有逐次重新运行智能体，也没有把参考路径当作自主选路。
- HTML 证据页和曲线回放是两个可用组件。现有实验未验证智能体在同一会话中自主生成整份养殖履历、用户节省时间、现场状态预测或设备控制。论文中的数字孪生指面向养殖孪生的历史状态核查界面。

## 复现

下面从完整仓库根目录执行，推荐 Python 3.10 及以上、Node.js 20 及以上和本地 Chrome。离线回放只需要 Python 标准库和浏览器。可用 `--browser` 指定 Chromium，或设置环境变量 `CHROME`。

```powershell
$work = "ccfa-workfiles/ideas/icme-2027"
python -B -X utf8 "$work/system_audit.py" --check-figure
python -B -X utf8 "$work/inventory.py"
python -B -X utf8 "$work/replay.py" --check
python -B -X utf8 "$work/evidence_bridge.py" --check
node --test "$work/append_reader.test.mjs"
```

完整仓库的智能体归档在 [live-api-evidence.zip](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/a96ca1e933fa8edb6234de7f54cecc4d4425d213/experiments/ontology-llm-pilot/output/live-api/live-api-evidence.zip)。稀疏工作区可给 `system_audit.py` 和 `evidence_bridge.py` 加 `--evidence` 指向该归档。使用 LF 行尾检出，回放 JSON 记录了页面的字节摘要。

以下三条需要本机既有 8792 服务提供固定发布，浏览器检查还需要 Python 的 `websocket-client` 和本地 Chrome。脚本不启动服务。第二条在原发布预期退出码为 1，保留失败记录，第三条仅在隔离测试标签页内替换客户端读取器。

```powershell
python -B -X utf8 "$work/evidence_bridge.py" --check --verify-live
python -B -X utf8 "$work/verify_links.py"
python -B -X utf8 "$work/verify_links.py" --compatible
```

## 编译及投稿边界

本稿使用 [ICME 2027 作者要求](https://2027.ieeeicme.org/authors/initial-author-instructions)指定的 [IEEE SPS 模板](https://www.overleaf.com/latex/templates/ieee-signal-processing-society-conference-and-workshop-template/xdqvgfmfghwj)，本机文件为 2026-11-02 v1.1。外部模板和商业字体原件未重新分发。将官方 ZIP 路径传给 [build.py](build.py)，或在模板项目中加入 main.tex、water.pdf、spatial.pdf、interface.png。原始图表数据、论文图与源代码均在本库。

```powershell
python -B -X utf8 "$work/paper/build.py" --template "IEEE_Signal_Processing_Society_Conference___Workshop_Template.zip" --engine tectonic
```

本机以 Tectonic 0.15.0 和 Times New Roman 编译。复用现成论文图即可构建。重画数据图需要 NumPy、Matplotlib，运行 `python -B -X utf8 "$work/paper/plots.py"`。重新生成英文页和截图使用 `python -B -X utf8 "$work/paper/localize.py" --capture`。仅校验翻译时改用 `--check`。

PDF 已核查 6 页 US Letter、10 磅正文、144 词摘要、匿名作者栏、嵌入字体、10 条文献引用、无超栏。编译器给出字体初始化、行号宏包编码和局部排版疏松提示，成品已逐页渲染并核查正文所用字体与字符。未进行会议在线系统或 PDF eXpress 认证。

按 [IEEE 关于 AI 生成内容的说明](https://conferences.ieeeauthorcenter.ieee.org/author-ethics/guidelines-and-policies/submission-policies/)，初稿保留不暴露身份的使用披露。投稿前作者需核对各项主张、来源和 AI 披露并确认数据使用与署名。公开仓库、含地名的证据页以及发布标识可能暴露作者身份，不能直接作为双盲材料提交。[常规论文截止](https://2027.ieeeicme.org/about/important-dates)为 2026 年 12 月 30 日 AoE。
