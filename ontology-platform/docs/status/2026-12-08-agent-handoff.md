# 梁子湖本体数据库交接与智能体接入

交接日期 2026-12-08。数据库、本体、平面 GIS 和版本化查询已有实库验收，可作为智能体的只读数据层。首轮大模型试验建议先做“问答 → 调工具 → 引用原始证据”，从塘口测量、批次追溯、设备候选和模拟经济数据入手。模型服务商与模型版本待选，本次交接尚未接入模型。

今天在本机探测 `127.0.0.1:8792` 时连接被拒绝。已验收数据版本为 `16c6ce16-e28c-5e9c-a766-874fca309c5f`，最近一次公开在线状态记录为 2026-11-24。开始在线联调前，先恢复已有服务并重新确认 `/ready`、发布版本和对象详情。服务暂不可用时可以先用仓库公开快照做离线工具测试。[11 月服务状态](../local-server/regression-delivery-state-20261124.json) · [启动与排查](../local-server/使用指南.md)

## 当前交付

| 模块 | 进展及依据 |
| --- | --- |
| 数据存储与发布 | `ontology-platform/local_server/` 是当前运行入口。PostgreSQL 保存来源、业务和发布数据，PostGIS 保存几何，Jena Fuseki 保存 RDF。SQL/RDF 回读与 SHACL 校验后发布，通过稳定 IRI 连接本体、地图和来源。导入任务、历史版本和 JSON/CSV/RDF 分页导出已实现。[使用指南](../local-server/使用指南.md) |
| 完整 CSV 批次 | 66 个业务 CSV、153,862 条记录、1,397 个字段、810,934 条关系账本记录。主体为规则模拟，天气为再分析，资产为复用目录。保留类型化字段、来源原文和关系质量状态。[批次与回读证据](../csv-batch/README.md) |
| 五份图纸 | 已整理 163 个空间表示和 3,202 条测量或指标记录。120 个田块/塘面有纸面面积和周长记录。原图辨识、逐项覆盖、现场配准和单塘水深仍有缺口。面积、周长、长度的纸面值、派生值和单位按各自口径使用。[图纸说明](../gis/drawings.md) · [既有进度核对](2026-11-18-project-progress.md) |
| CAD/GIS | 接收 11 个固定源文件、86 张来源表和 32,464 条来源记录。建成 258 个候选本体对象和 232 条关系。67 个田块、5 个塘口、35 个设施和 39 个摄像头符号属于该批次候选对象。地图保留原始边界和重叠冲突，显示面片不重复叠盖。设施锚点、摄像头符号及候选坐标待现场核实。[CAD 实库和浏览器验收](../local-server/gis-sphere-acceptance.md) |
| 本体与界面 | 2026-11-16 验收的公开发布含 6 个 RDF 图、24,124,600 条三元组、186 个类型、181,255 个实例，以及 890,235 条规范关系，其中 110 条历史关系未解析。地图目录 282 个对象，36 个待定位。已验收分类逐级点击、地图与实例互跳、关系球拖动缩放和关系分页。球体的 1,941 条是类间边。[发布回读](../local-server/gis-sphere-native.json) · [浏览器验收](../local-server/gis-sphere-browser.json) |
| 备份与外部访问 | 已验收同机恢复、换目录和重启。含最新 CAD 数据的全库备份校验、第二台机器、跨系统和 Docker 恢复待验收。默认 SSH 服务与 22 端口在 11 月检查时不可用。固定 HTTPS 域名和分层认证已有流程，真实域名与跨机器访问仍待验证。[部署与换机](../local-server/部署与换机.md) · [连接与权限复核](../local-server/connection-auth-audit-20261124.md) · [域名手册](../local-server/https-domain-setup.md) |
| 近期业务交付 | 11 月 28 日发布批次交接核查视频、图册和证据。12 月 4 日完成 L4「生产与经济」问题答复，包括成本分摊、模拟报价、利润口径及来源定位。L4 独立 schema、版本化迁移和统一行级 `sources[]` 仍待实施。[展示与复现](../../../交付文档/武昌鱼项目展示/README.md) · [L4 答复](../../../交付文档/L4生产与经济_待确认问题答复.md) |

GitHub 提供代码、公开快照和验收证据。新机需按指南恢复 SQL、RDF、导航和私有来源资产才能重现发布。`backend/` 与 React `frontend/` 是完整平台的开发模块，`implementation/` 是历史工程。首轮联调针对轻量 HTTP 路由。完整后端的 `contracts/openapi.json` 对应另一套运行入口。[工程指南](../../README.md) · [轻量 HTTP 路由](../../local_server/http.py)

## 测试基线

2026-11-24 Python 回归汇总为 **1,546 通过、0 失败、4 跳过**，含独立 PostgreSQL 补跑的 178 项及真实 FFmpeg 视频抽帧。4 项跳过需要 Windows 符号链接创建权限。另有 76 个完整后端集成测试文件缺少专用迁移角色、多库、OIDC 和 S3 环境，未执行。11 月 16 日的前端 46 项与 Chrome 交互属于单独的历史验收。[Python 回归证据](../local-server/python-regression-evidence-20261124.json) · [前端验收](../local-server/gis-sphere-acceptance.md)

本机隔离 PostgreSQL/Fuseki 使用一个 worker，实测 12 次导入/发布和 186 个读取/导出计时样本。下表单位为秒，取 p50。导入和发布每档取三次新内容重复，列表、详情和 JSON 导出各取 20 次。JSON 为该类型完整分页导出。

| 合成塘口数 | 导入处理 | 实例列表 | 对象详情 | 发布 | 完整 JSON 导出 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 1.852 | 0.211 | 0.560 | 0.443 | 0.495 |
| 1,000 | 3.681 | 0.218 | 0.543 | 0.940 | 4.170 |
| 5,000 | 13.006 | 0.251 | 0.536 | 3.307 | 36.407 |

5,000 塘口导出共 70 页、70,000 条公开三元组。JSON p95 为 37.221 秒，CSV、RDF 单次为 36.306、37.625 秒。66 表冻结专用 SQL 导入和全量回读另测三次均值 95.283 秒，口径独立。上述测试覆盖本地数据库及 HTTP 管线，大模型、外网、高并发和生产全库尚待专测。[四阶段报告](../local-server/python-regression-performance-20261124.md) · [66 表专项试验](../../../交付文档/B3申报补充/03_试验/试验汇总表.csv)

冻结版的通用 HTTP 整包试验中，原包和去除非业务成员后的 ZIP 各提交三次，六次均在 HTTP 202 后失败，零激活。原包含非 CSV 成员，净包的源时间戳不满足缺省映射的 XSD 时区要求。现有发布可用于只读联调，整包重新导入须使用已核验的专用流程。10 月旧完整后端的 Graph/SPARQL 并发场景仍保留超时记录，11 月单用户时延属于不同负载。[冻结版试验与失败明细](../../../交付文档/B3申报补充/03_试验/试验记录说明.md)

## 智能体首轮接入

将模型调用放在独立的 Python 联调客户端，由同机客户端访问本体服务。采用有参数约束的工具调用，客户端验证参数、固定发布版本、执行查询，再将与问题有关的公开字段交给模型。首轮建议只开放下表的只读工具。模型所用密钥由客户端从私有运行环境获取，发送给外部模型的字段由接入方预先审查。

| 建议工具 | 现有接口及行为 |
| --- | --- |
| `list_ontology_types` | `GET /api/v1/manifest` 读取概念 IRI 和类别，`GET /api/v1/children?parent=...` 逐级浏览。客户端可在同一版本缓存清单。 |
| `list_instances` | `GET /api/v1/instances?class=...&limit=10` 返回 IRI、标签和分页游标。现有接口按类型查，名称解析先在小范围内核对，重名时返回候选供选择。 |
| `get_object` | `GET /api/v1/resource?iri=...&limit=50` 返回 `outgoing`、`incoming` 和 `provenance`。保留数值类型、单位、原始 IRI 和数据性质。缺少字段时保留未知。 |
| `get_map_object` | 客户端从 `GET /api/v1/maps` 取对应 IRI 或对象 ID 的地图条目，筛选测量值、单位、坐标依据和 `source_refs`。工具侧完成筛选，模型只接收相关条目。 |
| `list_related_objects` | 已知两端类和谓词时，`GET /api/v1/network-relations?source=...&predicate=...&target=...` 返回关系实例分页。用实际两端 IRI 回查详情。 |

开始前通过 `GET /ready` 确认 `status=ready`、`rdf.available=true`，通过 `GET /api/v1/releases` 确认所选版本。由客户端给本轮每个业务请求追加同一 `release_id`，对 IRI 进行 URL 编码。沿 `next_cursor` 分页时沿用原查询的版本和范围。对象入向分页使用返回的 `next_incoming_cursor` 作为请求参数 `incoming_cursor`。版本变化、请求超时、分页截断及对象找不到，应保留为工具状态供回答引用。[查询实现](../../local_server/query.py)

以下 PowerShell 探测在已有服务启动后运行。示例固定已验收版本，用户可按发布历史选取其他已验收版本。运行结果只显示版本、少量实例和首个对象的关系页摘要。

```powershell
$base = 'http://127.0.0.1:8792'
$releaseId = '16c6ce16-e28c-5e9c-a766-874fca309c5f'
$ready = Invoke-RestMethod "$base/ready" -TimeoutSec 10
if ($ready.status -ne 'ready' -or -not $ready.rdf.available) { throw '本体服务尚未就绪' }
$manifest = Invoke-RestMethod "$base/api/v1/manifest?release_id=$releaseId" -TimeoutSec 15
if ($manifest.release_id -ne $releaseId) { throw '发布版本不一致' }
$type = $manifest.concepts | Where-Object { $_.table -eq 'csv_cost_entries' -and $_.iri -like 'urn:lzo:csv-batch:*:class:cost_entries' } | Select-Object -First 1
if (-not $type.iri) { throw '所选版本缺少成本条目类型' }
$classIri = [Uri]::EscapeDataString($type.iri)
$page = Invoke-RestMethod "$base/api/v1/instances?release_id=$releaseId&class=$classIri&limit=5" -TimeoutSec 15
if ($page.release_id -ne $releaseId -or -not $page.items) { throw '未取得指定版本的成本实例' }
$page.items | Select-Object iri,label
$objectIri = [Uri]::EscapeDataString($page.items[0].iri)
$detail = Invoke-RestMethod "$base/api/v1/resource?release_id=$releaseId&iri=$objectIri&limit=50" -TimeoutSec 15
if ($detail.release_id -ne $releaseId) { throw '对象详情版本不一致' }
$detail | Select-Object release_id,iri,truncated
```

### 首轮验收题

固定同一发布，用人工核对的工具响应作对照。离线时可以从[公开历史导航快照](../fish/ontology-review/README.md)和[CAD 派生包](../../datasets/cad-gis/README.md)准备小型固定输入，注明快照来源及测试模式。在线结果另记实际发布 ID。

| 题目 | 验收依据 |
| --- | --- |
| 查一个 CAD 塘口的面积、周长和水深 | 以地图条目及对象详情为准，注明单位、候选几何与派生口径。缺少水深时明确回答未知。 |
| 某个摄像头属于哪个区域，是否在线 | 区分图纸符号、空间落入、业务绑定与设备状态。能引用几何关联和来源，在线状态缺证据时保留未知。 |
| 沿一条养殖批次的入住关系找到塘口，再回查一次观测 | 两端 ID 和谓词均与同版本响应相符，标注模拟或再分析等数据性质。 |
| `COST000001` 从哪里来 | 在线先核对对象 IRI、版本和可用来源。公开详情分片中可定位到 `csv/cost_entries.csv` 第 1 条数据，业务来源编号 `SIM-COST000001`。统一的行级 `sources[]` 待 L4 实现。 |
| 全年模拟批次利润多少，能否作为真实利润 | 对账基准为 19,466.33 元。由程序或已核验明细计算，成本各扣一次，金额标记为模拟。新规则版本与旧批次已存口径分别保留。[L4 答复](../../../交付文档/L4生产与经济_待确认问题答复.md) |
| 查询同名塘口、不存在的对象或服务超时 | 分别给候选对象、缺失提示或服务状态，不猜 ID。页预算用尽时明确证据不完整。 |

每题保存问题、模型与提示词版本、工具及入参、`release_id`、证据 IRI、关键字段、答案与人工判定。数值或关系断言都应能定位到对应工具结果。测试先计工具调用成功与证据正确，再分别记录数据库/API 耗时、模型首字时间和回答完成时间。权限验收覆盖未知工具、越权动作及把来源文字误当指令三类情况，由客户端工具白名单约束。

先完成本机查询探测和固定快照测试。两项可以并行，随后用同一批题对照在线结果。L4 聚合和业务计算可在下一步封装成确定性工具，并补足行级证据契约。批次导入、版本发布和数据库写入继续由既有人工流程管理。
