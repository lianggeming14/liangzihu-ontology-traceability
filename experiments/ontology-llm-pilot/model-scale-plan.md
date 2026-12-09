# 本体问答模型量级对照方案

对首轮和扩展测试的 11 道题使用相同的公开 CAD 快照、工具契约和 `cad-pilot-4` 提示词。主实验使用同系列 Qwen3 4B、8B、14B、32B 的 Q4_K_M 权重，关闭思考模式，单请求串行，统一 8192 上下文。用 14B 覆盖原建议的中间档。

每档每题固定执行 10 个 seed。采样参数固定为 temperature 0.7、top_p 0.8、top_k 20、min_p 0、presence_penalty 1.5。每轮模型请求按同一算法从试验 seed 派生。先运行基准题验证真实工具调用，并检查记录缺失、接口错误、重复运行和输出截断能被辨认。

记录题目、模型及权重摘要、运行参数、各轮请求 seed、工具入参和证据、模型原答、模型 token 数、耗时和运行中的显存采样。按工具命中、答案关键事实、具体来源三个指标判定。在缺失证据和截断题上，明确表达范围也是验收条件。自动判定保留明细供人工复核。每题重复结果衡量采样稳定性，题目仍然只有 11 道。

32B 若无法全卡常驻，在同等上下文和量化下使用 CPU/GPU 分层，保留实际配置。显存数据分别记录模型启动前的全卡基线和运行实测峰值，速度不跨硬件放置口径直接归因给参数量。模型权重分批下载，保留原有权重。完成试验与证据校验后公开同步代码、汇总和全部试验记录，运行模型及下载缓存留在本机。

## 复现实验

使用 llama.cpp Vulkan build 12973 和模型的官方 Q4_K_M GGUF。先核对权重的 SHA-256。`benchmark_model_scale.py` 逐条写入 JSONL，并按题号和 seed 续跑。`--case`、`--seed` 可复现指定题次。32B 使用 `--gpu-layers auto --log-verbosity 4`，本机启动日志记录 GPU 放置 41/65 层。

```powershell
python benchmark_model_scale.py --server <llama-server.exe> --weights <模型.gguf> --weight-sha256 <SHA256> --model Qwen3-4B --output .runtime/scale-study/4B.jsonl
python benchmark_model_scale.py --server <llama-server.exe> --weights <4B模型.gguf> --weight-sha256 <SHA256> --model Qwen3-4B --case E08 --context 4096 --output .runtime/scale-study/4B-context-control.jsonl
python summarize_model_scale.py
```

主实验每个模型分别写到 `4B.jsonl`、`8B.jsonl`、`14B.jsonl`、`32B.jsonl`。四档配置和完整结果见验收证据包中的 `summary.json`。报告生成时使用同一最终规则重评全部记录，原始模型答复和工具证据保留。
