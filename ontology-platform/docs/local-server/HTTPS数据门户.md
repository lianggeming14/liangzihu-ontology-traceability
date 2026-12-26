# 梁子湖数据门户

[HTTPS 数据入口](https://liangzihu-ontology-api.zdldgx.chatgpt.site/)采用站点所有者访问权限。[在线本体浏览器](https://liangzihu-ontology-api.zdldgx.chatgpt.site/snapshot/index.html)使用仓库中的五图发布快照，包含 178 个类型、180,997 个实例与六个历史地图图层。

| 业务操作 | 在线访问方式 | 数据与权限 |
| --- | --- | --- |
| 类型、实例、属性、双向关系、历史地图 | 在线本体浏览器 | 固定快照，按类和详情分片读取 |
| 程序读取固定快照 | `/snapshot/data/manifest.json` → 类型的 `instances_path` → 实例的 `detail_path` | 后两个路径相对 `/snapshot/data/`，gzip 分片解压后读取 JSON。需要站点访问身份 |
| 使用模型或第三方程序查询活动库 | 服务根地址的 `/api/v1/releases`、`manifest`、`instances` 和 `resource` | 先选版本，同一次查询固定 release_id，通过资源 IRI 关联结果 |
| 对象来源 | 服务根地址的 `GET /api/v1/provenance?iri=…&release_id=…` | sources 列出实际命中的发布图，公开清单有记录时附来源仓库、提交和包摘要。data_nature 是对象标注，release_data_nature 是版本标注 |
| 数据输出 | `GET /api/v1/export`，按 class 和 release_id 导出 JSON、CSV、Turtle | 服务端分页。JSON 读取 next_cursor，CSV 和 Turtle 读取 X-Next-Cursor |
| 新批次、运行状态和历史版本 | 服务控制台导入、任务与版本选择器 | 入口身份控制远程访问，提交批次另需写入凭据 |
| 面向消费者的扫码、批次链、证据与召回 | [独立溯源业务契约](../../../implementation/contracts/openapi.json) | 属于另一应用；上线需要该服务部署、发布码及其租户和召回权限验收 |

正式活动库 HTTPS 入口需要完成[域名、访问策略和隧道配置](https-domain-setup.md)。部署后在门户填写该根地址即可打开完整控制台。公网验收应覆盖浏览器登录、程序身份、未授权拒绝、导入任务、发布版本切换、来源回读和完整分页导出。运行主机与隧道需要持续在线，并按运行环境验证重启恢复。价格监测源的自动增量更新另需数据接收与去重流程。

门户构建命令为 `python scripts/build_https_portal.py`（从 ontology-platform 运行）。构建输入是版本库中的审查快照和接口指南。发布新快照后重新构建部署。站点根目录提供可下载的 [OpenAPI](https://liangzihu-ontology-api.zdldgx.chatgpt.site/openapi.json)，工作台上的同一份契约位于 `/docs/openapi.json`。
