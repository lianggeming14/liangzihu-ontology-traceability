# 梁子湖本体系统 API 测试

以 8792 的发布版 `df7c844e-00b9-50bb-b0f1-5427ae7d6f3e` 为证据源。题库覆盖 8 类任务、L1–L3 共 30 道题，其中 23 道可用当前系统 API 运行。首轮模型为 Qwen3-14B Q4_K_M，每题 10 个随机种子，计划 230 次。API 调用为只读 GET，计算在独立脚本中执行。

| 难度 | 任务要求 |
| --- | --- |
| L1 | 解决一个问题，严格只调用一次工具 |
| L2 | 带条件检索、组合工具、简单数据融合或业务校验 |
| L3 | 处理多跳、跨源证据、连续依赖、异常恢复或业务闭环 |

## 证据与评分

- 每题的结构化结果、来源和工具路径定义在题库。自动评分为工具 3 分、事实 6 分、证据 1 分。满分且正常结束才通过。实际返回和参考事实一并保留，中文说明供人工审查。
- 销售、结算、设备与水质题使用系统合成示例，地图使用待核验 CAD 候选。以发布版清单保存数据性质。水质记录按题中 ID 在实例目录首 100 条内解析，目录外未命中返回范围受限。
- 交易和水质证据每次调用读取系统 API。类索引可在一个运行进程内复用。图谱关系引用资源的真实 RDF 邻接。只记录裁剪后的公开示例字段，删除了原始业务载荷和启动日志。
- 7 道待接通题包含独立后端、冻结联网来源、图片融合与模拟写入。夹具描述用于建立隔离验收环境，模型输入使用题干与输出字段名。模拟写入的验收依赖读回、幂等检查和隔离审计。
- 所有已运行尝试进入通过率分母。未接通的题目记为跳过。错误可按路径、实参、引用、事实、输出格式及预算检查。不同种子用于量化同一配置的随机稳定性。

## 运行与生成

在独立测试目录中运行。上层已有的 `benchmark_model_scale.py` 和 `pilot.py` 提供本地模型请求、GPU 采样与工具结果解析。工具模拟器与受测系统分开运行。

```powershell
python -X utf8 -m unittest test_live_api_benchmark
python -X utf8 verify_live_api.py --output api-controls.json
python -X utf8 live_api_benchmark.py --output live-api-trials.jsonl
python -X utf8 build_live_api_workbook.py --source live-api-trials.jsonl --controls api-controls.json --output ontology-live-api-14b.xlsx
```

模型服务使用 `llama-server` Vulkan build 12973，在 `127.0.0.1:8877` 加载 `Qwen3-14B-Q4_K_M.gguf`。启动参数为 `--jinja -c 8192 -np 1 -t 8 -ngl auto --fit-target 1800 --cache-ram 0 --no-context-shift`。模型 SHA256 为 `500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0`。工作簿生成需要 openpyxl。结果文件可按题号和种子续跑，省略 `--seed` 和 `--case` 时运行完整 API 题组。

每次试验的端到端耗时包括推理回合、API 请求与本地工具。模型耗时为各次模型请求的往返耗时之和。显存为约 250 ms 间隔采集的 GPU 0 整卡峰值，包含并行进程的使用量。精确核验工具路径使用 `verify_live_api.py`，该程序不调用模型。
