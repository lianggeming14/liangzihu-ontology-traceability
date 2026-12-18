# 从销售单回到鱼塘 · ICME 2027 英文六稿 · 投稿候选定稿

**From Sale to Pond: Auditing Visual Evidence for Aquaculture Digital Twins**

[六页匿名主稿 PDF](from-sale-to-pond.pdf) · [评审与修订记录](ccfa-review-reports/from-sale-to-pond-icme-2027-review.md) · [LaTeX 源码](main.tex) · [五稿存档](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/5181d7ba20e39e9917a1c4d35d0ac939a7d46839/ccfa-workfiles/ideas/icme-2027/paper/from-sale-to-pond.pdf) · [四稿存档](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/dd36ead11ba55760883cf3209f959c8038396d6a/ccfa-workfiles/ideas/icme-2027/paper/from-sale-to-pond.pdf) · [三稿存档](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/695bf67e5dea01ce05e7b99277ad96872f663790/ccfa-workfiles/ideas/icme-2027/paper/from-sale-to-pond.pdf) · [二稿存档](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/9259decb26e5a8512791b97b89883bb8d81d22bc/ccfa-workfiles/ideas/icme-2027/paper/from-sale-to-pond.pdf) · [初稿](main.pdf)

2026 年 12 月 18 日。三位独立模拟评审读的是五稿。六稿在同一台账补充入塘日对照，完成本地核查和打包，未登录会议系统或投稿。

## 投稿文件

| 文件 | 用途 | 本地核查 |
| --- | --- | --- |
| [from-sale-to-pond.pdf](from-sale-to-pond.pdf) | 常规论文主文件 | 6 页，含图表及 12 条参考文献，匿名作者栏 |
| [supplement.zip](supplement.zip) | 补充材料栏单独上传 | 2,194,845 字节。只含下列英文说明和演示，正文第 5.4 节已引用两者 |
| [cmt.txt](cmt.txt) | 复制第一段标题与第二段摘要至 CMT，留在提交包外 | 142 词摘要与 PDF、LaTeX 逐字核对 |

预览补充包中的[一页说明](note.pdf)和[83 秒演示](walkthrough.mp4)。视频为 1920 × 1080，25 帧/秒，H.264，无声，带英文讲解文字。前 64 秒是英文演示页的浏览器画面，光标、标注和高亮用于导读，动作由脚本触发，停留时长供阅读。最后 19 秒按已记录的回放及跨版本检查结果制表，未重演现场作业或把读者端测试时间当作响应性能。

- 00:00–00:28 同塘两群鱼入塘日期不同。先仅沿用水质图，再将原来的日期一起带过来。
- 00:28–00:46 P02 和 P03 在 08:00 的数值相同。改变出处后图线未变，界面给出告警。
- 00:46–01:04 同一次起捕的两笔交易。只让旧履历栏滞留会带回上一张销售单号。
- 01:04–01:23 汇总 3,080 种切换与两个版本的六口塘复查。组件迟写和错引是受控测试。关系页不可用是现有发布中观察到的故障。

主稿与补充包均未附仓库、原始运行档案、访问地址、人员或单位信息。研究资料按项目约定公开同步，公开发布的同名版本仍可能被搜索关联。本文档、评审记录和源码只供项目维护使用。


## 六稿的两项对照

### 入塘日的小时标记

[打开入塘日交互页](../entry_view.html)（下载后本地打开）。选择 P02 的 6 月 15 日，把 C03 的小时条复制给 C13。折线仍是当天整塘的溶氧，图下却会多出入塘前的 11 个小时。反向复制会漏掉同样的 11 个小时。换成 C03 与 C04 即可看到允许复制的正对照。

这项小型诊断用的是同一份模拟台账。按塘和当地入塘日分组，选出当天任一时刻有在塘登记的所有鱼群。整条水质曲线保留 24 个整点，鱼群小时条只标记 `entered_at ≤ observed_at < left_at` 的时间。此视图回看入塘日，不假设当天有起捕。登记决定记录适用性，不能据此推断实际到塘时间。

| 来源和目标 | 交换数 | 整塘曲线可保留 | 小时条可保留 | 复制后多标 / 漏标的整点数 |
| --- | ---: | ---: | ---: | ---: |
| 1 月 10 日，同日入塘 | 12 | 12 | 12 | 0 / 0 |
| 6 月 15 日，原有鱼群之间 | 4 | 4 | 4 | 0 / 0 |
| 6 月 15 日，原有鱼群给新鱼群 | 4 | 4 | 0 | 44 / 0 |
| 6 月 15 日，新鱼群给原有鱼群 | 4 | 4 | 0 | 0 / 44 |

[记录核算](../entry_days.json)有 8 个塘日、192 个整点观测、18 组鱼群与日期组合。P02 的 C13、P03 的 C14 都来自一次分塘。改用 11:15 的分配时间后，两个新鱼群的首个适用整点从 11 时变成 12 时，多标和漏标各为 48 个点，交换判定不变。该敏感性核算在记录层完成。

[Chrome 对照](../entry_checks.json)保留选中鱼群的水质曲线，复制上一群的小时条，在 DOM 中核对每格颜色、告警及重置结果。逐小时检查与重绘目标小时条后直接比较在 24 次切换上判定一致。只核对塘号和日期会接受全部 24 次，漏掉 8 次。这里展示如何从同一组中找到允许与禁止交换的例子。规则和视图均由研究者指定，结果不能证明检测能力优于等价的完整重绘。

### 起捕日的日期与水质

下表从已有 56 个份额重新分组，在固定 08:00 下按水质面板和日期的适用性计数。单独复制日期没有另跑浏览器试验。四个数字的合计仍为 3,080。

| 两次选择之间 | 日期可保留 | 日期须更新 |
| --- | ---: | ---: |
| 水质面板可保留 | 152 | 64 |
| 水质面板须更新 | 976 | 1,888 |

按图例中的塘号和日期、页脚日期及起捕时刻、履历栏的销售和起捕标识检查，可以复现表 3 的整块写入判定。按表 2 的局部替换定义，同一规则会漏过 104 个只改图形的视图和 48 个只换引用的视图。这是对已记录替换的推算，与表 3 的 W+H 规则不同。

## 图 2　同一口塘的访问路径与鱼群小时条

![左侧从起捕分配回溯，右侧从智能体工具日志回溯，打开同一塘口资源。单独显示未配准的地图候选。](figure2.png)

1. 下载[中文回放](../figure.html)或[英文演示](demo.html)，用浏览器打开。在 SALE000001 选 C14，展开图线下方的塘口核查区。可按交易导入前后两个版本，分别检查来源和关系。四个链接以销售的原始分配为准，故障演示不会改变核查目标。
2. 打开[智能体证据页](../evidence.html)，检查 K07、种子 101 的实际调用。另一笔销售 S024 经 C005 找到 P03。它和第 1 步交易导入后的来源链接完全一致。两条路径只共享塘口，不能合并销售、鱼群或水质履历。图右另画 P03 的 6 月 15 日水质和 C06、C14 的在塘小时，深色为适用。C06 是同一模拟台账内的原有鱼群，与归档中 C005 的身份无关。
3. 查看[跨版本结果](../pond_views.json)。两种语言各 56 个份额、224 个链接，去重为 24 个目标。智能体归档与销售回放只重合 3 个目标，分别为 P03 来源、P05 来源与 P05 关系。两个 HTML 的内容可离线阅读，跳转须有本机 8792 服务和两个固定版本，页面不会自动发出这些请求。

## 图 3　哪些字段可以一起更新

![同一次起捕在两张发票中的分配明细、六种显示状态与浏览器告警](figure3.png)

### 三个鱼群，两个容易混淆的问题

打开[中文回放](../figure.html)或[英文回放](demo.html)时，请先下载 HTML，用浏览器本地打开。切到销售单 SALE000001 和 C13，把光标移至 08:00。也可查看[英文界面截图](interface.png)和[独立智能体证据页](../evidence.html)。

- C13 与 C03 同在 P02。点击 **Swap harvest ID**，HAR000013 会变成 HAR000003。两者合法共享整条曲线及第 14,937 行，起捕事件不同。按 **Reset** 复原。
- C13 与 C14 同为 92.410 kg，P02 与 P03 在 08:00 都测得 6.01 mg/L。点击 **Swap citation**，水质引用从第 14,937 行变成第 23,697 行。曲线不变。点击 **Swap line** 可以观察只替换图线的效果。

图 2 的[流程图](overview.png)由 GPT Image 生成，右侧是[原 CAD 对照图](spatial.pdf)中的双候选面片，与 P03 未建立身份映射。图 3 用 LaTeX 排版分配行和核验结果，右侧取自[英文浏览器实测画面](interface.png)，显示同值错引后的实际告警。图 3 已移除原生成式示意图。

### 读图与复算

- SALE000001 和 SALE000002 分别得到 C13 的 92.410 kg 和 61.607 kg，来自同一笔 HAR000013。切换订单后，水质与起捕号仍可复用，旧订单号会误导追溯。
- C03 在 1 月 10 日进入 P02，C13 在 6 月 15 日进入 P02。二者共享 9 月 15 日起捕前的整条水质曲线。图下的在塘日期必须跟着鱼群变化。可在英文演示中切换 C03 和 C13，查看底部 Occupancy 字段。下表的延迟写入由测试程序安排，手动正常切换不会故意制造此故障。

[切换测试](../transitions.py)在 08:00 穷举 56 个份额间的 3,080 个有向切换，对照正常重绘和三种受控的延迟写入。每次先选择原份额，排入一个浏览器微任务，切换到目标份额后再写回原组件，随后调用检查器。先将 56 张正常画面的关键字段和 SVG 坐标与 SQL 重建逐项核对，再校验每个组件的实际来源。两种语言用同一组切换，未把它们合并增加样本量。

| 较晚写入的内容 | 可保留 | 应拒绝 | 水质加起捕号漏检 | 三稿检查漏检 | 补查日期后漏检 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 无，正常切换 | 3,080 | 0 | 0 | 0 | 0 |
| 水质图与引用 | 216 | 2,864 | 0 | 0 | 0 |
| 水质图、引用及日期 | 152 | 2,928 | 64 | 64 | 0 |
| 履历栏 | 0 | 3,080 | 56 | 0 | 0 |

[结果文件](../transitions.json)同时记录冻结版和修正版。程序移除日期比对与告警，并将履历提示还原到原文，按三稿公开页面的 SHA-256 校验重建结果，随后运行两版。每种规则的误报数均为 0。64 次遗漏涉及 4 对不同在塘登记，56 次旧销售单号涉及 28 次起捕。各行复用了同一批切换。修正后重放属于回归测试，不估计现场发生率。独立的 SVG 平移反例中，08:00 标记横移一格后，屏幕坐标已经改变而本地坐标未动，两版仍判通过。

六稿沿用五稿的区分方式，分别定义了曲线和带光标的面板。同一发布和显示设置下，曲线取决于有序观测序列。面板还要匹配光标小时。例中 C03 的 06:00 为 5.34 mg/L，C13 的 08:00 为 6.01 mg/L。9 月 15 日的起捕时间限定了已售部分的水质窗口，11 月 20 日的离塘日期属于余下鱼群，按事后记录重建。午夜下界来自当日图表的展示选择。

补充说明将每个起捕日的六口塘按 1 月和 6 月入塘的鱼群拆开。P02 的 C03、C04 分别与 C13 配对，P03 的 C05、C06 分别与 C14 配对。每个鱼群的在塘登记在两次起捕时保持不变，每次起捕供应两张销售单。单日 108 种切换可沿用整组水质，76 种还可沿用日期，两日合计 216 和 152。新增的说明使读者可复算这些计数，未增加样本。

## 论文与实验对应关系

1. **第 1–3 页**从反例过渡到公式 3、公式 4 和图 3。模拟台账中 172 对同单份额有 8 对共享全部 14 个水质原行。164 对异塘份额中有 42 对在某个时刻读数相同，其中 24 对还恰好等重。销售和新增的 50 笔模拟交易来自不同批次，CAD 候选塘也未与模拟塘按名称合并。
2. **表 2 和第 5.3 节**保留[原 400 个视图](../replay.json)及 5,600 个光标位置。56 个原始视图与 16 次合法同塘共享通过。328 个构造错误包括整组异塘替换 104 个、图线替换 104 个、同值错引 48 个、跨日替换 56 个、错起捕号 16 个。时间序列只覆盖一处规则模拟场、两个起捕日和 12 条塘日曲线。另做[事后诊断](../spotcheck.json)，六点标记纵坐标、逐时观测编号及起捕编号在原 400 例中足以复现整套判决。单独更改八点折线顶点、标记、来源行号、在塘号或给读数加负号，每种 12 例。简化检查漏掉全部 60 例，修正读数解析后的完整检查全部检出。事后选择的这些错误不用于估计现场发生率。
3. **第 5 页表 3 和第 5.4 节**列出 3,080 种切换。它们与表 2 的 400 个视图分开报告，详见上表。
4. **第 5 页表 4 和第 5–6 页第 5.5 节**区分 18 个智能体归档入口与 24 个跨版本塘口入口。前者原版 17/18，失败项为 P05 的关系页。后者在交易导入后，六口塘的来源页全部通过，关系页全部失败。原分片保留 132,133 条入向关系，另附加 210 条。隔离浏览器按实际分片长度分页后，六口塘全部加载。每口塘从含最后一个原始条目的页面查至末页，24 页、247 个来源标识按位置均相符。恢复原版后六个关系页再次失败。六塘共 38 个入向关系块，每塘压缩后 0.75–0.93 MB，解压后 13.69–16.83 MB（十进制，只计响应体）。隔离读取器未部署，未测内存和延迟。
5. **第 6 页第 5.6 节**对应[入塘日统计脚本](../entry_days.py)及[交互回放检查](../entry_view.py)。8 个不适用的小时条均涉及同一分塘事件。

## 证据口径

- [三元组核查](../triple_check.py)读取 362 份原始明细分片及两版各 1,878 页原批次关系。按完整源、谓词、目标 IRI 比较出向实例边，三组两两双向差均为 0。[结果](../triple_check.json)另列新增批次的 833 条边，其中 210 条指向原六口塘，20 条指向两个原有供应商。这里只检查已发布的实例关系，排除 43 条未解析关系，不涵盖全量 RDF 或现场真值。
- [主体系统核查](../system_audit.py)重计 66 表明细的 810,891 条已解析唯一关系，与下一版聚合图中的 313 组计数逐组一致。另有 43 条未解析关系。地图 81 个显示面片保留 88 条对象关联。该核查没有重跑 PostgreSQL、Jena、SHACL 或现场验收。
- [回放程序](../replay.py)从原始分片新建内存 SQLite，重建履历和每小时水质原行。浏览器正常渲染后，程序替换指定元素并逐时比较记录、几何、履历及联合判断与 SQL 重建的结果，另查 DOM 告警状态。行存在与嵌入数据的总量核算为独立的弱对照。两套实现共享源数据及规则。所有跨日替换都在登记期内，其中 28 个发生在已售鱼起捕之后，另 28 个早于目标日期。完整回放使用中文版，中英文演示均抽查了按钮。没有检查可见重量标签、遮挡或最终像素是否正确。
- [证据桥](../evidence_bridge.py)读取已发布的独立工具记录，未重新调用模型。23 个可执行任务各 10 次，严格通过 80/230，另 7 题未接通。600 次工具调用中 287 次有可链接对象，来自 179 次运行。12 个对象对应 18 个不同入口。原版失效的 P05 关系入口涉及 19 次调用、18 次运行，其中 10 次运行没有其他入口。由链接去重结果映射回记录，268/287 个已链接返回和 169/230 次运行至少有相应的可用入口。按任务与随机种子去重后，10 次运行只链接一次故障页，7 次各链接一次故障页且有其他入口，1 次链接两次故障页且有其他入口，161 次仅有其他入口，51 次没有链接。另一个入口可用并不保证可替代已失效的证据。此处读取原始归档，未重跑智能体。
- [跨版本测试](../pond_views.py)由六口模拟塘的对象 IRI 和固定版本确定目标。来源页与关系页按实际 DOM 判定，失败不等于对象无关系。独立证据页的 P05 警告是对该固定发布的已知失败说明。没有新运行农业模型，也没有验证智能体在一次会话中自主生成曲线、现场预测、设备控制或用户效率。

## 复现

下面从完整仓库根目录执行，推荐 Python 3.10 及以上、Node.js 20 及以上和本地 Chrome。离线回放只需要 Python 标准库和浏览器。可用 `--browser` 指定 Chromium，或设置环境变量 `CHROME`。

```powershell
$work = "ccfa-workfiles/ideas/icme-2027"
python -B -X utf8 "$work/system_audit.py" --check-figure
python -B -X utf8 "$work/inventory.py"
python -B -X utf8 "$work/entry_days.py" --check
python -B -X utf8 "$work/entry_view.py" --check
python -B -X utf8 "$work/replay.py" --check
python -B -X utf8 "$work/spotcheck.py" --check
python -B -X utf8 "$work/transitions.py" --check
python -B -X utf8 "$work/pond_views.py" --check
python -B -X utf8 "$work/paper/localize.py" --check
python -B -X utf8 "$work/evidence_bridge.py" --check
node --test "$work/append_reader.test.mjs"
```

只复核入塘日浏览器对照时，保留已有的 `entry_days.json` 即可。`entry_days.py --check` 另从冻结分片重建数据。需要重新生成时按上面两条命令的顺序去掉 `--check`，再重画插图。

完整仓库的智能体归档在 [live-api-evidence.zip](https://github.com/lianggeming14/liangzihu-ontology-traceability/blob/a96ca1e933fa8edb6234de7f54cecc4d4425d213/experiments/ontology-llm-pilot/output/live-api/live-api-evidence.zip)。稀疏工作区可给 `system_audit.py`、`evidence_bridge.py` 和 `pond_views.py` 加 `--evidence` 指向该归档。没有归档时，后者只比较静态智能体链接，跳过原轨迹验证。使用 LF 行尾检出，回放 JSON 记录了页面的字节摘要。

核查完整三元组需要本地的两版发布目录，默认位置为 `ontology-platform/.runtime/local-server/releases`，这类运行资产不随论文上传。可以用 `--releases` 指定包含两版发布的目录。只有汇总图的环境无法完成逐条比对。

```powershell
python -B -X utf8 "$work/triple_check.py" --check
```

以下四条需要本机既有 8792 服务及固定发布，在线浏览器检查使用 Python 的 `websocket-client` 和 Windows 版 Chrome。脚本不启动服务。第二条原版预期退出码为 1。第三条使用临时兼容读取器。第四条依次检查导入前、导入后、隔离读取器、恢复原版，`--check` 通过表示复现已记录的结果，包括六个失败。

```powershell
python -B -X utf8 "$work/evidence_bridge.py" --check --verify-live
python -B -X utf8 "$work/verify_links.py"
python -B -X utf8 "$work/verify_links.py" --compatible
python -B -X utf8 "$work/pond_views.py" --live --check
```

## 编译及投稿边界

本稿使用 [ICME 2027 作者要求](https://2027.ieeeicme.org/authors/initial-author-instructions)指定的 [IEEE SPS 模板](https://www.overleaf.com/latex/templates/ieee-signal-processing-society-conference-and-workshop-template/xdqvgfmfghwj)，本机模板为 2026-11-02 v1.1。外部模板与商业字体原件未重新分发。把官方 ZIP 路径传给 [build.py](build.py)，或在模板中加入 main.tex、water.pdf、entry.pdf、overview.png 和 interface.png。

```powershell
python -B -X utf8 "$work/paper/build.py" --template "IEEE_Signal_Processing_Society_Conference___Workshop_Template.zip" --engine tectonic --note --preview
```

本机以 Tectonic 0.15.0 和 Times New Roman 编译。加 `--preview` 用 PyMuPDF 导出含图注的图 2 和图 3。重画数据图需要 NumPy、Matplotlib，运行 `python -B -X utf8 "$work/paper/plots.py"`。如需更新英文页和紧凑版截图，运行 `python -B -X utf8 "$work/paper/localize.py" --capture`。紧凑版隐藏可选的本机跳转区。

从本地录制或再次核对补充材料时，使用 Python 3.10 以上、PyMuPDF、websocket-client、本机 Chrome 及支持 libx264 的 FFmpeg。找不到 FFmpeg 时可使用 imageio-ffmpeg。运行[录制脚本](record_demo.py)不需要启动本体服务。仅检查已生成的文件时，直接执行最后一条。脚本校验 ZIP 白名单、摘要、PDF、视频解码、日期分组、两张补充表和入塘日对照。重编译后的时间戳或不同编码环境可能改变文件字节，更新后应相应重新打包。

```powershell
python -B -X utf8 "$work/paper/record_demo.py"
python -B -X utf8 "$work/paper/submission.py"
python -B -X utf8 "$work/paper/submission.py" --check
```

六稿已核查 6 页 US Letter、10 磅正文、142 词摘要、匿名作者栏、嵌入字体、12 条文献引用及图表版面。编译器仍提示字体初始化、行号宏包编码和局部排版疏松，未发现成品缺字、未解析引用或超栏。未进行会议在线系统或 PDF eXpress 认证。

按 [IEEE 关于 AI 生成内容的说明](https://conferences.ieeeauthorcenter.ieee.org/author-ethics/guidelines-and-policies/submission-policies/)，六稿披露了 AI 参与文献检索、主稿和补充说明写作、代码、视频脚本及图 2 流程图的生成。正式投稿前作者需核对主张、来源、数据使用与署名。公开仓库、含地名的证据页和发布标识可能暴露作者身份，不能直接作为双盲材料提交。

[常规论文截止日期](https://2027.ieeeicme.org/about/important-dates)为 2026 年 12 月 30 日。按[征稿范围](https://2027.ieeeicme.org/authors/call-for-papers)，优先考虑 Emerging multimedia applications and technologies，正式主题选项需以投稿界面为准。

按[常规论文初稿说明](https://2027.ieeeicme.org/authors/initial-author-instructions)，匿名补充文件须合在一个不超过 20 MB 的 ZIP 中。正式提交还涉及作者顺序、机构与邮箱、利益冲突、审稿人要求（如适用）、原创性及无一稿多投声明、获录用后到场报告和注册安排。此处未代填或作出任何承诺。会议入口为 [ICME 2027 CMT](https://cmt3.research.microsoft.com/IEEEICME2027)。
