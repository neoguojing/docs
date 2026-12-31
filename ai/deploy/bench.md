# AMD Ryzen AI Max+ PRO 395 Agent Benchmark 测试文档

## 1. 测试目标

在 AMD Ryzen AI Max+ PRO 395 平台上，对不同推理框架进行 Agent 模式性能测试。

测试对象：

- vLLM
- llama.cpp
- Gufo
- Ollama

所有推理服务统一使用 OpenAI Chat Completions API。

测试客户端使用固定镜像：

```bash
vllm/vllm-openai-rocm:v0.36.0
```

注意：该镜像只用于运行 Benchmark 客户端，不负责模型推理，不需要向客户端容器映射 GPU。

## 2. 测试架构

```text
                    395 Agent Benchmark
                            |
                            |
                  Python Agent Simulator
                            |
              +-------------+-------------+
              |             |             |
           Agent 1       Agent 2       Agent N
              |             |             |
          独立历史       独立历史       独立历史
              |             |             |
          Tool Call     Tool Call     Tool Call
              |             |             |
              +-------------+-------------+
                            |
                  OpenAI Chat Completions
                            |
              http://127.0.0.1:8000/v1
                            |
              +-------------+-------------+
              |             |             |
            vLLM         llama.cpp       Gufo
              |
           Ollama
```

每个 Agent 独立维护：

- System Prompt
- 历史消息
- 用户输入
- Assistant 输出
- Tool Call
- Tool Result

每轮请求都会携带完整消息历史，模拟真实 Agent 的上下文增长。

## 3. 测试目录

```text
395-agent-benchmark/
├── agent_benchmark.py
├── .env
└── results/
```

## 4. 配置文件

创建 `.env`：

```bash
# OpenAI compatible API
BASE_URL=http://127.0.0.1:8000/v1

# API Key
API_KEY=EMPTY

# 模型名称
MODEL=qwen

# 测试上下文长度
CONTEXTS=8192,16384,32768

# 并发 Agent 数量
CONCURRENCY=1,2,4,8

# 每个 Agent 的对话轮数
ROUNDS=5

# 每轮最多处理的 Tool Call 循环次数
MAX_TOOL_ROUNDS=3

# 每次请求最大输出 Token
MAX_TOKENS=512

# HTTP 超时时间
TIMEOUT=600

# 结果目录
RESULT_DIR=results
```

根据实际推理服务修改：

| 推理框架 | API 地址示例 |
|---|---|
| vLLM | http://127.0.0.1:8000/v1 |
| llama.cpp | http://127.0.0.1:8080/v1 |
| Gufo | 填写实际 OpenAI 兼容 API 地址 |
| Ollama | http://127.0.0.1:11434/v1 |

`MODEL` 必须填写对应服务 `/v1/models` 返回的模型 ID。

## 5. 拉取 Benchmark 镜像

```bash
docker pull vllm/vllm-openai-rocm:v0.36.0
```

检查 Python：

```bash
docker run --rm \
  vllm/vllm-openai-rocm:v0.36.0 \
  python3 --version
```

## 6. 检查推理服务

例如：

```bash
curl http://127.0.0.1:8000/v1/models \
  -H "Authorization: Bearer EMPTY"
```

确认：

- API 可以访问。
- 模型 ID 正确。
- 模型已经加载完成。
- 推理服务支持 `/v1/chat/completions`。
- 推理服务支持 Tool Calling。

## 7. 执行测试

将 `agent_benchmark.py` 和 `.env` 放在同一个目录。

执行：

```bash
mkdir -p results

docker run --rm \
  --network host \
  -v "$PWD:/work" \
  -w /work \
  --env-file .env \
  vllm/vllm-openai-rocm:v0.36.0 \
  python3 agent_benchmark.py
```

脚本自动执行：

```text
Context = 8192
    Agent concurrency = 1
    Agent concurrency = 2
    Agent concurrency = 4
    Agent concurrency = 8

Context = 16384
    Agent concurrency = 1
    Agent concurrency = 2
    Agent concurrency = 4
    Agent concurrency = 8

Context = 32768
    Agent concurrency = 1
    Agent concurrency = 2
    Agent concurrency = 4
    Agent concurrency = 8
```

每个测试场景启动指定数量的独立 Agent，每个 Agent 连续执行指定轮数。

如果模型支持 64K 上下文，可以将配置修改为：

```bash
CONTEXTS=8192,16384,32768,65536
```

不要在模型最大上下文长度不足时直接测试更大的档位。

## 8. 测试场景

### 8.1 长上下文

测试每次请求携带较大的 System Prompt。

| 测试档位 | 目标输入 Token |
|---|---:|
| Context-8K | 8192 |
| Context-16K | 16384 |
| Context-32K | 32768 |
| Context-64K | 65536 |

脚本通过英文填充文本构造近似目标长度，实际 Token 数以推理 API 返回的 `usage.prompt_tokens` 为准。

### 8.2 多轮 Agent

每个 Agent 连续执行多轮请求。

```text
Round 1
  System Prompt + User Message
  Model Response

Round 2
  System Prompt + History + User Message
  Model Response

Round 3
  System Prompt + History + User Message
  Model Response

...

Round N
  System Prompt + Complete History + User Message
  Model Response
```

每次请求重新提交完整消息历史，不使用跨请求 KV Cache 命中作为测试前提。

### 8.3 Tool Calling

模拟两个工具：

- `search_knowledge`：模拟知识库查询。
- `lookup_profile`：模拟用户信息查询。

执行流程：

```text
Agent
  |
  | Chat Completion
  v
LLM
  |
  | Tool Call
  v
Agent Runtime
  |
  | Execute Tool
  v
Tool Result
  |
  | Append Tool Message
  v
LLM
  |
  | Final Response
  v
Agent
```

工具执行在客户端本地模拟，不涉及真实数据库、网络或 MCP 服务。

### 8.4 多 Agent 并发

| 并发 Agent | 目的 |
|---:|---|
| 1 | 单 Agent 基准 |
| 2 | 低并发 |
| 4 | 中等并发 |
| 8 | 高并发 |

每个 Agent 都维护自己的消息历史，避免多个 Agent 共享上下文造成测试失真。

## 9. 统计指标

| 指标 | 说明 |
|---|---|
| Requests | 模型 API 请求次数 |
| Prompt Tokens | 输入 Token 数 |
| Completion Tokens | 输出 Token 数 |
| Total Tokens | 输入和输出 Token 总数 |
| Request Latency | 单次 API 请求耗时 |
| P50 Latency | 请求耗时 P50 |
| P95 Latency | 请求耗时 P95 |
| Output Tokens/s | 输出 Token 吞吐 |
| Agent Duration | 单个 Agent 完整执行耗时 |
| Agent Throughput | 每秒完成的 Agent 数 |
| Tool Calls | 工具调用次数 |
| Errors | 请求失败次数 |

注意：

- 当前脚本使用非流式 Chat Completion，不能直接测量 TTFT。
- Output Tokens/s 是根据 API 返回的输出 Token 数和请求耗时估算的，不等同于服务端 Decode 阶段的纯生成速度。
- Prefill 和 Decode 的独立性能仍建议使用单独的基础 Benchmark 测试。
- 输入 Token 数优先采用 API 返回的 usage，而不是字符长度估算。

## 10. 测试结果

结果自动保存到：

```text
results/
├── agent_benchmark_时间戳.json
└── requests_时间戳.jsonl
```

JSON 文件保存每个测试场景的统计数据。

JSONL 文件保存每次模型请求的详细信息，包括：

- Agent ID
- Context 档位
- Agent 轮数
- 请求延迟
- 输入 Token
- 输出 Token
- Tool Call 数量
- 错误信息

## 11. 不同推理框架对比

每个框架必须使用相同条件：

- 相同模型文件和量化格式
- 相同模型参数
- 相同上下文长度
- 相同 Agent 轮数
- 相同并发数
- 相同输出长度
- 相同 Tool Schema
- 相同推理服务配置

建议测试矩阵：

| 框架 | 8K | 16K | 32K | 64K |
|---|---|---|---|---|
| vLLM | 测试 | 测试 | 测试 | 可选 |
| llama.cpp | 测试 | 测试 | 测试 | 可选 |
| Gufo | 测试 | 测试 | 测试 | 可选 |
| Ollama | 测试 | 测试 | 测试 | 可选 |

每个上下文档位分别测试 1、2、4、8 个 Agent。

## 12. 测试注意事项

1. 每次只运行一个推理服务，避免多个框架竞争 GPU 和统一内存。
2. 每个框架使用相同模型、量化精度和模型参数。
3. 测试前先执行一次小规模请求，确认 API 和 Tool Calling 正常。
4. 逐步增加上下文长度，观察 OOM、请求失败和延迟变化。
5. 测试期间记录 GPU/NPU 使用情况、内存占用、温度和功耗。
6. 如果模型没有按预期调用工具，需要检查模型的 Tool Calling 能力，不能把零工具调用结果当成完整的 Agent Tool Calling 性能。
7. 不要将客户端运行时间和模型推理时间混为一谈。

最终通过测试结果确定 395 平台上不同推理框架的 Agent 长上下文能力、并发能力和实际吞吐表现。
