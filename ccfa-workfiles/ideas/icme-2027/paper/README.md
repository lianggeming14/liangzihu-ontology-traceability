# 从销售单回到鱼塘 · ICME 2027 英文三稿

**From Sale to Pond: Auditing Visual Evidence for Aquaculture Digital Twins**

[六页三稿 PDF](from-sale-to-pond.pdf) · [评审与修订记录](ccfa-review-reports/from-sale-to-pond-icme-2027-review.md) · [LaTeX 源码](main.tex) · [二稿存档](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/9259decb26e5a8512791b97b89883bb8d81d22bc/ccfa-workfiles/ideas/icme-2027/paper/from-sale-to-pond.pdf) · [初稿](main.pdf)

2026 年 12 月 18 日。三稿已完成本机编译、离线回放和固定版本的浏览器实测，尚未投稿。当前编译产物为 from-sale-to-pond.pdf。

## 图 2　两笔交易如何指向同一口塘

![左侧从起捕分配回溯，右侧从智能体工具日志回溯，打开同一塘口资源。单独显示未配准的地图候选。](figure2.png)

1. 下载[中文回放](../figure.html)或[英文演示](demo.html)，用浏览器打开。在 SALE000001 选 C14，展开图线下方的塘口核查区。可按交易导入前后两个版本，分别检查来源和关系。四个链接以销售的原始分配为准，故障演示不会改变核查目标。
2. 打开[智能体证据页](../evidence.html)，检查 K07、种子 101 的实际调用。另一笔销售 S024 经 C005 找到 P03。它和第 1 步交易导入后的来源链接完全一致。两条路径只共享塘口，不能合并销售、鱼群或水质履历。
3. 查看[跨版本结果](../pond_views.json)。两种语言各 56 个份额、224 个链接，去重为 24 个目标。智能体归档与销售回放只重合 3 个目标，分别为 P03 来源、P05 来源与 P05 关系。两个 HTML 的内容可离线阅读，跳转须有本机 8792 服务和两个固定版本，页面不会自动发出这些请求。

![图 3 的五行示例分别列出履历、观测出处和几何检查](figure3.png)

## 三个鱼群，两个容易混淆的问题

打开[中文回放](../figure.html)或[英文回放](demo.html)时，请先下载 HTML，用浏览器本地打开。切到销售单 SALE000001 和 C13，把光标移至 08:00。也可查看[英文界面截图](interface.png)和[独立智能体证据页](../evidence.html)。

- C13 与 C03 同在 P02。点击 **Swap harvest ID**，HAR000013 会变成 HAR000003。两者合法共享整条曲线及第 14,937 行，起捕事件不同。按 **Reset** 复原。
- C13 与 C14 同为 92.410 kg，P02 与 P03 在 08:00 都测得 6.01 mg/L。点击 **Swap citation**，水质引用从第 14,937 行变成第 23,697 行。曲线不变。点击 **Swap line** 可以观察只替换图线的效果。

图 2 的[流程图](overview.png)和图 3 的[流程图](audit.png)由 GPT Image 生成，内容根据现有实现核查。图 2 右侧取自[原 CAD 对照图](spatial.pdf)中的双候选空间面片，没有建立它与 P03 的身份映射。图 3 下方五行在 LaTeX 中排版，读数都为 6.01 mg/L，后三行分别只有一项失败。

## 审稿时先看这三处

1. **第 1、3、4 页**从反例过渡到公式 3 和图 3。模拟台账中 172 对同单份额有 8 对共享全部 14 个水质原行。164 对异塘份额中有 42 对在某个时刻读数相同，其中 24 对还恰好等重。销售和新增的 50 笔模拟交易来自不同批次，CAD 候选塘也未与模拟塘按名称合并。
2. **第 5 页表 2 及第 5.4 节**保留[原 400 个视图](../replay.json)及 5,600 个光标位置。56 个原始视图与 16 次合法同塘共享通过。328 个构造错误包括整组异塘替换 104 个、图线替换 104 个、同值错引 48 个、跨日替换 56 个、错起捕号 16 个。时间序列只覆盖一处规则模拟场、两个起捕日和 12 条塘日曲线。另做[事后诊断](../spotcheck.json)，六点标记纵坐标、逐时观测编号及起捕编号在原 400 例中足以复现整套判决。单独更改八点折线顶点、标记、来源行号、在塘号或给读数加负号，每种 12 例。简化检查漏掉全部 60 例，修正读数解析后的完整检查全部检出。事后选择的这些错误不用于估计现场发生率。
3. **第 5 页表 3 和第 5–6 页**区分 18 个智能体归档入口与 24 个跨版本塘口入口。前者原版 17/18，失败项为 P05 的关系页。后者在交易导入后，六口塘的来源页全部通过，关系页全部失败。原分片保留 132,133 条入向关系，另附加 210 条。隔离浏览器按实际分片长度分页后，六口塘全部加载。每口塘从含最后一个原始条目的页面查至末页，24 页、247 个来源标识按位置均相符。恢复原版后六个关系页再次失败。未修改发布数据、服务或生产客户端，未测额外内存和延迟。

## 证据口径

- [主体系统核查](../system_audit.py)重计 66 表明细的 810,891 条已解析唯一关系，与下一版聚合图中的 313 组计数逐组一致。另有 43 条未解析关系。地图 81 个显示面片保留 88 条对象关联。该核查没有重跑 PostgreSQL、Jena、SHACL 或现场验收。
- [回放程序](../replay.py)从原始分片新建内存 SQLite，重建履历和每小时水质原行。浏览器正常渲染后，程序替换指定元素并逐时比较记录、几何、履历及联合判断与 SQL 重建的结果，另查 DOM 告警状态。行存在与嵌入数据的总量核算为独立的弱对照。两套实现共享源数据及规则。所有跨日替换都在登记期内，其中 28 个发生在已售鱼起捕之后，另 28 个早于目标日期。完整回放使用中文版，中英文演示均抽查了按钮。未验证 CSS 变换、可见重量标签、遮挡或像素识别。
- [证据桥](../evidence_bridge.py)读取已发布的独立工具记录，未重新调用模型。23 个可执行任务各 10 次，严格通过 80/230，另 7 题未接通。600 次工具调用中 287 次有可链接对象，来自 179 次运行。12 个对象对应 18 个不同入口。原版失效的 P05 关系入口涉及 19 次调用、18 次运行，其中 10 次运行没有其他入口。由链接去重结果映射回记录，268/287 个已链接返回和 169/230 次运行至少有相应的可用入口。没有逐次重新运行智能体，也没有把参考路径当作自主选路。
- [跨版本测试](../pond_views.py)由六口模拟塘的对象 IRI 和固定版本确定目标。来源页与关系页按实际 DOM 判定，失败不等于对象无关系。独立证据页的 P05 警告是对该固定发布的已知失败说明。没有新运行农业模型，也没有验证智能体在一次会话中自主生成曲线、现场预测、设备控制或用户效率。

## 复现

下面从完整仓库根目录执行，推荐 Python 3.10 及以上、Node.js 20 及以上和本地 Chrome。离线回放只需要 Python 标准库和浏览器。可用 `--browser` 指定 Chromium，或设置环境变量 `CHROME`。

```powershell
$work = "ccfa-workfiles/ideas/icme-2027"
python -B -X utf8 "$work/system_audit.py" --check-figure
python -B -X utf8 "$work/inventory.py"
python -B -X utf8 "$work/replay.py" --check
python -B -X utf8 "$work/spotcheck.py" --check
python -B -X utf8 "$work/pond_views.py" --check
python -B -X utf8 "$work/paper/localize.py" --check
python -B -X utf8 "$work/evidence_bridge.py" --check
node --test "$work/append_reader.test.mjs"
```

完整仓库的智能体归档在 [live-api-evidence.zip](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/a96ca1e933fa8edb6234de7f54cecc4d4425d213/experiments/ontology-llm-pilot/output/live-api/live-api-evidence.zip)。稀疏工作区可给 `system_audit.py`、`evidence_bridge.py` 和 `pond_views.py` 加 `--evidence` 指向该归档。没有归档时，后者只比较静态智能体链接，跳过原轨迹验证。使用 LF 行尾检出，回放 JSON 记录了页面的字节摘要。

以下四条需要本机既有 8792 服务及固定发布，在线浏览器检查使用 Python 的 `websocket-client` 和 Windows 版 Chrome。脚本不启动服务。第二条原版预期退出码为 1。第三条使用临时兼容读取器。第四条依次检查导入前、导入后、隔离读取器、恢复原版，`--check` 通过表示复现已记录的结果，包括六个失败。

```powershell
python -B -X utf8 "$work/evidence_bridge.py" --check --verify-live
python -B -X utf8 "$work/verify_links.py"
python -B -X utf8 "$work/verify_links.py" --compatible
python -B -X utf8 "$work/pond_views.py" --live --check
```

## 编译及投稿边界

本稿使用 [ICME 2027 作者要求](https://2027.ieeeicme.org/authors/initial-author-instructions)指定的 [IEEE SPS 模板](https://www.overleaf.com/latex/templates/ieee-signal-processing-society-conference-and-workshop-template/xdqvgfmfghwj)，本机模板为 2026-11-02 v1.1。外部模板与商业字体原件未重新分发。把官方 ZIP 路径传给 [build.py](build.py)，或在模板中加入 main.tex、water.pdf、spatial.pdf、overview.png 和 audit.png。

```powershell
python -B -X utf8 "$work/paper/build.py" --template "IEEE_Signal_Processing_Society_Conference___Workshop_Template.zip" --engine tectonic
```

本机以 Tectonic 0.15.0 和 Times New Roman 编译。加 `--preview` 用 PyMuPDF 导出含图注的图 2 和图 3。重画数据图需要 NumPy、Matplotlib，运行 `python -B -X utf8 "$work/paper/plots.py"`。如需更新英文页和紧凑版截图，运行 `python -B -X utf8 "$work/paper/localize.py" --capture`。紧凑版隐藏可选的本机跳转区。

三稿已核查 6 页 US Letter、10 磅正文、141 词摘要、匿名作者栏、嵌入字体、10 条文献引用及图表版面。编译器仍提示字体初始化、行号宏包编码和局部排版疏松，未发现成品缺字、未解析引用或超栏。未进行会议在线系统或 PDF eXpress 认证。

按 [IEEE 关于 AI 生成内容的说明](https://conferences.ieeeauthorcenter.ieee.org/author-ethics/guidelines-and-policies/submission-policies/)，三稿披露了 AI 参与写作、代码和图 2、图 3 的图解生成。正式投稿前作者需核对主张、来源、数据使用与署名。公开仓库、含地名的证据页和发布标识可能暴露作者身份，不能直接作为双盲材料提交。
