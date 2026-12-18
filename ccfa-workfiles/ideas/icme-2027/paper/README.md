# 从销售单回到鱼塘 · ICME 2027 英文二稿

**From Sale to Pond: Auditing Visual Evidence for Aquaculture Digital Twins**

[六页英文二稿](from-sale-to-pond.pdf) · [模拟审稿与修订记录](ccfa-review-reports/from-sale-to-pond-icme-2027-review.md) · [LaTeX 源码](main.tex) · [逐类回放计数](../replay.json) · [第一轮 PDF](main.pdf)

2026 年 12 月 18 日。二稿已完成本地编译和回放复核，尚未投稿。旧版 main.pdf 保留以便对照，当前编译产物为 from-sale-to-pond.pdf。

![图 3 展示销售追溯、观测筛选、浏览器核验和三批鱼的来源对照](figure3.png)

## 三个鱼群，两个容易混淆的问题

打开[中文回放](../figure.html)或[英文回放](demo.html)时，请先下载 HTML，用浏览器本地打开。切到销售单 SALE000001 和 C13，把光标移至 08:00。也可查看[英文界面截图](interface.png)和[独立智能体证据页](../evidence.html)。

- C13 与 C03 同在 P02。点击 **Swap harvest ID**，HAR000013 会变成 HAR000003。两者合法共享整条曲线及第 14,937 行，起捕事件不同。按 **Reset** 复原。
- C13 与 C14 同为 92.410 kg，P02 与 P03 在 08:00 都测得 6.01 mg/L。点击 **Swap citation**，水质引用从第 14,937 行变成第 23,697 行。曲线不变。点击 **Swap line** 可以观察只替换图线的效果。

图 3 使用[流程图原件](audit.png)和直接排入 LaTeX 的三条对照记录。图像由 GPT Image 生成，图中文字与连接依据销售、在塘和起捕关系核对。下方数字取自现有模拟台账。图 1 与图 2 仍为程序生成的矢量数据图。

## 审稿时先看这三处

1. **第 1、3、4 页**从反例过渡到公式 3 和图 3。模拟台账中 172 对同单份额有 8 对共享全部 14 个水质原行。164 对异塘份额中有 42 对在某个时刻读数相同，其中 24 对还恰好等重。销售和新增的 50 笔模拟交易来自不同批次，CAD 候选塘也未与模拟塘按名称合并。
2. **第 5 页表 2**报告 400 个视图、5,600 个光标位置。56 个原始视图与 16 次合法同塘共享均通过。原有 312 个水质错配包括整组异塘替换 104 个、图线替换 104 个、同值错引 48 个和跨日替换 56 个。另有 16 个同塘错起捕编号，单查图线和出处会全部漏掉。加入履历检查后，328 个构造错误全部检出，复原后指定位置与点列均符合预期。共享对照只涉及 4 对不同的起捕记录。同值错引只涉及 6 个不同的日期、无向塘对与时刻组合。范围限于单个规则模拟场、两个起捕日和 12 条塘日序列。
3. **第 5–6 页**报告原浏览器的实际失败。原发布 18 个不同入口中 17 个通过。P05 的 21,425 条入向关系由四块 4,800 条、一块 2,204 条和新增的 21 条构成。原客户端预期 5 片，且只接受带序号的分片文件名。来源页能开，关系页报错。隔离读取器按校验过的实际片长定位后，18 个入口均通过。第 1784–1786 页的 29 个来源标识依次吻合，切回原版再次复现失败。未更改服务或发布数据。兼容读取器在首次访问时加载六片，未测内存与延迟。

## 证据口径

- [主体系统核查](../system_audit.py)重计 66 表明细的 810,891 条已解析唯一关系，与下一版聚合图中的 313 组计数逐组一致。另有 43 条未解析关系。地图 81 个显示面片保留 88 条对象关联。该核查没有重跑 PostgreSQL、Jena、SHACL 或现场验收。
- [回放程序](../replay.py)从原始分片新建内存 SQLite，重建履历和每小时水质原行。浏览器正常渲染后，程序替换指定元素并逐时比较记录、几何、履历及联合判断与 SQL 重建的结果，另查 DOM 告警状态。行存在与嵌入数据的总量核算为独立的弱对照。两套实现共享源数据及规则。所有跨日替换都在登记期内，其中 28 个发生在已售鱼起捕之后，另 28 个早于目标日期。完整回放使用中文版，中英文演示均抽查了按钮。未验证 CSS 变换、可见重量标签、遮挡或像素识别。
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

本稿使用 [ICME 2027 作者要求](https://2027.ieeeicme.org/authors/initial-author-instructions)指定的 [IEEE SPS 模板](https://www.overleaf.com/latex/templates/ieee-signal-processing-society-conference-and-workshop-template/xdqvgfmfghwj)，本机文件为 2026-11-02 v1.1。未重新分发外部模板和商业字体原件。把官方 ZIP 路径传给 [build.py](build.py)，或在模板项目中加入 main.tex、water.pdf、spatial.pdf 和 audit.png。

```powershell
python -B -X utf8 "$work/paper/build.py" --template "IEEE_Signal_Processing_Society_Conference___Workshop_Template.zip" --engine tectonic
```

本机以 Tectonic 0.15.0 和 Times New Roman 编译。复用现成论文图即可构建。加 `--preview` 可用 PyMuPDF 从第 4 页导出含数字和图注的图 3。重画数据图需要 NumPy、Matplotlib，运行 `python -B -X utf8 "$work/paper/plots.py"`。重新生成英文页和截图使用 `python -B -X utf8 "$work/paper/localize.py" --capture`。仅校验翻译时改用 `--check`。

二稿已核查 6 页 US Letter、10 磅正文、138 词摘要、匿名作者栏、17 个嵌入字体、10 条文献引用及图表版面。编译器仍给出字体初始化、行号宏包编码和局部排版疏松提示，提取文本无替换字符或未解析引用，未见超栏。未进行会议在线系统或 PDF eXpress 认证。

按 [IEEE 关于 AI 生成内容的说明](https://conferences.ieeeauthorcenter.ieee.org/author-ethics/guidelines-and-policies/submission-policies/)，二稿保留匿名使用披露，含图 3 的流程图来源。投稿前作者需核对各项主张、来源和 AI 披露并确认数据使用与署名。公开仓库、含地名的证据页以及发布标识可能暴露作者身份，不能直接作为双盲材料提交。[常规论文截止](https://2027.ieeeicme.org/about/important-dates)为 2026 年 12 月 30 日 AoE。
