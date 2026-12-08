# 梁子湖本体大模型首轮试验

独立的 Python 命令行客户端。真实模型通过本机回环 HTTP 接收三个问题，自行选择只读工具，在取得公开对象或关系证据后回答。客户端校验公开 CAD 快照的清单和文件摘要，只读取快照中的对象和关系。

## 运行

使用 Python 3.12 和支持工具调用的 `llama-server`。本次模型为 [Qwen3-4B Q4_K_M](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b)，GGUF SHA-256 为 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`。本次引擎为 [llama.cpp b7444](https://github.com/ggml-org/llama.cpp/releases/tag/b7444) Windows CPU 版，ZIP SHA-256 为 `8ec1cf47e145caad634b7321fe46d49af4a168575d27c431cb6567a7ae544c49`。

在试验目录的第一个 PowerShell 会话启动模型。按实际解压路径和 GGUF 文件名调整命令。

```powershell
.\.runtime\llama-mirror\llama-server.exe -m .\.runtime\Qwen3-4B-modelscope.gguf --alias Qwen3-4B-Q4_K_M --host 127.0.0.1 --port 8877 --jinja -ngl 0 -c 4096 -t 8 -np 1
```

在同目录的第二个会话运行三题和独立测试。

```powershell
python pilot.py
python -m unittest -v
```

客户端自动查找原项目的 `ontology-platform/datasets/cad-gis`。若目录不同，给 `pilot.py` 传 `--snapshot`，运行单元测试前设置 `LZO_PILOT_SNAPSHOT`。验收过程保存在 `.runtime/run.json`，包含提示词版本、快照批次、每次工具输入、证据、答案和各轮耗时。退出码 `0` 表示指定题取得预期查询证据且模型返回了答案，答案由人工核对。验证完可用 `Ctrl+C` 结束模型服务。

首轮结果和验证范围见 [验收记录](RESULTS.md)。
